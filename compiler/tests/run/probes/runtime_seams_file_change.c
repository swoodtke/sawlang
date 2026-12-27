/* The C half of runtime_seams_file_change.saw: what the twin does to a file
 * the seam watches, outside the runtime. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include <sys/resource.h>
#ifdef __linux__
#include <sys/eventfd.h>
#endif

long probe_make_directory(const char *dir) { return mkdir(dir, 0755); }

long probe_write_hello(const char *path) {
    int fd = open(path, O_CREAT | O_WRONLY | O_TRUNC, 0644);
    if (fd < 0 || write(fd, "hello", 5) != 5) return -1;
    close(fd);
    return 0;
}

long probe_truncate(long fd) { return ftruncate((int)fd, 0); }

/* Appends a byte through a second open file of `path`. */
long probe_append_through_another(const char *path) {
    int fd = open(path, O_WRONLY | O_APPEND);
    if (fd < 0) return -1;
    long wrote = write(fd, "z", 1);
    close(fd);
    return wrote == 1 ? 0 : -1;
}

const char *probe_bytes(void) { return "x"; }

/* The read end of a pipe, which nothing watches. */
long probe_pipe_read_end(void) {
    int ends[2];
    if (pipe(ends) != 0) return -1;
    close(ends[1]);
    return ends[0];
}

/* A file this host cannot watch: a pipe's read end on macOS, whose kqueue
 * refuses it, and an eventfd on Linux, whose inotify watch is refused. */
long probe_unwatchable(void) {
#ifdef __APPLE__
    int ends[2];
    if (pipe(ends) != 0) return -1;
    close(ends[1]);
    return ends[0];
#else
    return eventfd(0, 0);
#endif
}

/* The number the next descriptor would get. */
long probe_lowest_free(void) {
    int fd = dup(0);
    close(fd);
    return fd;
}

/* Allows this many descriptors; answers the limit it had. */
long probe_limit_descriptors(long allowed) {
    struct rlimit limit;
    getrlimit(RLIMIT_NOFILE, &limit);
    long before = (long)limit.rlim_cur;
    limit.rlim_cur = (rlim_t)allowed;
    setrlimit(RLIMIT_NOFILE, &limit);
    return before;
}

long probe_close(long fd) { return close((int)fd); }

long probe_closes_on_exec(long fd) {
    int flags = fcntl((int)fd, F_GETFD);
    return flags >= 0 && (flags & FD_CLOEXEC) != 0;
}

long probe_remove_files(const char *dir) {
    static const char *names[] = {"a", "a2", "b", "b2", "c", "c2", "d", "d2", "e", "e2", "f", "f2"};
    char path[1100];
    for (unsigned k = 0; k < sizeof names / sizeof names[0]; k++) {
        snprintf(path, sizeof path, "%s/%s", dir, names[k]);
        unlink(path);
    }
    return rmdir(dir);
}
