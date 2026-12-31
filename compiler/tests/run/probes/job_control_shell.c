/* The C half of job_control_shell.saw: the screen and the keyboard of a shell. It opens a pseudo-terminal
 * of the probe's own, runs this program again as a job of a session on it, keeps everything the
 * terminal prints, and types only when asked to, which the probe does once the screen shows what it waits for.
 * Each wait for a text has a limit of its own. The twin reads the terminal's settings from the master end,
 * so it asks the system and never std. */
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
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>
#ifdef __APPLE__
#include <mach-o/dyld.h>
#include <util.h>
#else
#include <pty.h>
#endif

/* How long one wait for a text, for the end of the shell, or for a program to be gone lasts at most, in
 * milliseconds. A wait that reaches it fails with what the screen had; nothing is asserted about the time. */
#define LIMIT_MS 20000
#define SCREEN_SIZE (1 << 20)
#define LEADER_SECONDS 90

static int master = -1;
static char screen[SCREEN_SIZE];
static long screen_len;

static long now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000L + t.tv_nsec / 1000000L;
}

void probe_alarm(long seconds) { alarm((unsigned)seconds); }

long probe_is_macos(void) {
#ifdef __APPLE__
    return 1;
#else
    return 0;
#endif
}

static const char *self_path(void) {
    static char path[4096];
#ifdef __APPLE__
    uint32_t size = sizeof path;
    if (_NSGetExecutablePath(path, &size) != 0) return NULL;
#else
    ssize_t n = readlink("/proc/self/exe", path, sizeof path - 1);
    if (n < 0) return NULL;
    path[n] = 0;
#endif
    return path;
}

/* Reads what the terminal has printed into the screen, waiting at most `ms`. Answers 1 for more, 0 for
 * nothing yet and -1 once the terminal has no writer left. */
static int take(int ms) {
    struct pollfd wait = {.fd = master, .events = POLLIN};
    int ready = poll(&wait, 1, ms);
    if (ready < 0) return errno == EINTR ? 0 : -1;
    if (ready == 0) return 0;
    char buffer[4096];
    ssize_t got = read(master, buffer, sizeof buffer);
    if (got <= 0) return -1;
    if (screen_len + got >= SCREEN_SIZE) got = SCREEN_SIZE - 1 - screen_len;
    memcpy(screen + screen_len, buffer, (size_t)got);
    screen_len += got;
    screen[screen_len] = 0;
    return 1;
}

/* Runs this program again as `mode`, the leader of a session whose terminal is a new pseudo-terminal, and
 * answers the leader's pid, or -1. */
long probe_start(const char *mode) {
    struct winsize size = {.ws_row = 50, .ws_col = 400};
    int slave = -1;
    if (openpty(&master, &slave, NULL, NULL, &size) != 0) return -1;
    fcntl(master, F_SETFD, FD_CLOEXEC);
    fcntl(slave, F_SETFD, FD_CLOEXEC);
    const char *self = self_path();
    char *none[] = {NULL};
    char *const arguments[] = {(char *)self, (char *)mode, NULL};
    pid_t leader = fork();
    if (leader < 0) {
        close(master);
        close(slave);
        return -1;
    }
    if (leader == 0) {
        // own group: this leader waits for the shell and ends, and its alarm ends it if it does not
        setsid();
        alarm(LEADER_SECONDS);
        ioctl(slave, TIOCSCTTY, 0);
        dup2(slave, 0);
        dup2(slave, 1);
        dup2(slave, 2);
        /* The shell runs in a group of its own that this leader, in another group of the session, is the
         * parent of: such a group is not orphaned, so Ctrl-Z would stop it as it stops a shell that a login
         * started. It waits for the leader to put it in front before it runs. */
        int gate[2];
        if (pipe(gate) != 0) _exit(127);
        pid_t shell = fork();
        /* Never on to a `kill` with -1, which is every process of this user. */
        if (shell < 0) _exit(127);
        if (shell == 0) {
            // own group: the shell is a job of this leader's terminal and ends by itself, by its alarm, or with its leader
            setpgid(0, 0);
            alarm(LEADER_SECONDS);
            close(gate[1]);
            char byte;
            (void)!read(gate[0], &byte, 1);
            execve(self, arguments, none);
            _exit(127);
        }
        setpgid(shell, shell); // own group: the shell, set from this side as well
        tcsetpgrp(0, shell); // own group: the shell, put in front
        close(gate[0]);
        close(gate[1]);
        int status = 0;
        while (waitpid(shell, &status, 0) < 0 && errno == EINTR) {}
        _exit(WIFEXITED(status) ? WEXITSTATUS(status) : 100 + (WIFSIGNALED(status) ? WTERMSIG(status) : 0));
    }
    close(slave);
    return leader;
}

/* Types `keys` as a person would. */
void probe_type(const char *keys) { (void)!write(master, keys, strlen(keys)); }

/* Waits until `text` is on the screen at or after `from`, and answers where it ends; -1 when the limit came
 * first or the terminal closed. */
long probe_expect(const char *text, long from) {
    long end = now_ms() + LIMIT_MS;
    for (;;) {
        char *found = strstr(screen + from, text);
        if (found) return (long)(found - screen) + (long)strlen(text);
        if (now_ms() >= end) return -1;
        if (take(100) < 0) {
            found = strstr(screen + from, text);
            return found ? (long)(found - screen) + (long)strlen(text) : -1;
        }
    }
}

/* Where the screen ends now, after taking what is there. */
long probe_screen_end(void) {
    while (take(0) > 0) {}
    return screen_len;
}

/* The screen, as the failure of a wait shows it. */
void probe_print_screen(void) {
    while (take(0) > 0) {}
    (void)!write(1, "-- the screen had:\n", 19);
    for (long i = 0; i < screen_len; i++)
        if (screen[i] != '\r') (void)!write(1, screen + i, 1);
    (void)!write(1, "\n-- end of the screen\n", 22);
}

/* The number that follows `marker` at or after `from`, or -1. */
long probe_number_after(const char *marker, long from) {
    char *found = strstr(screen + from, marker);
    if (!found) return -1;
    char *digits = found + strlen(marker);
    char *stop;
    long number = strtol(digits, &stop, 10);
    return stop == digits ? -1 : number;
}

/* Whether the terminal has the local flag `name` set: 1, 0, or -1 when the system will not say. This asks
 * the master end, which answers for the terminal's one set of settings. */
long probe_flag(const char *name) {
    struct termios t;
    if (tcgetattr(master, &t) != 0) return -1;
    if (!strcmp(name, "icanon")) return (t.c_lflag & ICANON) != 0;
    if (!strcmp(name, "echo")) return (t.c_lflag & ECHO) != 0;
    if (!strcmp(name, "echoctl")) return (t.c_lflag & ECHOCTL) != 0;
    if (!strcmp(name, "isig")) return (t.c_lflag & ISIG) != 0;
    return -1;
}

/* Waits until the local flag `name` is `value` (0 or 1): 1 when it is, 0 when the limit came first. */
long probe_wait_flag(const char *name, long value) {
    long end = now_ms() + LIMIT_MS;
    for (;;) {
        if (probe_flag(name) == value) return 1;
        if (now_ms() >= end) return 0;
        usleep(2000);
    }
}

/* Waits for the terminal to have no writer left, which is when the shell and every program it started that
 * held the terminal are gone, then for the leader: its exit status, 1000 + n when signal n ended it, -1 when
 * the limit came first (and then the leader is ended). */
long probe_finish(long leader) {
    if (leader <= 1) return -1;
    long end = now_ms() + LIMIT_MS;
    while (now_ms() < end && take(100) >= 0) {}
    for (;;) {
        int status;
        pid_t got = waitpid((pid_t)leader, &status, WNOHANG);
        if (got == (pid_t)leader) return WIFEXITED(status) ? WEXITSTATUS(status) : 1000 + WTERMSIG(status);
        if (got < 0) return -1;
        if (now_ms() >= end) break;
        usleep(5000);
    }
    probe_signal_child(leader, SIGKILL);
    waitpid((pid_t)leader, NULL, 0);
    return -1;
}

/* Ends the leader and closes the terminal after a failure. The leader is a child of this program. */
void probe_abort(long leader) {
    if (leader > 1) {
        probe_signal_child(leader, SIGKILL);
        waitpid((pid_t)leader, NULL, 0);
    }
    if (master >= 0) close(master);
    master = -1;
}

/* Whether `pid` is gone, waiting for it at most the limit; a program that is still there is ended, so
 * that a failure leaves nothing behind. Answers 1 for gone and 0 for ended by this call. */
long probe_gone(long pid) {
    if (pid <= 1) return 0;
    long end = now_ms() + LIMIT_MS;
    while (now_ms() < end) {
        if (probe_signal_child(pid, 0) != 0 && errno == ESRCH) return 1;
        usleep(5000);
    }
    probe_signal_child(pid, SIGKILL);
    return 0;
}

/* Whether `text` is on the screen at or after `from`, as it stands now. */
long probe_has(const char *text, long from) {
    while (take(0) > 0) {}
    return strstr(screen + from, text) != NULL;
}
