/* The C half of pseudo_terminal.saw: the twin that lists a process's descriptors from outside, the numbers this
 * process holds, and the stand-ins that make `PseudoTerminal.open` fail half way. Nothing here signals a process. */
#define _GNU_SOURCE
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>
#ifdef __APPLE__
#include <libproc.h>
#include <sys/proc_info.h>
#endif

#define PROBE_TABLE 1024
#define FD_LIST_MAX 1024

void probe_alarm(long seconds) { alarm((unsigned)seconds); }

/* How many descriptors of this process are open, and the lowest number that is free. */
long probe_open_count(void) {
    long count = 0;
    for (int fd = 0; fd < PROBE_TABLE; fd++)
        if (fcntl(fd, F_GETFD) >= 0) count++;
    return count;
}

long probe_lowest_free(void) {
    for (int fd = 0; fd < PROBE_TABLE; fd++)
        if (fcntl(fd, F_GETFD) < 0) return fd;
    return -1;
}

static int saved_input = -1;

/* Closes standard input, which `open` would take if it could; `probe_input_back` puts it back. */
void probe_input_close(void) {
    saved_input = dup(0);
    close(0);
}

void probe_input_back(void) {
    dup2(saved_input, 0);
    close(saved_input);
    saved_input = -1;
}

static struct rlimit kept_limit;

/* Lets this process open `room` more descriptors and no more: the limit lies just above the `room`th free number. */
void probe_limit_room(long room) {
    getrlimit(RLIMIT_NOFILE, &kept_limit);
    long seen = 0;
    for (int fd = 0; fd < PROBE_TABLE; fd++) {
        if (fcntl(fd, F_GETFD) >= 0) continue;
        if (++seen < room) continue;
        struct rlimit lower = kept_limit;
        lower.rlim_cur = (rlim_t)fd + 1;
        setrlimit(RLIMIT_NOFILE, &lower);
        return;
    }
}

void probe_limit_back(void) { setrlimit(RLIMIT_NOFILE, &kept_limit); }

/* Whether `grantpt` is made to refuse. */
static volatile long refusing;

void probe_refuse(long on) { refusing = on; }

int grantpt(int fd) {
    if (refusing) {
        errno = EACCES;
        return -1;
    }
    int (*real)(int) = (int (*)(int))dlsym(RTLD_NEXT, "grantpt");
    return real(fd);
}

/* What the next `times` opens of a master answer, by the word of no terminal left: 0 macOS, 1 Linux, 2 POSIX; and 3 the
 * word macOS lets out for "open this again". */
static volatile long open_word, open_times;

void probe_open_refuses(long word, long times) {
    open_word = word;
    open_times = times;
}

int posix_openpt(int flags) {
    if (open_times > 0) {
        open_times--;
        errno = open_word == 0 ? ENXIO : open_word == 1 ? ENOSPC : open_word == 2 ? EAGAIN : -6;
        return -1;
    }
    int (*real)(int) = (int (*)(int))dlsym(RTLD_NEXT, "posix_openpt");
    return real(flags);
}

static int is_master(int fd) {
    char name[128];
#ifdef __APPLE__
    return ioctl(fd, TIOCPTYGNAME, name) == 0;
#else
    return ptsname_r(fd, name, sizeof name) == 0;
#endif
}

/* Whether a master always has bytes: a read that finds none waits a moment and gives some of its own. */
static volatile long flooding;

void probe_flood(long on) { flooding = on; }

ssize_t read(int fd, void *to, size_t count) {
    static ssize_t (*real)(int, void *, size_t);
    if (real == NULL) real = (ssize_t (*)(int, void *, size_t))dlsym(RTLD_NEXT, "read");
    ssize_t got = real(fd, to, count);
    if (!flooding || got >= 0 || errno != EAGAIN || !is_master(fd)) return got;
    struct timespec moment = {0, 200000};
    nanosleep(&moment, NULL);
    size_t given = count < 1024 ? count : 1024;
    memset(to, 98, given);
    return (ssize_t)given;
}

/* The open descriptors of the process `pid`, listed from outside: how many, or -1; their numbers by `probe_fd`. */
static int fd_list[FD_LIST_MAX];

long probe_open_fds(long pid) {
    if (pid <= 1) return -1;
    long count = 0;
#ifdef __APPLE__
    int size = proc_pidinfo((int)pid, PROC_PIDLISTFDS, 0, NULL, 0);
    if (size <= 0) return -1;
    struct proc_fdinfo *open = malloc((size_t)size);
    if (open == NULL) return -1;
    int got = proc_pidinfo((int)pid, PROC_PIDLISTFDS, 0, open, size);
    if (got <= 0) {
        free(open);
        return -1;
    }
    for (int i = 0; i < got / (int)sizeof(struct proc_fdinfo) && count < FD_LIST_MAX; i++) fd_list[count++] = open[i].proc_fd;
    free(open);
#else
    char path[64];
    snprintf(path, sizeof path, "/proc/%ld/fd", pid);
    DIR *dir = opendir(path);
    if (dir == NULL) return -1;
    for (struct dirent *entry = readdir(dir); entry != NULL && count < FD_LIST_MAX; entry = readdir(dir)) {
        if (entry->d_name[0] >= '0' && entry->d_name[0] <= '9') fd_list[count++] = atoi(entry->d_name);
    }
    closedir(dir);
#endif
    return count;
}

long probe_fd(long at) { return at >= 0 && at < FD_LIST_MAX ? fd_list[at] : -1; }
