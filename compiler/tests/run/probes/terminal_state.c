/* The C half of terminal_state.saw: the pseudo-terminals the probe makes for itself (it never opens a
 * terminal that is not its own), the twin that asks the system what a terminal says, and the
 * launcher that runs this program again as a child on a terminal. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include "probe_signal.h"
#include <spawn.h>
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

static int master_fd = -1, slave_fd = -1;

/* The lowest descriptor number free at or above 3: a probe that holds the number before and after
 * a call knows the call kept no descriptor. */
long probe_lowest_free(void) {
    int fd = fcntl(0, F_DUPFD_CLOEXEC, 3);
    if (fd >= 0) close(fd);
    return fd;
}

/* The next `tcsetattr` answers -1 with this error number and changes nothing, since neither host lets
 * a test make the system refuse a put-back on demand. */
static long pending_failure;
void probe_tcsetattr_fail(long code) { pending_failure = code; }

int tcsetattr(int fd, int actions, const struct termios *attributes) {
    static int (*real)(int, int, const struct termios *);
    if (!real) real = (int (*)(int, int, const struct termios *))dlsym(RTLD_NEXT, "tcsetattr");
    if (pending_failure) {
        errno = (int)pending_failure;
        pending_failure = 0;
        return -1;
    }
    return real(fd, actions, attributes);
}

/* A pseudo-terminal of `rows` by `columns` that this process holds both ends of. Returns the
 * slave end, which is no controlling terminal of this process. */
long probe_pty_open(long rows, long columns) {
    struct winsize size = {.ws_row = (unsigned short)rows, .ws_col = (unsigned short)columns};
    if (master_fd >= 0) { close(master_fd); close(slave_fd); }
    if (openpty(&master_fd, &slave_fd, NULL, NULL, &size) != 0) return -1;
    return slave_fd;
}

/* The master end goes: the terminal's other end is gone. */
void probe_pty_hang_up(void) { close(master_fd); master_fd = -1; }

/* Whether `ttyname` (the system's own answer) for `fd` is `name`. */
long probe_name_is(long fd, const char *name) {
    char path[4096];
    return ttyname_r((int)fd, path, sizeof path) == 0 && strcmp(path, name) == 0;
}

/* The size the system gives: rows when `which` is 0, else columns. */
long probe_size(long fd, long which) {
    struct winsize size;
    if (ioctl((int)fd, TIOCGWINSZ, &size) != 0) return -1;
    return which == 0 ? size.ws_row : size.ws_col;
}

/* Whether `fd` has the line editing and echo it starts with. */
long probe_term_cooked(long fd) {
    struct termios t;
    return tcgetattr((int)fd, &t) == 0 && (t.c_lflag & ICANON) && (t.c_lflag & ECHO);
}

/* Changes the size of the terminal whose master end is `fd`; the system sends the foreground group
 * SIGWINCH. */
void probe_resize(long fd, long rows, long columns) {
    struct winsize size = {.ws_row = (unsigned short)rows, .ws_col = (unsigned short)columns};
    ioctl((int)fd, TIOCSWINSZ, &size);
}

long probe_my_group(void) { return getpgrp(); }

/* A group of another session that this program makes, and its leader's pid; ended by
 * `probe_other_session_end`. */
static pid_t other_session;
long probe_other_session_group(void) {
    int ready[2];
    if (pipe(ready) != 0) return -1;
    other_session = fork();
    if (other_session == 0) {
        setsid(); // own group: the child waits at most two minutes, and the probe ends it sooner
        write(ready[1], "x", 1);
        for (time_t end = time(NULL) + 120; time(NULL) < end;) sleep(1);
        _exit(0);
    }
    char c;
    read(ready[0], &c, 1);
    return other_session;
}
void probe_other_session_end(void) {
    if (other_session > 0) { probe_signal_child(other_session, SIGKILL); waitpid(other_session, NULL, 0); }
}

/* A job in a group of its own that this program makes and that only waits: its group number, or
 * -1. Ended by `probe_job_end`. */
static pid_t job_pid;
long probe_job_start(void) {
    posix_spawn_file_actions_t actions;
    posix_spawnattr_t attributes;
    char *const arguments[] = {"sleep", "100", NULL};
    char *none[] = {NULL};
    posix_spawn_file_actions_init(&actions);
    posix_spawnattr_init(&attributes);
    // own group: the job is one `sleep 100`, which ends by itself, and the probe ends it sooner
    posix_spawnattr_setflags(&attributes, POSIX_SPAWN_SETPGROUP);
    // own group: the same job
    posix_spawnattr_setpgroup(&attributes, 0);
    if (posix_spawnp(&job_pid, "sleep", &actions, &attributes, arguments, none) != 0) return -1;
    setpgid(job_pid, job_pid); // own group: the same job, set from this side as well
    return job_pid;
}
void probe_job_end(void) {
    if (job_pid > 0) { probe_signal_child(job_pid, SIGKILL); waitpid(job_pid, NULL, 0); }
}

/* Runs this program again as `mode` in a session of its own: with `controlling` nonzero, on a new
 * pseudo-terminal of `rows` by `columns` that is the session's terminal, standard input and
 * descriptor 3 being the slave end and descriptor 4 the master end, and with it zero, with
 * standard input /dev/null and no terminal at all. Standard output is this one's. Returns the
 * program's status, or 255 plus the signal that ended it. The program has no environment:
 * `leaks --atExit`, which may be running this one, must not run again in it. */
long probe_run_session(const char *mode, long rows, long columns, long controlling) {
    struct winsize size = {.ws_row = (unsigned short)rows, .ws_col = (unsigned short)columns};
    int master = -1, slave = -1;
    if (controlling) {
        if (openpty(&master, &slave, NULL, NULL, &size) != 0) return -1;
        fcntl(master, F_SETFD, FD_CLOEXEC);
        fcntl(slave, F_SETFD, FD_CLOEXEC);
    }
    const char *self = self_path();
    char *none[] = {NULL};
    char *const arguments[] = {(char *)self, "child", (char *)mode, NULL};
    pid_t leader = fork();
    if (leader == 0) {
        // own group: the child runs one fixed scenario and ends, and its terminal's master closes with this probe
        setsid();
        if (controlling) {
            ioctl(slave, TIOCSCTTY, 0);
            dup2(slave, 3);
            dup2(master, 4);
            dup2(slave, 0);
        } else {
            int null = open("/dev/null", O_RDONLY);
            dup2(null, 0);
        }
        execve(self, arguments, none);
        _exit(127);
    }
    if (controlling) close(slave);
    int status;
    waitpid(leader, &status, 0);
    if (controlling) close(master);
    return WIFEXITED(status) ? WEXITSTATUS(status) : 255 + WTERMSIG(status);
}
