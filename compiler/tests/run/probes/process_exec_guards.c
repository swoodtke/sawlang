/* The C half of process_exec_guards.saw: the signal and file facts the scenes ask for by name,
 * and the terminal scenes, which need a session of their own. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include "probe_signal.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

/* ---- Signals ----------------------------------------------------------------------------------- */

/* Makes SIGCHLD ignored, as a program that never waits for its children does. */
void probe_ignore_child(void) { signal(SIGCHLD, SIG_IGN); }

long probe_child_ignored(void) {
    struct sigaction now;
    return sigaction(SIGCHLD, NULL, &now) == 0 && now.sa_handler == SIG_IGN;
}

/* Puts SIGUSR1 at its default: 1 when it was at another disposition. */
long probe_user1_reset(void) {
    struct sigaction now;
    if (sigaction(SIGUSR1, NULL, &now) != 0) return 1;
    long other = now.sa_handler != SIG_DFL;
    signal(SIGUSR1, SIG_DFL);
    return other;
}

/* ---- Files ------------------------------------------------------------------------------------- */

/* The inode of the file at `path`, or 0. */
static long inode_of(const char *path) {
    struct stat now;
    return stat(path, &now) == 0 ? (long)now.st_ino : 0;
}

/* The inode of the file `n<k>` in the directory the environment names, or 0. */
long probe_inode_of_number(long k) {
    const char *dir = getenv("SAW_PROBE_SCENE_DIR");
    char path[1024];
    if (!dir) return 0;
    snprintf(path, sizeof path, "%s/n%ld", dir, k);
    return inode_of(path);
}

/* The descriptors from 3 up that are not open: the lowest `count` of them, in `out`. */
void probe_free_numbers(long *out, long count) {
    long found = 0;
    for (int fd = 3; found < count; fd++) {
        if (fcntl(fd, F_GETFD) < 0) out[found++] = fd;
    }
}

/* Whether descriptor `n` is open and stays open across an exec: what `File.inherited` takes. */
long probe_given_number(long n) {
    int flags = fcntl((int)n, F_GETFD);
    return flags >= 0 && (flags & FD_CLOEXEC) == 0;
}

/* Says which of the files `n0` to `n5` this process holds from number 3 up, as `files NUMBER:INODE
 * ...`; a descriptor of the system under it (Rosetta's) is none of them. */
void probe_dump_files(void) {
    char line[2048];
    size_t at = (size_t)snprintf(line, sizeof line, "files");
    for (int fd = 3; fd < 256; fd++) {
        struct stat now;
        int named = 0;
        if (fcntl(fd, F_GETFD) >= 0 && fstat(fd, &now) == 0 && S_ISREG(now.st_mode)) {
            for (long k = 0; k < 6; k++) named |= probe_inode_of_number(k) == (long)now.st_ino;
        }
        if (named) {
            at += (size_t)snprintf(line + at, sizeof line - at, " %d:%ld", fd, (long)now.st_ino);
        }
    }
    line[at++] = '\n';
    (void)!write(1, line, at);
}

/* Waits, for a few seconds at most, until the terminal on standard input answers no attributes: its
 * other side may be closed some time before the system takes the terminal from this session. */
void probe_wait_terminal_gone(void) {
    struct termios t;
    for (int tries = 0; tries < 3000 && tcgetattr(0, &t) == 0; tries++) usleep(1000);
}

/* ---- A terminal whose session leader is another process --------------------------------------- */

#define LIMIT_SECONDS 12

static double now_seconds(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + (double)t.tv_nsec / 1e9;
}

/* The scene's text, `ready` lines left out, to the standard output. */
static void say(const char *text, size_t count) {
    size_t from = 0;
    while (from < count) {
        const char *end = memchr(text + from, '\n', count - from);
        size_t line = end ? (size_t)(end - (text + from)) + 1 : count - from;
        if (!(line == 6 && memcmp(text + from, "ready\n", 6) == 0)) (void)!write(1, text + from, line);
        from += line;
    }
}

/* Reads what is there on `fd` into the buffer: 1 at the end of the stream. */
static int take(int fd, char *text, size_t *count, size_t size, int wait_ms) {
    struct pollfd p = {fd, POLLIN, 0};
    if (poll(&p, 1, wait_ms) <= 0) return 0;
    ssize_t n = read(fd, text + *count, size - *count - 1);
    if (n > 0) *count += (size_t)n;
    text[*count] = 0;
    return n == 0;
}

/* The program as a child of a session leader that has the pseudo-terminal `slave` as its controlling
 * terminal: the program is in a group of its own that holds the foreground, with the terminal as
 * its input and `out` as its output and errors. It never returns. */
static void run_as_leader(int slave, int master, const int out[2], const int pids[2], char *const argv[], int controls) {
    alarm(LIMIT_SECONDS * 3);
    signal(SIGHUP, SIG_IGN);
    signal(SIGTTOU, SIG_IGN);
    // own group: it is the session leader the terminal needs; it ends by its own alarm, by its parent's kill or with its program.
    setsid();
    ioctl(slave, TIOCSCTTY, 0);
    pid_t scene = fork();
    /* A failed fork answers -1, and `kill(-1, ...)` ends every process of the user. */
    if (scene < 0) _exit(3);
    if (scene == 0) {
        alarm(LIMIT_SECONDS * 2);
        // own group: the program is not in its leader's group, so that the leader's group can hold the foreground against it; its alarm ends it.
        setpgid(0, 0);
        // own group: the foreground of the terminal is this group's, for the program's first raw request; its alarm ends it.
        tcsetpgrp(slave, getpid());
        signal(SIGTTOU, SIG_DFL);
        dup2(slave, 0);
        dup2(out[1], 1);
        dup2(out[1], 2);
        for (int fd = 3; fd < 64; fd++) close(fd);
        execv(argv[0], argv);
        _exit(127);
    }
    (void)!write(pids[1], &scene, sizeof scene);
    close(slave);
    close(master);
    close(pids[1]);
    close(out[1]);
    if (!controls) {
        /* The leader that lasts as long as its program does: the program's end, or the parent's kill, ends it. */
        int status = 0;
        while (waitpid(scene, &status, 0) < 0 && errno == EINTR) {}
        _exit(0);
    }
    char text[4096] = {0};
    size_t count = 0;
    int stopped = 0, ended = 0, eof = 0;
    double deadline = now_seconds() + LIMIT_SECONDS;
    signal(SIGTTOU, SIG_DFL);
    while (!stopped && !(ended && eof) && now_seconds() < deadline) {
        if (!eof) eof = take(out[0], text, &count, sizeof text, 50);
        else poll(NULL, 0, 20);
        int status = 0;
        pid_t got = waitpid(scene, &status, WNOHANG | WUNTRACED);
        if (got == scene) {
            if (WIFSTOPPED(status)) stopped = 1;
            else ended = 1;
        }
    }
    int timed_out = !ended && !stopped;
    if (!ended) {
        probe_signal_child(scene, SIGKILL);
        int status = 0;
        while (waitpid(scene, &status, 0) < 0 && errno == EINTR) {}
    }
    /* What the program wrote before it ended, which the loop may not have read yet. */
    while (!take(out[0], text, &count, sizeof text, 0) && count < sizeof text - 1) {
        struct pollfd p = {out[0], POLLIN, 0};
        if (poll(&p, 1, 0) <= 0) break;
    }
    say(text, count);
    if (stopped) (void)!write(1, "stopped\n", 8);
    if (timed_out) (void)!write(1, "timed out\n", 10);
    _exit(0);
}

/* Runs this program (the environment names it, its mode and its directory) with a pseudo-terminal as
 * its input and its controlling terminal, and says what it printed on the standard output.
 *
 * Without `gone` the leader of the terminal's session watches the program: one that stops, or has not
 * ended in time, is told so in the output and killed. With `gone` this process does, and the terminal
 * goes when the program says `ready`: the other side is closed and the leader is killed, which is how
 * macOS takes a terminal from its session. A program that has not ended in time is killed. Every
 * process made but the program of `gone` is reaped here, and that one is its leader's orphan.
 * Returns 0, or a number that says what could not be made. */
long probe_terminal_scene(long gone) {
    const char *program = getenv("SAW_PROBE_SCENE_PROGRAM");
    const char *mode = getenv("SAW_PROBE_SCENE_MODE");
    const char *dir = getenv("SAW_PROBE_SCENE_DIR");
    if (!program || !mode || !dir) return 1;
    int master = posix_openpt(O_RDWR | O_NOCTTY);
    if (master < 0 || grantpt(master) != 0 || unlockpt(master) != 0) return 2;
    char *name = ptsname(master);
    int slave = name ? open(name, O_RDWR | O_NOCTTY) : -1;
    int out[2], pids[2];
    if (slave < 0 || pipe(out) != 0 || pipe(pids) != 0) return 3;
    char *argv[] = {(char *)program, (char *)mode, (char *)dir, NULL};
    fflush(NULL);
    pid_t leader = fork();
    if (leader < 0) return 4;
    if (leader == 0) {
        close(pids[0]);
        if (gone) close(out[0]);
        run_as_leader(slave, master, out, pids, argv, !gone);
    }
    close(slave);
    close(out[1]);
    close(pids[1]);
    if (!gone) {
        int status = 0;
        while (waitpid(leader, &status, 0) < 0 && errno == EINTR) {}
        close(out[0]);
        close(pids[0]);
        close(master);
        return 0;
    }
    char text[4096] = {0};
    size_t count = 0;
    int dropped = 0, eof = 0;
    double deadline = now_seconds() + LIMIT_SECONDS;
    while (!eof && now_seconds() < deadline) {
        eof = take(out[0], text, &count, sizeof text, 50);
        if (!dropped && strstr(text, "ready\n")) {
            close(master);
            master = -1;
            probe_signal_child(leader, SIGKILL);
            dropped = 1;
        }
    }
    pid_t scene = 0;
    struct pollfd p = {pids[0], POLLIN, 0};
    if (poll(&p, 1, 0) > 0 && read(pids[0], &scene, sizeof scene) != (ssize_t)sizeof scene) scene = 0;
    int timed_out = !eof;
    if (timed_out && scene > 0) probe_signal_child(scene, SIGKILL);
    probe_signal_child(leader, SIGKILL);
    int status = 0;
    while (waitpid(leader, &status, 0) < 0 && errno == EINTR) {}
    say(text, count);
    if (timed_out) (void)!write(1, "timed out\n", 10);
    if (master >= 0) close(master);
    close(out[0]);
    close(pids[0]);
    return 0;
}
