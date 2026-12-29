/* The C side of the probes that follow each child to its reap: counts what the
   runtime asks the system about its children, and the signals it sends to
   anyone else. The runtime's calls bind to these definitions ahead of the C
   library's. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

/* What one read of a child's standard output takes, in std/process.saw. */
#define DRAIN_CHUNK 4096
/* Above every descriptor these programs open. */
#define HIGHEST_COUNTED 1024

static atomic_long reaps;
static atomic_long strangers;
static atomic_long stray_signals;
static atomic_int failing_reads;

pid_t waitpid(pid_t pid, int *status, int options) {
    pid_t (*real)(pid_t, int *, int) = (pid_t(*)(pid_t, int *, int))dlsym(RTLD_NEXT, "waitpid");
    pid_t answer = real(pid, status, options);
    if (answer > 0) atomic_fetch_add(&reaps, 1);
    if (answer < 0 && errno == ECHILD) atomic_fetch_add(&strangers, 1);
    return answer;
}

static int real_waitid(idtype_t kind, id_t id, siginfo_t *info, int options) {
    int (*real)(idtype_t, id_t, siginfo_t *, int) = (int (*)(idtype_t, id_t, siginfo_t *, int))dlsym(RTLD_NEXT, "waitid");
    return real(kind, id, info, options);
}

int waitid(idtype_t kind, id_t id, siginfo_t *info, int options) {
    int answer = real_waitid(kind, id, info, options);
    if (answer < 0 && errno == ECHILD) atomic_fetch_add(&strangers, 1);
    return answer;
}

static int real_kill(pid_t pid, int signal) {
    int (*real)(pid_t, int) = (int (*)(pid_t, int))dlsym(RTLD_NEXT, "kill");
    return real(pid, signal);
}

/* Whether `pid` is a child not reaped yet, running or ended. */
static int is_child(pid_t pid) {
    siginfo_t info;
    memset(&info, 0, sizeof info);
    return pid > 0 && real_waitid(P_PID, (id_t)pid, &info, WEXITED | WNOHANG | WNOWAIT) == 0;
}

/* A signal is stray when its target is no child of this program before it or
   after it, so one sent just as the child is reaped is caught too. One whose
   target is no child is counted and never delivered: a program with the bug
   this looks for would otherwise signal whoever has the id. */
int kill(pid_t pid, int signal) {
    if (!is_child(pid)) {
        atomic_fetch_add(&stray_signals, 1);
        errno = ESRCH;
        return -1;
    }
    int answer = real_kill(pid, signal);
    int code = errno;
    if (!is_child(pid)) atomic_fetch_add(&stray_signals, 1);
    errno = code;
    return answer;
}

ssize_t read(int fd, void *bytes, size_t count) {
    if (count == DRAIN_CHUNK && atomic_exchange(&failing_reads, 0) != 0) {
        errno = EIO;
        return -1;
    }
    ssize_t (*real)(int, void *, size_t) = (ssize_t(*)(int, void *, size_t))dlsym(RTLD_NEXT, "read");
    return real(fd, bytes, count);
}

/* How many children the program has reaped. */
long probe_reaps(void) { return atomic_load(&reaps); }

/* How many times it asked after a process that was not, or no longer, its
   child. */
long probe_strangers(void) { return atomic_load(&strangers); }

/* Makes the next read of a child's standard output fail with EIO. */
void probe_fail_next_drain(void) { atomic_store(&failing_reads, 1); }

/* Blocks until some child has ended, which is left to be reaped. */
void probe_await_an_end(void) {
    siginfo_t info;
    while (real_waitid(P_ALL, 0, &info, WEXITED | WNOWAIT) != 0 && errno == EINTR) {
    }
}

/* Blocks until the child `pid` has ended, and returns its exit code, or 256 plus
   the number of the signal that ended it. It is left to be reaped. */
long probe_await_end_of(long pid) {
    siginfo_t info;
    memset(&info, 0, sizeof info);
    while (real_waitid(P_PID, (id_t)pid, &info, WEXITED | WNOWAIT) != 0) {
        if (errno != EINTR) return -1;
    }
    return info.si_code == CLD_EXITED ? info.si_status & 255 : 256 + info.si_status;
}

/* Reaps a child behind std's back, as C code that waits for every child does. */
void probe_steal_an_end(void) {
    pid_t (*real)(pid_t, int *, int) = (pid_t(*)(pid_t, int *, int))dlsym(RTLD_NEXT, "waitpid");
    while (real(-1, NULL, 0) < 0 && errno == EINTR) {
    }
}

/* Whether the process has a child at all, running or ended. */
long probe_has_child(void) {
    siginfo_t info;
    memset(&info, 0, sizeof info);
    return real_waitid(P_ALL, 0, &info, WEXITED | WNOHANG | WNOWAIT) == 0;
}

long probe_open_descriptors(void) {
    long open = 0;
    for (int fd = 0; fd < HIGHEST_COUNTED; fd++) {
        if (fcntl(fd, F_GETFD) >= 0) open++;
    }
    return open;
}

static char noted_open[HIGHEST_COUNTED];

/* Remembers which descriptors are open now. */
void probe_note_descriptors(void) {
    for (int fd = 0; fd < HIGHEST_COUNTED; fd++) noted_open[fd] = fcntl(fd, F_GETFD) >= 0;
}

/* Writes to standard error each descriptor that is open and was not when
   `probe_note_descriptors` looked: its number, close-on-exec, status flags and
   what it is. A count says a descriptor leaked; this says which. */
void probe_report_new_descriptors(void) {
    for (int fd = 0; fd < HIGHEST_COUNTED; fd++) {
        int flags = fcntl(fd, F_GETFD);
        if (flags < 0 || noted_open[fd]) continue;
        char path[64], target[256];
        snprintf(path, sizeof path, "/proc/self/fd/%d", fd);
        ssize_t length = readlink(path, target, sizeof target - 1);
        if (length > 0) target[length] = '\0'; else strcpy(target, "?");
        fprintf(stderr, "new descriptor %d: close-on-exec %d, status flags %o, %s\n", fd, flags & FD_CLOEXEC,
                fcntl(fd, F_GETFL), target);
    }
}

/* How many signals it sent to a process that was no child of it. */
long probe_stray_signals(void) { return atomic_load(&stray_signals); }

/* Whether some process has this id, one that ended and is not reaped among
   them. */
long probe_exists(long pid) { return real_kill((pid_t)pid, 0) == 0; }

static int pipe_apart(int ends[2]) {
    if (pipe(ends) != 0) return -1;
    fcntl(ends[0], F_SETFD, FD_CLOEXEC);
    fcntl(ends[1], F_SETFD, FD_CLOEXEC);
    return 0;
}

/* Puts the read end of a fresh pipe at standard input, for the children started
   from here on, and returns its write end: closing that opens their gate. */
long probe_new_gate(void) {
    int ends[2];
    if (pipe_apart(ends) != 0 || dup2(ends[0], STDIN_FILENO) < 0) return -1;
    close(ends[0]);
    return ends[1];
}

void probe_open_gate(long gate) { close((int)gate); }

static int own_error = -1;

/* Puts the write end of a fresh pipe at standard error, for the children started
   until `probe_stop_listening`, and returns its read end. */
long probe_listen(void) {
    int ends[2];
    if (pipe_apart(ends) != 0) return -1;
    own_error = fcntl(STDERR_FILENO, F_DUPFD_CLOEXEC, 3);
    dup2(ends[1], STDERR_FILENO);
    close(ends[1]);
    return ends[0];
}

void probe_stop_listening(void) {
    dup2(own_error, STDERR_FILENO);
    close(own_error);
}

/* Blocks until a child writes a byte to `ear`, and returns it, or -1 once none
   can. */
long probe_hear(long ear) {
    unsigned char byte;
    ssize_t (*real)(int, void *, size_t) = (ssize_t(*)(int, void *, size_t))dlsym(RTLD_NEXT, "read");
    ssize_t n;
    while ((n = real((int)ear, &byte, 1)) < 0 && errno == EINTR) {
    }
    return n == 1 ? byte : -1;
}
