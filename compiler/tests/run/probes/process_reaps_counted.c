/* The C side of process_each_child_reaped_once.saw and
   process_thousand_children.saw: counts what the runtime asks the system about
   its children. The runtime's calls bind to these definitions ahead of the C
   library's. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdatomic.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

/* What one read of a child's standard output takes, in std/process.saw. */
#define DRAIN_CHUNK 4096
/* Above every descriptor these programs open. */
#define HIGHEST_COUNTED 1024

static atomic_long reaps;
static atomic_long strangers;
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
