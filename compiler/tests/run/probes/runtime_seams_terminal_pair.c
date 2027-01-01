/* The C half of runtime_seams_terminal_pair.saw: the twin, which asks the system and never the seam what a
 * descriptor is, and the stand-ins that make the pair fail half way. Nothing here signals a process. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/resource.h>
#include <termios.h>
#include <unistd.h>

/* How long a read of a terminal that must have bytes waits at most, in milliseconds. The probe asserts
 * nothing about a time: a wait that reaches it reports no bytes. */
#define LIMIT_MS 20000
#define PROBE_TABLE 1024

void probe_alarm(long seconds) { alarm((unsigned)seconds); }

/* 1 when `fd` is close-on-exec, 0 when it is not, -1 when it is not open. */
long probe_cloexec(long fd) {
    int flags = fcntl((int)fd, F_GETFD);
    return flags < 0 ? -1 : (flags & FD_CLOEXEC) != 0;
}

/* 1 when `fd` is non-blocking, 0 when it is not, -1 when it is not open. */
long probe_nonblocking(long fd) {
    int flags = fcntl((int)fd, F_GETFL);
    return flags < 0 ? -1 : (flags & O_NONBLOCK) != 0;
}

long probe_isatty(long fd) { return isatty((int)fd); }

/* 1 when `fd` is not this process's controlling terminal: the system says `ENOTTY` to its foreground group. */
long probe_not_controlling(long fd) {
    errno = 0;
    return tcgetpgrp((int)fd) < 0 && errno == ENOTTY;
}

/* The rows (0) or the columns (1) the terminal behind `fd` has, or -1. */
long probe_size(long fd, long which) {
    struct winsize size;
    if (ioctl((int)fd, TIOCGWINSZ, &size) != 0) return -1;
    return which == 0 ? size.ws_row : size.ws_col;
}

long probe_close(long fd) { return close((int)fd); }

long probe_pipe(void) {
    int ends[2];
    return pipe(ends) == 0 ? ends[0] : -1;
}

/* A descriptor that was open and is closed. */
long probe_closed(void) {
    int fd = open("/dev/null", O_RDONLY);
    close(fd);
    return fd;
}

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

/* Closes standard input, which the next `open_pair` would take if it could; `probe_input_back` puts it back. */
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

/* Types "hi\n" at `ours` and reads it from `terminal`, writes "yo\n" to `terminal` and reads it at `ours`, with the
 * echo off so that the first does not come back: bit 0 when the first arrived as it was, bit 1 when the second
 * arrived with the carriage return the terminal puts before a newline. */
long probe_exchange(long ours, long terminal) {
    struct termios settings;
    if (tcgetattr((int)terminal, &settings) != 0) return 0;
    settings.c_lflag &= ~(tcflag_t)ECHO;
    if (tcsetattr((int)terminal, TCSANOW, &settings) != 0) return 0;
    char text[16];
    long bits = 0;
    if (write((int)ours, "hi\n", 3) == 3) {
        memset(text, 0, sizeof text);
        long got = 0;
        while (got < 3) {
            struct pollfd wait = {.fd = (int)terminal, .events = POLLIN};
            if (poll(&wait, 1, LIMIT_MS) <= 0) break;
            ssize_t more = read((int)terminal, text + got, (size_t)(3 - got));
            if (more <= 0) break;
            got += more;
        }
        if (got == 3 && memcmp(text, "hi\n", 3) == 0) bits |= 1;
    }
    if (write((int)terminal, "yo\n", 3) == 3) {
        memset(text, 0, sizeof text);
        long got = 0;
        while (got < 4) {
            struct pollfd wait = {.fd = (int)ours, .events = POLLIN};
            if (poll(&wait, 1, LIMIT_MS) <= 0) break;
            ssize_t more = read((int)ours, text + got, (size_t)(4 - got));
            if (more <= 0) break;
            got += more;
        }
        if (got == 4 && memcmp(text, "yo\r\n", 4) == 0) bits |= 2;
    }
    return bits;
}

void probe_limit_back(void) { setrlimit(RLIMIT_NOFILE, &kept_limit); }

/* Which of the two calls that follow the master's making answers a refusal: 0 none, 1 `grantpt`, 2 `unlockpt`. */
static volatile long refusing;

void probe_refuse(long which) { refusing = which; }

int grantpt(int fd) {
    if (refusing == 1) {
        errno = EACCES;
        return -1;
    }
    int (*real)(int) = (int (*)(int))dlsym(RTLD_NEXT, "grantpt");
    return real(fd);
}

int unlockpt(int fd) {
    if (refusing == 2) {
        errno = EPERM;
        return -1;
    }
    int (*real)(int) = (int (*)(int))dlsym(RTLD_NEXT, "unlockpt");
    return real(fd);
}
