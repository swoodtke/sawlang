/* The C half of the dead_terminal_* probes. It makes a pseudo-terminal the system will not
   watch, and gives the probe its slave end: on macOS the terminal's session leader has
   ended, which revokes it, and a kqueue then refuses the descriptor with ENOENT while a read
   of it finds the end. Linux never refuses one, so kind 0 there is the terminal whose other
   side is closed, the nearest dead one.

   Two stand-ins make the runtime's first look find nothing, as it does when the leader ends
   just after the look: poll(2) answers "not ready" once for one descriptor, and on macOS
   the write probe's kevent answers "not ready" once. The runtime's calls bind to these
   definitions ahead of the C library's. The seam rows call the runtime's own seams. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#ifdef __APPLE__
#include <sys/event.h>
#include <util.h>
#else
#include <pty.h>
#endif

extern long __saw_rt_reactor_create(long *out);
extern long __saw_rt_reactor_register(long r, long fd, long write, long token);
extern void __saw_rt_reactor_unregister(long r, long fd, long write);
extern long __saw_rt_reactor_poll(long r, long timeout_ms, long *count_out);
extern void __saw_rt_reactor_wake(long r);
extern void __saw_rt_reactor_destroy(long r);
extern long __saw_rt_descriptors_ready_fd(long *pairs, long count);

#define PATIENCE_MS 10000
#define MOST_TERMINALS 1024
#define FIRST_HIGH 500
#define MOST_WORDS 8192

static atomic_long poll_standin_fd = -1;
static atomic_long kevent_standin_fd = -1;
static atomic_long answered;
static int masters[MOST_TERMINALS];

/* A word a registration names is never freed (runtime/ABI.md): each row takes a fresh one. */
static atomic_long words[MOST_WORDS];
static atomic_int next_word;

int poll(struct pollfd *fds, nfds_t count, int timeout) {
    static int (*real)(struct pollfd *, nfds_t, int);
    if (!real) real = (int (*)(struct pollfd *, nfds_t, int))dlsym(RTLD_NEXT, "poll");
    if (count == 1 && timeout == 0 && fds[0].fd >= 0) {
        long want = fds[0].fd;
        if (atomic_compare_exchange_strong(&poll_standin_fd, &want, -1)) {
            fds[0].revents = 0;
            atomic_fetch_add(&answered, 1);
            return 0;
        }
    }
    return real(fds, count, timeout);
}

#ifdef __APPLE__
int kevent(int kq, const struct kevent *changes, int nchanges, struct kevent *events, int nevents,
           const struct timespec *timeout) {
    static int (*real)(int, const struct kevent *, int, struct kevent *, int, const struct timespec *);
    if (!real)
        real = (int (*)(int, const struct kevent *, int, struct kevent *, int, const struct timespec *))dlsym(
            RTLD_NEXT, "kevent");
    if (nchanges == 1 && nevents == 1 && changes[0].filter == EVFILT_WRITE) {
        long want = (long)changes[0].ident;
        if (atomic_compare_exchange_strong(&kevent_standin_fd, &want, -1)) {
            atomic_fetch_add(&answered, 1);
            return 0;
        }
    }
    return real(kq, changes, nchanges, events, nevents, timeout);
}
#endif

static long now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

/* Kind 0 is a terminal the system will not watch (see the top); kind 1 has its other side
   closed. Answers the slave's descriptor, with close-on-exec clear so `File.inherited` takes
   it, or -1. */
long probe_dead_terminal(long kind) {
    alarm(60);
    /* A program started by launchd may open 256 descriptors, which FIRST_HIGH is past. */
    struct rlimit files;
    if (getrlimit(RLIMIT_NOFILE, &files) != 0) return -1;
    if (files.rlim_cur < MOST_TERMINALS) {
        files.rlim_cur = MOST_TERMINALS;
        if (setrlimit(RLIMIT_NOFILE, &files) != 0) return -1;
    }
    int master, slave;
    if (openpty(&master, &slave, NULL, NULL, NULL) != 0) return -1;
    if (slave >= MOST_TERMINALS) return -1;
    masters[slave] = master;
#ifdef __APPLE__
    if (kind == 0) {
        int up[2], go[2];
        if (pipe(up) != 0 || pipe(go) != 0) return -1;
        pid_t leader = fork();
        if (leader < 0) _exit(1);
        if (leader == 0) {
            alarm(20);
            close(up[0]);
            close(go[1]);
            close(master);
            // own group: it is the session leader the terminal needs; it ends when told to, or by its alarm.
            setsid();
            if (ioctl(slave, TIOCSCTTY, 0) != 0) _exit(2);
            if (write(up[1], "u", 1) != 1) _exit(3);
            char c;
            if (read(go[0], &c, 1) < 0) _exit(4);
            _exit(0);
        }
        close(up[1]);
        close(go[0]);
        char c;
        int started = read(up[0], &c, 1) == 1;
        if (write(go[1], "g", 1) != 1) started = 0;
        int status;
        waitpid(leader, &status, 0);
        close(up[0]);
        close(go[1]);
        if (!started) return -1;
        /* The terminal is revoked as the leader ends; poll(2) then calls the slave not valid. */
        long since = now_ms();
        for (;;) {
            struct pollfd p = {slave, POLLIN, 0};
            if (poll(&p, 1, 0) > 0 && (p.revents & POLLNVAL)) break;
            if (now_ms() - since > PATIENCE_MS) return -1;
            usleep(1000);
        }
    } else {
        close(master);
        masters[slave] = -1;
    }
#else
    (void)kind;
    close(master);
    masters[slave] = -1;
#endif
    /* A number high enough that the descriptors a closed one's wait makes (the reactor's own)
       never take it, and with close-on-exec clear, as F_DUPFD leaves it. */
    int high = fcntl(slave, F_DUPFD, FIRST_HIGH);
    if (high < 0 || high >= MOST_TERMINALS) return -1;
    close(slave);
    masters[high] = masters[slave];
    masters[slave] = -1;
    return high;
}

/* The terminal's other side; the slave is the file's, which closes it. */
void probe_close_master(long slave) {
    if (slave < 0 || slave >= MOST_TERMINALS) return;
    if (masters[slave] >= 0) close(masters[slave]);
    masters[slave] = -1;
}

void probe_close_terminal(long slave) {
    probe_close_master(slave);
    close((int)slave);
}

void probe_close_descriptor(long fd) { close((int)fd); }

void probe_first_look_finds_nothing(long fd) { atomic_store(&poll_standin_fd, fd); }

/* How many times the write's look is stood in for, by host: the kqueue is the only one that
   refuses the descriptor. */
long probe_write_look_finds_nothing(long fd) {
#ifdef __APPLE__
    atomic_store(&kevent_standin_fd, fd);
    return 1;
#else
    (void)fd;
    return 0;
#endif
}

long probe_stood_in(void) { return atomic_load(&answered); }

static long fresh_word(void) {
    int at = atomic_fetch_add(&next_word, 1);
    if (at >= MOST_WORDS) _exit(5);
    atomic_store(&words[at], -1);
    return (long)&words[at];
}

/* The seam arms `fd` for read or write in a new instance: the negated tag when it refuses,
   1 when the word is not ready within the patience, else 0 (a token of 0 latches nothing). */
long probe_arm_row(long fd, long write, long with_word) {
    long r = 0;
    if (__saw_rt_reactor_create(&r) != 0) return -1000;
    long word = with_word ? fresh_word() : 0;
    long status = __saw_rt_reactor_register(r, fd, write, word);
    if (status != 0) {
        __saw_rt_reactor_destroy(r);
        return status;
    }
    long outcome = 0;
    long since = now_ms();
    long count = 0;
    do {
        if (__saw_rt_reactor_poll(r, 50, &count) != 0) break;
        if (!with_word) break;
    } while (atomic_load((atomic_long *)word) != 0 && now_ms() - since < PATIENCE_MS);
    if (with_word && atomic_load((atomic_long *)word) != 0) outcome = 1;
    __saw_rt_reactor_unregister(r, fd, write);
    __saw_rt_reactor_destroy(r);
    return outcome;
}

struct waiter {
    long r;
    atomic_int done;
};

static void *waits(void *argument) {
    struct waiter *w = argument;
    long count = 0;
    __saw_rt_reactor_poll(w->r, -1, &count);
    atomic_store(&w->done, 1);
    return NULL;
}

/* A thread blocked in the instance's poll returns once the dead terminal is armed: 0, or 2 when
   it stayed blocked, or the negated tag of a refused arm. */
long probe_arm_wakes_poller(long fd) {
    long r = 0;
    if (__saw_rt_reactor_create(&r) != 0) return -1000;
    struct waiter w = {r, 0};
    pthread_t thread;
    if (pthread_create(&thread, NULL, waits, &w) != 0) return -1001;
    usleep(20000);
    long status = __saw_rt_reactor_register(r, fd, 0, fresh_word());
    long outcome = 0;
    long since = now_ms();
    while (!atomic_load(&w.done) && now_ms() - since < PATIENCE_MS) usleep(1000);
    if (!atomic_load(&w.done)) {
        outcome = 2;
        __saw_rt_reactor_wake(r);
    }
    pthread_join(thread, NULL);
    __saw_rt_reactor_destroy(r);
    return status != 0 ? status : outcome;
}

/* The set `__saw_rt_descriptors_ready_fd` answers for `fd` and an idle pipe is readable: 1,
   0 when it is not, or the negated tag of a refusal. */
long probe_ready_set(long fd) {
    int idle[2];
    if (pipe(idle) != 0) return -1001;
    long pairs[4] = {fd, 0, idle[0], 0};
    long set = __saw_rt_descriptors_ready_fd(pairs, 2);
    long outcome = set;
    if (set >= 0) {
        struct pollfd p = {(int)set, POLLIN, 0};
        outcome = poll(&p, 1, 2000) > 0 ? 1 : 0;
        close((int)set);
    }
    close(idle[0]);
    close(idle[1]);
    return outcome;
}
