/* The C side of process_bytes_as_they_are_asked.saw: bytes, an end and room that
   come right after a look that found none. The runtime's calls bind to these
   definitions ahead of the C library's. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include "probe_signal.h"
#include <stdatomic.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>

static atomic_int gate = -1;
static atomic_int armed;
static atomic_int stopped;

/* Puts the read end of a fresh pipe at standard input, for the next child. */
void probe_new_gate(void) {
    int ends[2];
    if (pipe(ends) != 0 || dup2(ends[0], STDIN_FILENO) < 0) abort();
    close(ends[0]);
    fcntl(ends[1], F_SETFD, FD_CLOEXEC);
    atomic_store(&gate, ends[1]);
}

/* The next look at an empty pipe opens the gate of the child `pid`, and answers
   that there is nothing once that child has printed and ended. */
void probe_open_after_the_next_look(long pid) {
    if (pid < 1) abort();
    atomic_store(&armed, (int)pid);
}

/* Stops the child `pid`. The next look at a full pipe then lets it run on, and
   answers that there is no room once there is. */
void probe_make_room_after_the_next_look(long pid) {
    if (pid < 1) abort();
    probe_signal_child(pid, SIGSTOP);
    siginfo_t info;
    while (waitid(P_PID, (id_t)pid, &info, WSTOPPED | WNOWAIT) != 0 && errno == EINTR) {
    }
    atomic_store(&stopped, (int)pid);
}

ssize_t read(int fd, void *bytes, size_t count) {
    ssize_t (*real)(int, void *, size_t) = (ssize_t(*)(int, void *, size_t))dlsym(RTLD_NEXT, "read");
    ssize_t n = real(fd, bytes, count);
    int pid;
    if (n < 0 && errno == EAGAIN && (pid = atomic_exchange(&armed, 0)) > 0) {
        siginfo_t info;
        close(atomic_exchange(&gate, -1));
        while (waitid(P_PID, (id_t)pid, &info, WEXITED | WNOWAIT) != 0 && errno == EINTR) {
        }
        errno = EAGAIN;
    }
    return n;
}

ssize_t write(int fd, const void *bytes, size_t count) {
    ssize_t (*real)(int, const void *, size_t) = (ssize_t(*)(int, const void *, size_t))dlsym(RTLD_NEXT, "write");
    ssize_t n = real(fd, bytes, count);
    int pid;
    if (n < 0 && errno == EAGAIN && (pid = atomic_exchange(&stopped, 0)) > 0) {
        struct pollfd room = {fd, POLLOUT, 0};
        probe_signal_child(pid, SIGCONT);
        while (poll(&room, 1, -1) < 0 && errno == EINTR) {
        }
        errno = EAGAIN;
    }
    return n;
}
