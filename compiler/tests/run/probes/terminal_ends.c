/* The C half of terminal_ends.saw. For each scenario it makes a pseudo-terminal of its own (it
 * never opens a terminal that is not its own), runs this program again as a child on it, does what
 * the scenario says (a signal to the child, a key on the terminal) and reads the terminal's
 * attributes from outside, with the descriptor it holds, when the child has ended.
 *
 * The child leads the terminal's foreground group and a helper process of this one is the
 * session's leader, so a key that sends a signal reaches the child. The helper outlives the child
 * until the scenario is read: a session's leader that ends hangs its terminal up. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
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

#define WAIT_MS 10000
#define QUIET_MS 300
#define ENDED_BY(signal) (256 + (signal))
#define STOPPED_BY(signal) (1000 + (signal))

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

static void nothing(int signal_number) { (void)signal_number; }

/* Whether the terminal behind `fd` is raw as `mode` says, or cooked when `mode` is 0. */
static int terminal_is(int fd, int mode) {
    struct termios t;
    if (tcgetattr(fd, &t) != 0) return 0;
    if (mode == 0) return (t.c_lflag & ICANON) && (t.c_lflag & ECHO);
    if (t.c_lflag & (ECHO | ICANON | IEXTEN)) return 0;
    if (mode == 1 && (t.c_lflag & ISIG)) return 0;
    if (mode == 2 && !(t.c_lflag & ISIG)) return 0;
    return 1;
}

/* One scenario's state. */
struct run {
    int master, slave;      /* the terminal's two ends, held here */
    int ready[2];           /* the child's bytes to this program */
    int report[2];          /* the leader's messages: pid, then how the child ended */
    int release[2];         /* this program lets the leader go */
    pid_t leader, child;
    long ended;             /* how the child ended, or 0 */
    int failed;
    const char *name;
};

static void fail(struct run *r, const char *what, long a, long b) {
    if (!r->failed) fprintf(stderr, "scenario %s: %s (%ld, %ld)\n", r->name, what, a, b);
    r->failed = 1;
}

/* Whether `fd` has a byte to read within `ms`. */
static int readable(int fd, int ms) {
    struct pollfd p = {.fd = fd, .events = POLLIN};
    return poll(&p, 1, ms) > 0 && (p.revents & (POLLIN | POLLHUP));
}

static int start(struct run *r, const char *name, const char *mode) {
    memset(r, 0, sizeof *r);
    r->name = name;
    struct winsize size = {.ws_row = 33, .ws_col = 101};
    if (openpty(&r->master, &r->slave, NULL, NULL, &size) != 0) return -1;
    if (pipe(r->ready) || pipe(r->report) || pipe(r->release)) return -1;
    const char *self = self_path();
    for (int k = 0; k < 2; k++) {
        fcntl(r->ready[k], F_SETFD, FD_CLOEXEC);
        fcntl(r->report[k], F_SETFD, FD_CLOEXEC);
        fcntl(r->release[k], F_SETFD, FD_CLOEXEC);
    }
    fcntl(r->master, F_SETFD, FD_CLOEXEC);
    fcntl(r->slave, F_SETFD, FD_CLOEXEC);
    char *none[] = {NULL};
    char *const arguments[] = {(char *)self, "child", "supervise", (char *)mode, NULL};
    r->leader = fork();
    if (r->leader == 0) {
        // own group: the leader ends when its parent lets it go or ends, which closes the release pipe it reads
        setsid();
        ioctl(r->slave, TIOCSCTTY, 0);
        dup2(r->slave, 0);
        dup2(r->ready[1], 4);
        dup2(r->report[1], 5);
        dup2(r->release[0], 6);
        execve(self, arguments, none);
        _exit(127);
    }
    close(r->ready[1]);
    close(r->report[1]);
    close(r->release[0]);
    long message[2];
    if (!readable(r->report[0], WAIT_MS) || read(r->report[0], message, sizeof message) != (ssize_t)sizeof message) return -1;
    r->child = (pid_t)message[1];
    return 0;
}

/* Waits for the child's byte `want`. */
static void wait_byte(struct run *r, char want) {
    char c;
    if (r->failed) return;
    if (!readable(r->ready[0], WAIT_MS) || read(r->ready[0], &c, 1) != 1) { fail(r, "no byte from the child", want, 0); return; }
    if (c != want) fail(r, "another byte from the child", want, c);
}

/* Whether the child says nothing within a short while. */
static void expect_quiet(struct run *r) {
    char c;
    if (r->failed) return;
    if (readable(r->ready[0], QUIET_MS) && read(r->ready[0], &c, 1) == 1) fail(r, "the child spoke", c, 0);
}

static void send_signal(struct run *r, int number) {
    if (!r->failed) probe_signal_child(r->child, number);
}

static void key(struct run *r, char byte) {
    if (!r->failed && write(r->master, &byte, 1) != 1) fail(r, "no key written", byte, 0);
}

/* The terminal is as `mode` says, read from here. */
static void expect_terminal(struct run *r, int mode) {
    if (!r->failed && !terminal_is(r->slave, mode)) fail(r, "the terminal is not as expected", mode, 0);
}

/* Nothing was echoed to the terminal's master within a short while. */
static void expect_no_echo(struct run *r) {
    if (!r->failed && readable(r->master, QUIET_MS)) fail(r, "a key was echoed", 0, 0);
}

/* The leader's report: the child ended or stopped as `want` says. */
static void expect_end(struct run *r, long want) {
    long message[2];
    if (r->failed) return;
    if (!readable(r->report[0], WAIT_MS) || read(r->report[0], message, sizeof message) != (ssize_t)sizeof message) {
        fail(r, "the child neither ended nor stopped", want, 0);
        return;
    }
    long got = message[0] == 2 ? STOPPED_BY(message[1]) : message[1];
    if (got != want) fail(r, "the child ended otherwise", want, got);
    r->ended = got;
}

/* Ends everything the scenario started; returns whether every step held. */
static long finish(struct run *r) {
    /* A child the leader has reaped is no longer ours to signal; a stopped one is. */
    if (r->child > 0 && (r->ended == 0 || r->ended >= 1000)) probe_signal_child(r->child, SIGKILL);
    write(r->release[1], "x", 1);
    /* The leader's last close of the terminal waits for the terminal's output to be read, so it is
     * read from here until the leader is gone. */
    for (;;) {
        char drain[256];
        if (readable(r->master, 20)) (void)!read(r->master, drain, sizeof drain);
        if (waitpid(r->leader, NULL, WNOHANG) != 0) break;
    }
    close(r->master);
    close(r->slave);
    close(r->ready[0]);
    close(r->report[0]);
    close(r->release[1]);
    return !r->failed;
}

/* Runs the scenario `name`; 1 when each step held. The host's signal numbers come in as arguments. */
long probe_scenario(const char *name, long term, long hup, long intr, long tstp, long kil, long abrt) {
    struct run r;
#define BEGIN(mode) if (start(&r, name, mode) != 0) return 0
    if (!strcmp(name, "return")) {
        BEGIN("return");
        wait_byte(&r, 'r'); expect_end(&r, 0); expect_terminal(&r, 0);
    } else if (!strcmp(name, "exit")) {
        BEGIN("exit");
        wait_byte(&r, 'r'); expect_end(&r, 3); expect_terminal(&r, 0);
    } else if (!strcmp(name, "panic")) {
        BEGIN("panic");
        wait_byte(&r, 'r'); expect_end(&r, ENDED_BY(abrt)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "error out of main")) {
        BEGIN("error");
        wait_byte(&r, 'r'); expect_end(&r, 1); expect_terminal(&r, 0);
    } else if (!strcmp(name, "term")) {
        BEGIN("wait");
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        send_signal(&r, (int)term);
        expect_end(&r, ENDED_BY(term)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "hup")) {
        BEGIN("wait");
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        send_signal(&r, (int)hup);
        expect_end(&r, ENDED_BY(hup)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "kill")) {
        BEGIN("wait");
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        send_signal(&r, (int)kil);
        expect_end(&r, ENDED_BY(kil)); expect_terminal(&r, 1);
    } else if (!strcmp(name, "drop in the middle")) {
        BEGIN("drop");
        wait_byte(&r, 'r'); wait_byte(&r, 'c'); expect_terminal(&r, 0);
        send_signal(&r, (int)term);
        expect_end(&r, ENDED_BY(term)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "restore twice")) {
        BEGIN("restore_twice");
        wait_byte(&r, 'r'); wait_byte(&r, 'c'); wait_byte(&r, 'c'); expect_terminal(&r, 0);
        send_signal(&r, (int)term);
        expect_end(&r, ENDED_BY(term)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "dropped value does not undo a later raw")) {
        BEGIN("stale_drop");
        wait_byte(&r, 'c'); wait_byte(&r, 'r'); expect_terminal(&r, 1);
        send_signal(&r, (int)term);
        expect_end(&r, ENDED_BY(term)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "a second raw")) {
        BEGIN("second");
        wait_byte(&r, 'e'); wait_byte(&r, 'r'); expect_terminal(&r, 1);
        send_signal(&r, (int)term);
        expect_end(&r, ENDED_BY(term)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "watched signal")) {
        BEGIN("watched");
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        send_signal(&r, (int)term);
        wait_byte(&r, 'g'); expect_terminal(&r, 1);
        send_signal(&r, (int)hup);
        expect_end(&r, ENDED_BY(hup)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "interrupt key without signals")) {
        BEGIN("interrupt_byte");
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        key(&r, 0x03);
        expect_end(&r, 0); expect_terminal(&r, 0);
    } else if (!strcmp(name, "interrupt key with signals")) {
        BEGIN("signals_wait");
        wait_byte(&r, 'r'); expect_terminal(&r, 2);
        key(&r, 0x03);
        expect_end(&r, ENDED_BY(intr)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "stop key with signals")) {
        BEGIN("signals_wait");
        wait_byte(&r, 'r'); expect_terminal(&r, 2);
        key(&r, 0x1A);
        expect_end(&r, STOPPED_BY(tstp)); expect_terminal(&r, 2);
    } else if (!strcmp(name, "keys without signals")) {
        BEGIN("keys");
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        /* The bytes as they are: a letter, Return, Ctrl-Z, Ctrl-C and Ctrl-backslash. */
        const unsigned char sent[] = {'a', 13, 0x1A, 0x03, 0x1C};
        for (unsigned k = 0; k < sizeof sent; k++) { key(&r, (char)sent[k]); wait_byte(&r, (char)sent[k]); }
        expect_no_echo(&r);
        expect_end(&r, 0); expect_terminal(&r, 0);
    } else if (!strcmp(name, "a task ends the raw mode under a reader")) {
        BEGIN("tasks");
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        key(&r, 'a'); wait_byte(&r, 'a');
        key(&r, 'q'); wait_byte(&r, 'q'); wait_byte(&r, 'c'); expect_terminal(&r, 0);
        /* Cooked again: a line is delivered at its end, and not before. */
        key(&r, 'z'); expect_quiet(&r);
        key(&r, '\n'); wait_byte(&r, 'z');
        expect_end(&r, 0); expect_terminal(&r, 0);
    } else {
        return 0;
    }
    return finish(&r);
}

/* The session's leader, which this program runs as when started again as "supervise": it makes the
 * child a foreground group of its own, as a shell's job is (a group the leader shares is orphaned,
 * and the system does not stop an orphaned group), tells its parent the child's pid and how it
 * ended or stopped, and stays until its parent lets it go, since a session's leader that ends hangs
 * its terminal up. Descriptors: 0 the terminal, 4 the child's bytes, 5 the reports, 6 the release. */
void probe_supervise(const char *mode) {
    const char *self = self_path();
    char *none[] = {NULL};
    char *const arguments[] = {(char *)self, "child", (char *)mode, NULL};
    fcntl(5, F_SETFD, FD_CLOEXEC);
    fcntl(6, F_SETFD, FD_CLOEXEC);
    int keys[] = {SIGINT, SIGQUIT, SIGTSTP, SIGHUP, SIGTERM, SIGTTIN, SIGTTOU};
    for (unsigned k = 0; k < sizeof keys / sizeof *keys; k++) signal(keys[k], nothing);
    posix_spawn_file_actions_t actions;
    posix_spawnattr_t attributes;
    posix_spawn_file_actions_init(&actions);
    posix_spawnattr_init(&attributes);
    // own group: the scenario ends the child, the terminal's hangup does when this probe goes, and its wait is bounded
    posix_spawnattr_setflags(&attributes, POSIX_SPAWN_SETPGROUP);
    // own group: the same child
    posix_spawnattr_setpgroup(&attributes, 0);
    pid_t child;
    if (posix_spawn(&child, self, &actions, &attributes, arguments, none) != 0) _exit(127);
    sigset_t one;
    sigemptyset(&one);
    sigaddset(&one, SIGTTOU);
    pthread_sigmask(SIG_BLOCK, &one, NULL);
    // own group: it makes none, and hands the terminal to the child's group, which ends as above
    tcsetpgrp(0, child);
    long message[2] = {0, child};
    write(5, message, sizeof message);
    for (;;) {
        int status;
        if (waitpid(child, &status, WUNTRACED) < 0) { if (errno == EINTR) continue; break; }
        if (WIFSTOPPED(status)) {
            long stopped[2] = {2, WSTOPSIG(status)};
            write(5, stopped, sizeof stopped);
            continue;
        }
        long ended[2] = {1, WIFEXITED(status) ? WEXITSTATUS(status) : ENDED_BY(WTERMSIG(status))};
        write(5, ended, sizeof ended);
        break;
    }
    char c;
    while (read(6, &c, 1) < 0 && errno == EINTR) {}
}

/* The child says `byte` to its parent. */
void probe_note(long byte) {
    char c = (char)byte;
    if (write(4, &c, 1) != 1) _exit(99);
}

/* Waits for the signal that ends this process, two minutes at most, so that no child outlives a probe
 * that was stopped. */
void probe_wait_forever(void) {
    for (time_t end = time(NULL) + 120; time(NULL) < end;) sleep(1);
    _exit(98);
}

/* Waits until this process's group is the terminal's foreground group: the supervisor makes it so
 * after the spawn, and a read of the terminal before that stops the process. */
void probe_wait_foreground(void) {
    struct timespec tick = {0, 1000000};
    for (int k = 0; k < 5000 && tcgetpgrp(0) != getpgrp(); k++) nanosleep(&tick, NULL);
}

void probe_abort(void) { abort(); }

/* The signals' host numbers. */
long probe_host_signal(long which) {
    switch (which) {
    case 0: return SIGTERM;
    case 1: return SIGHUP;
    case 2: return SIGINT;
    case 3: return SIGTSTP;
    case 4: return SIGKILL;
    default: return SIGABRT;
    }
}
