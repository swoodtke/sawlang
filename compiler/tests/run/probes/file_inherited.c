/* The C side of the probe of `File.inherited`: what only the system's own calls can
   say about a descriptor, and a stand-in for fcntl(2) that makes two threads that ask
   for one inherited descriptor overlap. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdarg.h>
#include <time.h>
#include <unistd.h>

/* Bit 0 is close-on-exec, bit 1 is O_NONBLOCK, of the descriptor `fd`; -1 when it is
   not open. */
long probe_flags(long fd) {
    int descriptor = fcntl((int)fd, F_GETFD, 0);
    int status = fcntl((int)fd, F_GETFL, 0);
    if (descriptor < 0 || status < 0) return -1;
    return ((descriptor & FD_CLOEXEC) ? 1 : 0) | ((status & O_NONBLOCK) ? 2 : 0);
}

/* The number the next descriptor the process opens would have. */
long probe_lowest_free(void) {
    int fd = open("/dev/null", O_RDONLY | O_CLOEXEC);
    if (fd >= 0) close(fd);
    return fd;
}

/* A descriptor opened without close-on-exec, as C code of a program may. */
long probe_open_plain(void) {
    return open("/dev/null", O_RDONLY);
}

#define NOTED 1024
static char handed_down[NOTED];

/* Notes every descriptor that is open without close-on-exec now, before the program
   opens anything of its own. Rosetta starts a program with two of its own. */
void probe_note_handed_down(void) {
    for (int fd = 0; fd < NOTED; fd++) {
        int flags = fcntl(fd, F_GETFD, 0);
        handed_down[fd] = flags >= 0 && (flags & FD_CLOEXEC) == 0;
    }
}

/* Whether `fd` was among them. */
long probe_was_handed_down(long fd) {
    return fd >= 0 && fd < NOTED && handed_down[fd];
}

static volatile long paused_fd = -1;
static volatile int entered = 0;

/* From now on a flags read (F_GETFD) of `fd` waits, for as long as it takes another
   caller to read the flags of `fd` too, or a fifth of a second. Two callers that the
   code under test serializes never overlap, so the first waits out the time; two that
   it does not both read the flags before either has set them. */
void probe_pause_on(long fd) {
    entered = 0;
    paused_fd = fd;
}

int fcntl(int fd, int command, ...) {
    static int (*system_fcntl)(int, int, ...);
    if (system_fcntl == NULL) {
        system_fcntl = (int (*)(int, int, ...))dlsym(RTLD_NEXT, "fcntl");
    }
    va_list more;
    va_start(more, command);
    long argument = va_arg(more, long);
    va_end(more);
    if (command == F_GETFD && (long)fd == paused_fd) {
        int result = system_fcntl(fd, command, argument);
        int mine = __sync_add_and_fetch(&entered, 1);
        for (int waited = 0; mine < 2 && entered < 2 && waited < 200; waited++) {
            struct timespec millisecond = { 0, 1000000L };
            nanosleep(&millisecond, NULL);
        }
        return result;
    }
    return system_fcntl(fd, command, argument);
}

/* ---- Stand-ins that keep a descriptor's maker waiting ---------------------
 * The runtime makes each descriptor and marks it close-on-exec: on macOS in two
 * calls under the mutex that `File.inherited` takes too, on Linux in the call that
 * makes it. A stand-in for a maker makes the descriptor as the system does and then
 * waits, so that the program can ask `File.inherited` for its number while it is
 * made and not yet marked. With the mutex the asker waits for the maker and finds
 * the descriptor marked; without it the asker takes the descriptor.
 *
 * On Linux there is no window to hold open: the stand-ins for `pipe2`, `socket`,
 * `socketpair`, `accept4` and `inotify_init1` wait after a descriptor that is already
 * marked, so each row holds there for that reason, and the macOS maker `kqueue` has
 * the watch's `inotify_init1` in its place. */
#include <sys/socket.h>
#ifdef __APPLE__
#include <sys/event.h>
#endif

#define STALL_NANOSECONDS 150000000L

static volatile int stalling = 0;
static volatile long stalled = -1;

/* From now on the first call of maker `kind` (1 pipe, 2 socket, 3 socketpair, 4
   accept, 5 kqueue) waits after it has made its descriptor. */
void probe_stall(long kind) {
    stalled = -1;
    stalling = (int)kind;
}

void probe_stall_off(void) {
    stalling = 0;
}

/* The number of the first descriptor the waiting maker made, or -1 while it has not
   made one. */
long probe_stalled_number(void) {
    return stalled;
}

static void stall_in(int kind, long number) {
    if (stalling != kind) return;
    if (!__sync_bool_compare_and_swap(&stalled, -1, number)) return;
    struct timespec wait = { 0, STALL_NANOSECONDS };
    nanosleep(&wait, NULL);
}

int pipe(int fds[2]) {
    static int (*system_pipe)(int[2]);
    if (system_pipe == NULL) system_pipe = (int (*)(int[2]))dlsym(RTLD_NEXT, "pipe");
    int result = system_pipe(fds);
    if (result == 0) stall_in(1, fds[0]);
    return result;
}

int socket(int domain, int type, int protocol) {
    static int (*system_socket)(int, int, int);
    if (system_socket == NULL) system_socket = (int (*)(int, int, int))dlsym(RTLD_NEXT, "socket");
    int result = system_socket(domain, type, protocol);
    if (result >= 0) stall_in(2, result);
    return result;
}

int socketpair(int domain, int type, int protocol, int fds[2]) {
    static int (*system_socketpair)(int, int, int, int[2]);
    if (system_socketpair == NULL) system_socketpair = (int (*)(int, int, int, int[2]))dlsym(RTLD_NEXT, "socketpair");
    int result = system_socketpair(domain, type, protocol, fds);
    if (result == 0) stall_in(3, fds[0]);
    return result;
}

int accept(int fd, struct sockaddr *address, socklen_t *length) {
    static int (*system_accept)(int, struct sockaddr *, socklen_t *);
    if (system_accept == NULL) system_accept = (int (*)(int, struct sockaddr *, socklen_t *))dlsym(RTLD_NEXT, "accept");
    int result = system_accept(fd, address, length);
    if (result >= 0) stall_in(4, result);
    return result;
}

#ifdef __linux__
int pipe2(int fds[2], int flags) {
    static int (*system_pipe2)(int[2], int);
    if (system_pipe2 == NULL) system_pipe2 = (int (*)(int[2], int))dlsym(RTLD_NEXT, "pipe2");
    int result = system_pipe2(fds, flags);
    if (result == 0) stall_in(1, fds[0]);
    return result;
}

int accept4(int fd, struct sockaddr *address, socklen_t *length, int flags) {
    static int (*system_accept4)(int, struct sockaddr *, socklen_t *, int);
    if (system_accept4 == NULL) system_accept4 = (int (*)(int, struct sockaddr *, socklen_t *, int))dlsym(RTLD_NEXT, "accept4");
    int result = system_accept4(fd, address, length, flags);
    if (result >= 0) stall_in(4, result);
    return result;
}
#endif

#ifdef __APPLE__
int kqueue(void) {
    static int (*system_kqueue)(void);
    if (system_kqueue == NULL) system_kqueue = (int (*)(void))dlsym(RTLD_NEXT, "kqueue");
    int result = system_kqueue();
    if (result >= 0) {
        /* This macOS returns a kqueue that is already close-on-exec; the runtime marks
           it for one that is not, so the stand-in returns such a one. */
        fcntl(result, F_SETFD, 0);
        stall_in(5, result);
    }
    return result;
}
#endif

#ifdef __linux__
#include <sys/inotify.h>

int inotify_init1(int flags) {
    static int (*system_init)(int);
    if (system_init == NULL) system_init = (int (*)(int))dlsym(RTLD_NEXT, "inotify_init1");
    int result = system_init(flags);
    if (result >= 0) stall_in(5, result);
    return result;
}
#endif

/* ---- A socket that C code opened ------------------------------------------
 * One end of a local stream pair made without close-on-exec, as C code of a
 * program may, with two bytes already written to its peer. */
#include <sys/socket.h>

static int peer = -1;

long probe_socket_pair_plain(void) {
    int fds[2];
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, fds) != 0) return -1;
    peer = fds[1];
    if (write(peer, "hi", 2) != 2) return -1;
    return fds[0];
}

void probe_close_peer(void) {
    if (peer >= 0) close(peer);
    peer = -1;
}
