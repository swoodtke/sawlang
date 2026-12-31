/* The C half of process_front_start.saw: a pseudo-terminal of the probe's own, the session of a
 * shell that is a job on it, and a stand-in for the C library's call that sets the foreground group.
 *
 * The stand-in holds a call for a while before it asks the terminal. The runtime's child makes it
 * between `fork` and `execve`, and a launch whose parent took the front after the start would
 * make it long after the program had begun; with the hold, the program has read by then and the
 * break shows every time, where a start without the hold races and is red once in many. The probe
 * holds only the one start it tests. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <dirent.h>
#include <poll.h>
#include <signal.h>
#include "probe_signal.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>
#ifdef __APPLE__
#include <libproc.h>
#include <mach-o/dyld.h>
#include <sys/proc_info.h>
#include <util.h>
#else
#include <pty.h>
#endif

/* How long a wait for the end of the scenes, or for the leader, lasts at most, in milliseconds. Nothing
 * is asserted about the time: a wait that reaches it fails with the screen it had. */
#define LIMIT_MS 60000
#define SCREEN_SIZE (1 << 20)
#define LEADER_SECONDS 120

static int master = -1;
static char screen[SCREEN_SIZE];
static long screen_len;
static volatile long hold_ms;
static volatile long stop_in_child;
static pid_t stopper;

void probe_alarm(long seconds) { alarm((unsigned)seconds); }

void probe_hold(long ms) { hold_ms = ms; }

/* While on, a child that takes the front sends itself the signal of Ctrl-Z there: it is pending while the
 * launch has the signals blocked, and acts the moment it unblocks them, which is where a key typed at that
 * moment would. The process that switches it on is not stopped. */
void probe_stop_in_child(long on) {
    stopper = getpid();
    stop_in_child = on;
}

/* The stand-in. Everything it calls is safe between `fork` and `execve`. */
// own group: this only puts a group of the caller's in front, and each program of one ends by its alarm
int tcsetpgrp(int fd, pid_t group) {
    long ms = hold_ms;
    if (ms > 0) {
        struct timespec t = {ms / 1000, (ms % 1000) * 1000000L};
        while (nanosleep(&t, &t) != 0 && errno == EINTR) {}
    }
    int rc = ioctl(fd, TIOCSPGRP, &group);
    pid_t me = getpid();
    if (stop_in_child && me != stopper) probe_signal_child(me, SIGTSTP);
    return rc;
}

/* The open descriptors of the process `pid`, listed from outside: how many, or -1; their numbers by `probe_fd`. */
#define FD_LIST_MAX 1024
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

/* Whether this is an x86_64 program under Rosetta. Its threads may block inside it for ever when one of them
 * starts programs beside another that does too, so the scene of the launching thread is left out there. */
long probe_emulated(void) {
#if defined(__linux__) && defined(__x86_64__)
    return access("/proc/sys/fs/binfmt_misc/rosetta", F_OK) == 0 || access("/run/rosetta/rosetta", F_OK) == 0;
#else
    return 0;
#endif
}

static volatile long launches_done;
static volatile long launches_stop;

void probe_launch_counted(void) { __atomic_add_fetch(&launches_done, 1, __ATOMIC_SEQ_CST); }
long probe_launches(void) { return __atomic_load_n(&launches_done, __ATOMIC_SEQ_CST); }
void probe_launches_stop(long on) { __atomic_store_n(&launches_stop, on, __ATOMIC_SEQ_CST); }
long probe_launches_stopped(void) { return __atomic_load_n(&launches_stop, __ATOMIC_SEQ_CST); }
void probe_nap(long ms) { usleep((useconds_t)ms * 1000); }

static volatile long exec_hold_ms;
static long held_child;

void probe_hold_exec(long ms) { exec_hold_ms = ms; }

/* Writes `HELD <pid>` to the terminal, as the child's own pid: the terminal's side types Ctrl-Z at it, and
 * ends that pid if the scene fails. Safe between `fork` and `execve`. */
static void say_held(void) {
    char text[40] = "HELD ";
    int at = 5;
    char digits[24];
    int n = 0;
    long pid = (long)getpid();
    do {
        digits[n++] = (char)('0' + pid % 10);
        pid /= 10;
    } while (pid > 0);
    while (n > 0) text[at++] = digits[--n];
    text[at++] = '\n';
    (void)!write(1, text, (size_t)at);
}

/* The stand-in for the call that starts the program, which the launch's child makes after it took the
 * front and unblocked its signals: while it holds the call, the child is in front and is not the program
 * yet, and the terminal's side types Ctrl-Z. Everything it calls is safe between `fork` and `execve`. */
int execve(const char *path, char *const argv[], char *const envp[]) {
    long ms = exec_hold_ms;
    if (ms > 0) {
        say_held();
        struct timespec t = {ms / 1000, (ms % 1000) * 1000000L};
        while (nanosleep(&t, &t) != 0 && errno == EINTR) {}
    }
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    return (int)syscall(SYS_execve, path, argv, envp);
#pragma clang diagnostic pop
}

static int other_master = -1;
static char other_name[128];

/* Opens a pseudo-terminal that belongs to no session of this program, so that no process here has it as its
 * controlling terminal: the length of its slave's path, or -1. */
long probe_other_terminal(void) {
    int slave = -1;
    if (openpty(&other_master, &slave, other_name, NULL, NULL) != 0) return -1;
    fcntl(other_master, F_SETFD, FD_CLOEXEC);
    close(slave);
    return (long)strlen(other_name);
}

long probe_other_byte(long at) { return at >= 0 && at < (long)strlen(other_name) ? (unsigned char)other_name[at] : 0; }

void probe_other_close(void) {
    if (other_master >= 0) close(other_master);
    other_master = -1;
}

static long now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000L + t.tv_nsec / 1000000L;
}

/* The lowest descriptor number that is free. */
long probe_lowest_free(void) {
    int fd = dup(0);
    if (fd >= 0) close(fd);
    return fd;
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

/* Reads what the terminal has printed into the screen, waiting at most `ms`: 1 for more, 0 for nothing
 * yet, -1 once the terminal has no writer left. */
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

/* Runs this program again as `mode`, the job of a session whose terminal is a new pseudo-terminal,
 * after the leader has put it in front, and answers the leader's pid, or -1. */
long probe_start(const char *mode) {
    struct winsize size = {.ws_row = 50, .ws_col = 400};
    int slave = -1;
    screen_len = 0;
    screen[0] = 0;
    held_child = 0;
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
        /* The shell runs in a group of its own, a child of this leader's, and waits for the leader to put
         * it in front before it runs. */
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
        tcsetpgrp(0, shell);   // own group: the shell, put in front
        close(gate[0]);
        close(gate[1]);
        int status = 0;
        while (waitpid(shell, &status, 0) < 0 && errno == EINTR) {}
        _exit(WIFEXITED(status) ? WEXITSTATUS(status) : 100 + (WIFSIGNALED(status) ? WTERMSIG(status) : 0));
    }
    close(slave);
    return leader;
}

static long count_of(const char *text) {
    long n = 0;
    for (char *at = strstr(screen, text); at; at = strstr(at + 1, text)) n++;
    return n;
}

/* Types a line for each program that says it waits for one, until the shell says it is done: 1 when it
 * did, 0 when the limit came first or the terminal closed. */
long probe_serve(void) {
    long end = now_ms() + LIMIT_MS;
    long served = 0;
    int typed_stop = 0;
    for (;;) {
        long waiting = count_of("READER-WAITS");
        while (served < waiting) {
            (void)!write(master, "x\n", 2);
            served++;
        }
        /* A child that says it is held is in front and not yet the program: the next key of the scenes, once
         * for each (Ctrl-Z, Ctrl-C, Ctrl-Z, Ctrl-Z). */
        static const char keys[] = {0x1a, 0x03, 0x1a, 0x1a};
        long held = count_of("HELD ");
        while (typed_stop < held && typed_stop < 4) {
            char *at = screen;
            for (long i = 0; i <= typed_stop && at; i++) at = strstr(i ? at + 1 : at, "HELD ");
            if (!at || !strchr(at, '\n')) break;
            held_child = atol(at + 5);
            (void)!write(master, &keys[typed_stop], 1);
            typed_stop++;
        }
        if (strstr(screen, "FRONT-END")) return 1;
        if (now_ms() >= end) return 0;
        if (take(50) < 0) return strstr(screen, "FRONT-END") != NULL;
    }
}

/* Prints the shell's result lines, those that begin `r: `, in order and without that. */
void probe_print_results(void) {
    for (char *line = strstr(screen, "r: "); line; line = strstr(line + 1, "r: ")) {
        if (line != screen && line[-1] != '\n') continue;
        char *stop = line + 3;
        while (*stop && *stop != '\r' && *stop != '\n') stop++;
        (void)!write(1, line + 3, (size_t)(stop - (line + 3)));
        (void)!write(1, "\n", 1);
    }
}

/* The screen, as a failure shows it. */
void probe_print_screen(void) {
    while (take(0) > 0) {}
    (void)!write(1, "-- the screen had:\n", 19);
    for (long i = 0; i < screen_len; i++)
        if (screen[i] != '\r') (void)!write(1, screen + i, 1);
    (void)!write(1, "\n-- end of the screen\n", 22);
}

/* Waits for the terminal to have no writer left, then for the leader: its exit status, 1000 + n when
 * signal n ended it, -1 when the limit came first (and then the leader is ended). */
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
    /* A child held and stopped by the scene's Ctrl-Z that nobody went on with: SIGKILL ends a stopped one. */
    if (held_child > 1) probe_signal_child(held_child, SIGKILL);
    /* A shell that a default `SIGTTOU` stopped says its pid; the end of the leader's session would end it too. */
    char *named = strstr(screen, "SHELL-PID ");
    long shell = named ? atol(named + 10) : 0;
    if (shell > 1) probe_signal_child(shell, SIGKILL);
    if (leader > 1) {
        probe_signal_child(leader, SIGKILL);
        waitpid((pid_t)leader, NULL, 0);
    }
    if (master >= 0) close(master);
    master = -1;
}
