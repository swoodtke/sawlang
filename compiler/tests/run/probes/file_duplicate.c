/* The C side of the probe of `File.duplicate`: what only the system's own calls can
   say or set about a descriptor. */
#include <fcntl.h>
#include <signal.h>
#include <sys/resource.h>
#include <sys/stat.h>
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

/* Lowers the limit on open files so that `spare` more descriptors can be opened, and
   answers the old soft limit for `probe_limit_restore`. */
long probe_limit_spare(long spare) {
    struct rlimit limit;
    getrlimit(RLIMIT_NOFILE, &limit);
    long old = (long)limit.rlim_cur;
    limit.rlim_cur = (rlim_t)(probe_lowest_free() + spare);
    setrlimit(RLIMIT_NOFILE, &limit);
    return old;
}

void probe_limit_restore(long old) {
    struct rlimit limit;
    getrlimit(RLIMIT_NOFILE, &limit);
    limit.rlim_cur = (rlim_t)old;
    setrlimit(RLIMIT_NOFILE, &limit);
}

/* SIGPIPE at its default, which ends a process that raises it. */
void probe_sigpipe_default(void) { signal(SIGPIPE, SIG_DFL); }

/* Makes a FIFO at `path`: 0 or -1. */
long probe_make_fifo(const char *path) {
    unlink(path);
    return mkfifo(path, 0600);
}
