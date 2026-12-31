/* The C half of terminal_settings.saw: the pseudo-terminals the probe makes for itself (it never opens a
 * terminal that is not its own), the twin, which asks the system and never std what a terminal is set
 * to, and the launchers that run this program again, as the leader of a session on a terminal or as
 * a process of that session, and wait for it without being stopped by it. */
#define _GNU_SOURCE
#include <dlfcn.h>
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

/* How long a launcher waits for a child, in milliseconds, before it ends it. The children end by
 * themselves and carry an alarm of their own; this only keeps a stopped one from holding the probe. */
#define WAIT_LIMIT_MS 60000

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

/* A pseudo-terminal that this process holds both ends of; returns the slave end, which is no controlling
 * terminal of this process. */
long probe_pty_open(long rows, long columns) {
    struct winsize size = {.ws_row = (unsigned short)rows, .ws_col = (unsigned short)columns};
    if (master_fd >= 0) { close(master_fd); close(slave_fd); }
    if (openpty(&master_fd, &slave_fd, NULL, NULL, &size) != 0) return -1;
    return slave_fd;
}

/* The master end goes: the terminal's other end is gone. */
void probe_pty_hang_up(void) { close(master_fd); master_fd = -1; }

/* The next `tcsetattr` of the program answers -1 with this error number and changes nothing, since no
 * test makes a host refuse a change on demand. The twin below never goes through it. */
static long pending_failure;
void probe_tcsetattr_fail(long code) { pending_failure = code; }

/* The next `tcsetattr` of the program waits this many milliseconds before it asks the system, so that a
 * thread can act while it is under way, and says so in `entered`. `applied` is the scene's own mark that
 * the caller of that `tcsetattr` has its answer. */
static long hold_ms;
static int entered, applied;
void probe_tcsetattr_hold(long ms) { __atomic_store_n(&hold_ms, ms, __ATOMIC_SEQ_CST); }
void probe_mark_applied(void) { __atomic_store_n(&applied, 1, __ATOMIC_SEQ_CST); }

/* A thread's wait for a mark. It ends by itself after a few seconds, so that a scene whose other half
 * never comes is not held by it; the scene's own limit is the rule. */
static void wait_for_mark(int *mark) {
    for (int looks = 0; looks < 5000 && !__atomic_load_n(mark, __ATOMIC_SEQ_CST); looks++) usleep(1000);
}
void probe_wait_entered(void) { wait_for_mark(&entered); }
void probe_wait_applied(void) { wait_for_mark(&applied); }

static int (*real_tcsetattr)(int, int, const struct termios *);

int tcsetattr(int fd, int actions, const struct termios *attributes) {
    if (!real_tcsetattr) real_tcsetattr = (int (*)(int, int, const struct termios *))dlsym(RTLD_NEXT, "tcsetattr");
    if (pending_failure) {
        errno = (int)pending_failure;
        pending_failure = 0;
        return -1;
    }
    long ms = __atomic_exchange_n(&hold_ms, 0, __ATOMIC_SEQ_CST);
    if (ms > 0) {
        __atomic_store_n(&entered, 1, __ATOMIC_SEQ_CST);
        struct timespec t = {ms / 1000, (ms % 1000) * 1000000L};
        while (nanosleep(&t, &t) != 0 && errno == EINTR) {}
    }
    return real_tcsetattr(fd, actions, attributes);
}

/* A scene that may not return ends by the system after `seconds`: `SIGALRM` at its default, which the
 * leader's own status says. */
void probe_limit(long seconds) { alarm((unsigned)seconds); }

/* Types `text` at the master end of the pseudo-terminal `probe_pty_open` made. */
long probe_master_write(const char *text) {
    long n = (long)strlen(text);
    return write(master_fd, text, (size_t)n) == n ? 0 : -1;
}

/* Waits until the typed keys are readable at the slave end. Linux hands them to the line discipline from
 * a worker, so a change made before then finds nothing to drop; the wait ends by itself after a few
 * seconds, and the scene's own limit is the rule. */
void probe_keys_arrived(void) {
    struct pollfd one = {.fd = slave_fd, .events = POLLIN};
    poll(&one, 1, 5000);
}

/* Reads and drops whatever the master end holds, which is what the terminal echoed, and so leaves no
 * output for a change that waits for it to be sent. */
void probe_master_empty(void) {
    char buffer[256];
    for (;;) {
        struct pollfd one = {.fd = master_fd, .events = POLLIN};
        if (poll(&one, 1, 0) <= 0 || !(one.revents & POLLIN)) return;
        if (read(master_fd, buffer, sizeof buffer) <= 0) return;
    }
}

/* The twin's own change of a terminal, with `SIGTTOU` blocked as a process in the background needs. */
static int twin_set(int fd, const struct termios *wanted) {
    if (!real_tcsetattr) real_tcsetattr = (int (*)(int, int, const struct termios *))dlsym(RTLD_NEXT, "tcsetattr");
    sigset_t one, before;
    sigemptyset(&one);
    sigaddset(&one, SIGTTOU);
    pthread_sigmask(SIG_BLOCK, &one, &before);
    int rc = real_tcsetattr(fd, TCSANOW, wanted);
    pthread_sigmask(SIG_SETMASK, &before, NULL);
    return rc;
}

/* The settings of `fd` kept in `slot`. */
static struct termios kept[2];
void probe_term_snapshot(long fd, long slot) { tcgetattr((int)fd, &kept[slot]); }

/* Which fields of `fd` differ from `slot`, one bit each: the four flag words are bits 0 to 3, the two
 * speeds 4 and 5 and each special key `8 + its index`; -1 when the system will not say. The bytes of a
 * `termios` between its fields are set by nothing, so only fields are read. `PENDIN` is the kernel's own
 * mark that a change of line editing left input to retype: it comes and goes with a change and is no part
 * of what a program sets. */
long probe_term_diff(long fd, long slot) {
    struct termios now;
    if (tcgetattr((int)fd, &now) != 0) return -1;
    const struct termios *was = &kept[slot];
    long mask = 0;
    if (now.c_iflag != was->c_iflag) mask |= 1L << 0;
    if (now.c_oflag != was->c_oflag) mask |= 1L << 1;
    if (now.c_cflag != was->c_cflag) mask |= 1L << 2;
    if ((now.c_lflag & ~(tcflag_t)PENDIN) != (was->c_lflag & ~(tcflag_t)PENDIN)) mask |= 1L << 3;
    if (cfgetispeed(&now) != cfgetispeed(was)) mask |= 1L << 4;
    if (cfgetospeed(&now) != cfgetospeed(was)) mask |= 1L << 5;
    for (int k = 0; k < NCCS; k++)
        if (now.c_cc[k] != was->c_cc[k]) mask |= 1L << (8 + k);
    return mask;
}

/* Sets `fd` to values no program leaves it at, in each kind of field: all four flag words, the interrupt,
 * erase, kill, end-of-file and suspend keys, and both speeds. A settings call that drops a field is seen. */
void probe_term_mark(long fd) {
    struct termios t;
    if (tcgetattr((int)fd, &t) != 0) return;
    t.c_iflag |= IGNPAR | INPCK;
    t.c_iflag &= ~(tcflag_t)ICRNL;
    t.c_oflag &= ~(tcflag_t)ONLCR;
    t.c_cflag |= PARENB;
    t.c_lflag |= ECHOKE | ECHOCTL;
    t.c_lflag &= ~(tcflag_t)ECHOE;
    t.c_cc[VINTR] = 7;
    t.c_cc[VERASE] = 24;
    t.c_cc[VKILL] = 25;
    t.c_cc[VEOF] = 5;
    t.c_cc[VSUSP] = 26 + 1;
    cfsetispeed(&t, B19200);
    cfsetospeed(&t, B19200);
    twin_set((int)fd, &t);
}

/* Makes `fd` echo nothing and read by lines no more, as a program that died raw would leave it. */
void probe_term_perturb(long fd) {
    struct termios t;
    if (tcgetattr((int)fd, &t) != 0) return;
    t.c_lflag &= ~(tcflag_t)(ECHO | ICANON);
    t.c_cc[VMIN] = 1;
    twin_set((int)fd, &t);
}

/* Whether `fd` is raw as `Terminal.raw` makes it: no echo, no line editing, a key at a time. */
long probe_term_is_raw(long fd) {
    struct termios t;
    if (tcgetattr((int)fd, &t) != 0) return 0;
    return !(t.c_lflag & (ECHO | ICANON)) && t.c_cc[VMIN] == 1 && t.c_cc[VTIME] == 0;
}

/* Waits for `pid`, a child of this program, and says how it went: its exit status, `1000 + n` when
 * signal `n` ended it, `2000 + n` when signal `n` stopped it (and then ends it), -1 when it did not
 * end in the limit (and then ends it). */
long probe_wait(long pid) {
    if (pid <= 0) return -1;
    for (long waited = 0; waited < WAIT_LIMIT_MS; waited += 5) {
        int status;
        pid_t got = waitpid((pid_t)pid, &status, WUNTRACED | WNOHANG);
        if (got == (pid_t)pid) {
            if (WIFSTOPPED(status)) {
                long stopped = 2000 + WSTOPSIG(status);
                probe_signal_child(pid, SIGKILL);
                waitpid((pid_t)pid, &status, 0);
                return stopped;
            }
            return WIFEXITED(status) ? WEXITSTATUS(status) : 1000 + WTERMSIG(status);
        }
        if (got < 0) return -1;
        usleep(5000);
    }
    int status;
    probe_signal_child(pid, SIGKILL);
    waitpid((pid_t)pid, &status, 0);
    return -1;
}

/* Runs this program again as `mode`, in the caller's session: in a group of its own when `own_group` is
 * nonzero, so that it is in the background of the terminal the caller holds, and in the caller's group
 * otherwise. Returns its pid, or -1. The child carries an alarm. */
long probe_spawn_self(const char *mode, long own_group) {
    const char *self = self_path();
    char *none[] = {NULL};
    char *const arguments[] = {(char *)self, "child", (char *)mode, NULL};
    pid_t pid = fork();
    if (pid < 0) return -1;
    if (pid == 0) {
        alarm(60);
        // own group: the child is in the background of its parent's terminal, ends by itself or by its alarm, and is waited for
        if (own_group) setpgid(0, 0);
        execve(self, arguments, none);
        _exit(127);
    }
    return pid;
}

/* Runs this program again as `mode` in a session of its own, on a new pseudo-terminal that is the session's
 * terminal, standard input and descriptor 3 being the slave end. Standard output is this one's. Returns the
 * program's status as `probe_wait` does. The program has no environment: `leaks --atExit`, which may be
 * running this one, must not run again in it. */
long probe_run_session(const char *mode) {
    struct winsize size = {.ws_row = 33, .ws_col = 101};
    int master = -1, slave = -1;
    if (openpty(&master, &slave, NULL, NULL, &size) != 0) return -1;
    fcntl(master, F_SETFD, FD_CLOEXEC);
    fcntl(slave, F_SETFD, FD_CLOEXEC);
    const char *self = self_path();
    char *none[] = {NULL};
    char *const arguments[] = {(char *)self, "child", (char *)mode, NULL};
    pid_t leader = fork();
    if (leader < 0) {
        close(master);
        close(slave);
        return -1;
    }
    if (leader == 0) {
        alarm(120);
        // own group: the leader runs one fixed scenario and ends by itself or by its alarm, and its terminal's master closes with this probe
        setsid();
        ioctl(slave, TIOCSCTTY, 0);
        dup2(slave, 3);
        dup2(slave, 0);
        execve(self, arguments, none);
        _exit(127);
    }
    close(slave);
    long status = probe_wait(leader);
    close(master);
    return status;
}
