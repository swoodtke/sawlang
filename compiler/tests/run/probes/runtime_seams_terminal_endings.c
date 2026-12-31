/* The C half of runtime_seams_terminal_endings.saw. For each scenario it makes a pseudo-terminal of
 * its own (it never opens a terminal that is not its own), runs this program again as a child on it,
 * does what the scenario says (a signal to the child, a key on the terminal) and reads the
 * terminal from outside, with the descriptor it holds, when the child has ended.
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

/* Whether the terminal behind `fd` is raw as mode `mode` says, or cooked when `mode` is 0. */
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

static int start(struct run *r, const char *name, const char *mode, char *extra) {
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
    char *const arguments[] = {(char *)self, "child", "supervise", (char *)mode, extra, NULL};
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

/* The leader's report: the child ended or stopped as `want` (or as `or_want`) says. */
static void expect_end(struct run *r, long want, long or_want) {
    long message[2];
    if (r->failed) return;
    if (!readable(r->report[0], WAIT_MS) || read(r->report[0], message, sizeof message) != (ssize_t)sizeof message) {
        fail(r, "the child neither ended nor stopped", want, 0);
        return;
    }
    long got = message[0] == 2 ? STOPPED_BY(message[1]) : message[1];
    if (got != want && got != or_want) fail(r, "the child ended otherwise", want, got);
    r->ended = got;
}

/* Ends everything the scenario started; returns whether every step held. */
static long finish(struct run *r) {
    /* A child the leader has reaped is no longer ours to signal; a stopped one is. */
    if (r->child > 0 && (r->ended == 0 || r->ended >= 1000)) probe_signal_child(r->child, SIGKILL);
    write(r->release[1], "x", 1);
    waitpid(r->leader, NULL, 0);
    close(r->master);
    close(r->slave);
    close(r->ready[0]);
    close(r->report[0]);
    close(r->release[1]);
    return !r->failed;
}

static void pause_us(long us) {
    struct timespec t = {us / 1000000, (us % 1000000) * 1000};
    nanosleep(&t, NULL);
}

/* Runs the scenario `name`; 1 when each step held. `delay` is the race's own number. */
long probe_scenario(const char *name, long delay, long term, long hup, long intr, long tstp, long kil, long segv, long bus, long abrt) {
    struct run r;
    char extra[16];
    snprintf(extra, sizeof extra, "%ld", delay);
#define BEGIN(mode, argument) if (start(&r, name, mode, argument) != 0) return 0
    if (!strcmp(name, "return")) {
        BEGIN("raw_then_return", extra);
        wait_byte(&r, 'r'); expect_end(&r, 0, 0); expect_terminal(&r, 0);
    } else if (!strcmp(name, "exit")) {
        BEGIN("raw_then_exit", extra);
        wait_byte(&r, 'r'); expect_end(&r, 3, 3); expect_terminal(&r, 0);
    } else if (!strcmp(name, "panic")) {
        BEGIN("raw_then_panic", extra);
        wait_byte(&r, 'r'); expect_end(&r, ENDED_BY(abrt), ENDED_BY(abrt)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "abort")) {
        BEGIN("raw_then_abort", extra);
        wait_byte(&r, 'r'); expect_end(&r, ENDED_BY(abrt), ENDED_BY(abrt)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "segv")) {
        BEGIN("raw_then_fault", extra);
        wait_byte(&r, 'r'); expect_end(&r, ENDED_BY(segv), ENDED_BY(bus)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "overflow")) {
        BEGIN("raw_then_overflow", extra);
        wait_byte(&r, 'r'); expect_end(&r, ENDED_BY(segv), ENDED_BY(bus)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "term") || !strcmp(name, "hup")) {
        BEGIN("raw1_then_wait", extra);
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        long signal_number = name[0] == 't' ? term : hup;
        send_signal(&r, (int)signal_number);
        expect_end(&r, ENDED_BY(signal_number), ENDED_BY(signal_number)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "interrupt key")) {
        BEGIN("raw2_then_wait", extra);
        wait_byte(&r, 'r'); expect_terminal(&r, 2);
        key(&r, 0x03);
        expect_end(&r, ENDED_BY(intr), ENDED_BY(intr)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "interrupt key as a byte")) {
        BEGIN("raw1_then_key", extra);
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        key(&r, 0x03);
        expect_end(&r, 0, 0); expect_terminal(&r, 0);
    } else if (!strcmp(name, "kill")) {
        BEGIN("raw1_then_wait", extra);
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        send_signal(&r, (int)kil);
        expect_end(&r, ENDED_BY(kil), ENDED_BY(kil)); expect_terminal(&r, 1);
    } else if (!strcmp(name, "stop key")) {
        BEGIN("raw2_then_wait", extra);
        wait_byte(&r, 'r'); expect_terminal(&r, 2);
        key(&r, 0x1A);
        expect_end(&r, STOPPED_BY(tstp), STOPPED_BY(tstp)); expect_terminal(&r, 2);
    } else if (!strcmp(name, "watch before")) {
        BEGIN("watch_then_raw", extra);
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        send_signal(&r, (int)term);
        wait_byte(&r, 'g'); expect_terminal(&r, 1);
        send_signal(&r, (int)hup);
        expect_end(&r, ENDED_BY(hup), ENDED_BY(hup)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "watch after")) {
        BEGIN("raw_then_watch", extra);
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        send_signal(&r, (int)term);
        wait_byte(&r, 'g'); expect_terminal(&r, 1);
        wait_byte(&r, 'u');
        send_signal(&r, (int)term);
        expect_end(&r, ENDED_BY(term), ENDED_BY(term)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "watch outlives raw")) {
        BEGIN("watch_raw_then_back", extra);
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        send_signal(&r, (int)term);
        wait_byte(&r, 'g');
        wait_byte(&r, 'c'); expect_terminal(&r, 0);
        send_signal(&r, (int)term);
        wait_byte(&r, 'g');
        wait_byte(&r, 'u');
        send_signal(&r, (int)term);
        expect_end(&r, ENDED_BY(term), ENDED_BY(term)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "watch ends while raw")) {
        BEGIN("watch_raw_then_unwatch", extra);
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        send_signal(&r, (int)term);
        wait_byte(&r, 'g'); wait_byte(&r, 'u'); expect_terminal(&r, 1);
        send_signal(&r, (int)term);
        expect_end(&r, ENDED_BY(term), ENDED_BY(term)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "panic with abort watched")) {
        BEGIN("watch_abort_then_panic", extra);
        wait_byte(&r, 'r'); expect_end(&r, ENDED_BY(abrt), ENDED_BY(abrt)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "watch ends and the signal comes at once")) {
        BEGIN("watch_raw_unwatch_signal", extra);
        wait_byte(&r, 'r'); expect_end(&r, ENDED_BY(term), ENDED_BY(term)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "exit beside a raw request that loses its core")) {
        BEGIN("race_paused", extra);
        wait_byte(&r, 'r'); expect_end(&r, 0, 0); expect_terminal(&r, 0);
    } else if (!strcmp(name, "a signal between a restore and another thread's raw request")) {
        BEGIN("restore_then_request", extra);
        wait_byte(&r, 'r'); send_signal(&r, (int)term);
        expect_end(&r, ENDED_BY(term), ENDED_BY(term)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "a raw request on another thread while the process exits")) {
        BEGIN("request_while_exit", extra);
        wait_byte(&r, 'r'); expect_end(&r, 0, 0); expect_terminal(&r, 0);
    } else if (!strcmp(name, "a raw request on another thread while a signal ends the process")) {
        BEGIN("request_while_signal", extra);
        wait_byte(&r, 'r'); send_signal(&r, (int)term);
        expect_end(&r, ENDED_BY(term), ENDED_BY(term)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "a signal while two threads turn raw mode on and off")) {
        BEGIN("toggle_ends", extra);
        wait_byte(&r, 'r');
        /* The signal comes within the first three milliseconds, at a different moment each time. */
        pause_us((delay * 37) % 3000);
        send_signal(&r, (int)term);
        expect_end(&r, ENDED_BY(term), ENDED_BY(term)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "own handler")) {
        BEGIN("handler_then_raw", extra);
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        send_signal(&r, (int)term);
        wait_byte(&r, 'g'); expect_terminal(&r, 1);
        send_signal(&r, (int)hup);
        expect_end(&r, ENDED_BY(hup), ENDED_BY(hup)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "ignored signal")) {
        BEGIN("ignore_then_raw", extra);
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        send_signal(&r, (int)term);
        send_signal(&r, (int)hup);
        expect_end(&r, ENDED_BY(hup), ENDED_BY(hup)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "an ignore that is undone after the raw mode began") ||
               !strcmp(name, "an ignore that began over the raw terminal's handler and is undone")) {
        BEGIN(strstr(name, "began over") ? "raw_ignore_then_undo" : "ignore_raw_then_undo", extra);
        wait_byte(&r, 'r'); expect_terminal(&r, 1);
        /* The ignored signal does nothing; the one that follows, which is caught, shows the child there. */
        send_signal(&r, (int)term);
        send_signal(&r, SIGUSR1);
        wait_byte(&r, 'g'); expect_terminal(&r, 1);
        wait_byte(&r, 'u'); expect_terminal(&r, 1);
        send_signal(&r, (int)term);
        expect_end(&r, ENDED_BY(term), ENDED_BY(term)); expect_terminal(&r, 0);
    } else if (!strcmp(name, "exit while another thread turns raw mode on and off")) {
        BEGIN("race", extra);
        wait_byte(&r, 'r'); expect_end(&r, 0, 0); expect_terminal(&r, 0);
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
void probe_supervise(const char *mode, const char *extra) {
    const char *self = self_path();
    char *none[] = {NULL};
    char *const arguments[] = {(char *)self, "child", (char *)mode, (char *)extra, NULL};
    fcntl(5, F_SETFD, FD_CLOEXEC);
    fcntl(6, F_SETFD, FD_CLOEXEC);
    int keys[] = {SIGINT, SIGQUIT, SIGTSTP, SIGHUP, SIGTERM, SIGTTIN, SIGTTOU};
    for (unsigned k = 0; k < sizeof keys / sizeof *keys; k++) signal(keys[k], nothing);
    posix_spawn_file_actions_t actions;
    posix_spawnattr_t attributes;
    posix_spawn_file_actions_init(&actions);
    posix_spawnattr_init(&attributes);
    // own group: the child's wait is bounded by probe_wait_forever, and the scenario ends it besides
    posix_spawnattr_setflags(&attributes, POSIX_SPAWN_SETPGROUP);
    // own group: the same child, whose group is its own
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


/* ---- Stand-ins that stop a thread where it can lose its core --------------------------------
 * This program defines `sigaction`, `tcsetattr` and `getpid`, which the runtime in the same link
 * calls in place of the system's. They run the system's and, when armed, stop or signal at the
 * one place a test needs. */
#include <dlfcn.h>
#include <pthread.h>
#include <stdatomic.h>

long __saw_rt_terminal_set_raw(long fd, long mode);

static void pause_ms(long ms) {
    struct timespec t = {ms / 1000, (ms % 1000) * 1000000};
    nanosleep(&t, NULL);
}

/* The signal that arrives at once when the default is put in place of a watch. */
static atomic_long between_signal;

void probe_arm_between(long number) { atomic_store(&between_signal, number); }

int sigaction(int number, const struct sigaction *act, struct sigaction *old) {
    static int (*real)(int, const struct sigaction *, struct sigaction *);
    if (!real) real = (int (*)(int, const struct sigaction *, struct sigaction *))dlsym(RTLD_NEXT, "sigaction");
    int answer = real(number, act, old);
    if (answer == 0 && act && number == atomic_load(&between_signal) && act->sa_handler == SIG_DFL &&
        !(act->sa_flags & SA_SIGINFO)) {
        atomic_store(&between_signal, 0);
        raise(number);
    }
    return answer;
}

/* The race of an exit and a raw request. The requester stops before its change to raw and, once it
 * has made it, before its first look at the process; the exiting thread stops after its put-back. */
static atomic_int race_armed, requester_changed, requester_looked, exiter_put_back;
static pthread_t requester;

/* A raw request on a thread of its own that the end of the process finds half done. `hold` 1 stops
 * the requester before its change to raw until the ending thread has put the terminal back, and
 * makes that thread wait a second after its second put-back, so that the requester is done with its
 * answer long before the process is gone. `hold` 2 stops the requester before it has read the
 * terminal's attributes, so before it has done anything of the request. */
static atomic_int hold, requester_marked, requester_held, ender_began, ender_second;

void probe_hold(long which) { atomic_store(&hold, (int)which); }

void probe_mark_requester(void) {
    requester = pthread_self();
    atomic_store(&requester_marked, 1);
}

static int is_requester(void) {
    return atomic_load(&requester_marked) && pthread_equal(pthread_self(), requester);
}

/* Waits until the requester is held. */
void probe_wait_held(void) {
    for (int k = 0; k < 5000 && !atomic_load(&requester_held); k++) pause_ms(1);
}

/* Blocks every signal in the calling thread, so that the ending signal reaches another one. */
void probe_block_signals_here(void) {
    sigset_t all;
    sigfillset(&all);
    pthread_sigmask(SIG_BLOCK, &all, NULL);
}

/* Whether the signal's disposition is a handler, as the runtime's stands after a restore. */
long probe_handler_stands(long signal_number) {
    struct sigaction now;
    return sigaction((int)signal_number, NULL, &now) == 0 && (now.sa_handler != SIG_DFL || (now.sa_flags & SA_SIGINFO));
}

int tcgetattr(int fd, struct termios *attributes) {
    static int (*real)(int, struct termios *);
    if (!real) real = (int (*)(int, struct termios *))dlsym(RTLD_NEXT, "tcgetattr");
    if (atomic_load(&hold) == 2 && is_requester()) {
        atomic_store(&requester_held, 1);
        for (int k = 0; k < 5000; k++) pause_ms(1);
    }
    return real(fd, attributes);
}

int tcsetattr(int fd, int actions, const struct termios *attributes) {
    static int (*real)(int, int, const struct termios *);
    if (!real) real = (int (*)(int, int, const struct termios *))dlsym(RTLD_NEXT, "tcsetattr");
    if (atomic_load(&hold) == 1) {
        if (is_requester()) {
            if (!atomic_exchange(&requester_held, 1))
                for (int k = 0; k < 5000 && !atomic_load(&ender_began); k++) pause_ms(1);
            return real(fd, actions, attributes);
        }
        int answer = real(fd, actions, attributes);
        if (atomic_exchange(&ender_began, 1) && !atomic_exchange(&ender_second, 1)) pause_ms(1000);
        return answer;
    }
    if (!atomic_load(&race_armed)) return real(fd, actions, attributes);
    if (pthread_equal(pthread_self(), requester)) {
        if (atomic_load(&requester_changed)) return real(fd, actions, attributes);
        pause_ms(100);
        int answer = real(fd, actions, attributes);
        atomic_store(&requester_changed, 1);
        return answer;
    }
    int answer = real(fd, actions, attributes);
    if (!atomic_exchange(&exiter_put_back, 1)) pause_ms(300);
    return answer;
}

pid_t getpid(void) {
    static pid_t (*real)(void);
    if (!real) real = (pid_t (*)(void))dlsym(RTLD_NEXT, "getpid");
    if (atomic_load(&race_armed) && atomic_load(&requester_changed) && pthread_equal(pthread_self(), requester) &&
        !atomic_exchange(&requester_looked, 1))
        pause_ms(500);
    return real();
}

static void *request_raw(void *unused) {
    (void)unused;
    __saw_rt_terminal_set_raw(0, 1);
    return NULL;
}

/* Starts the requester, and returns once the exit can begin while it is stopped before its change. */
void probe_start_paused_race(void) {
    atomic_store(&race_armed, 1);
    pthread_create(&requester, NULL, request_raw, NULL);
    pause_ms(20);
}

/* What the child does with the terminal's own neighbourhood. */
static volatile sig_atomic_t handler_ran;
static void note_handler(int signal_number) { (void)signal_number; handler_ran = 1; }
void probe_install_handler(long signal_number) { signal((int)signal_number, note_handler); }
long probe_handler_ran(void) { return handler_ran; }
void probe_ignore(long signal_number) { signal((int)signal_number, SIG_IGN); }

/* The child says `byte` to its parent. */
void probe_note(long byte) {
    char c = (char)byte;
    if (write(4, &c, 1) != 1) _exit(99);
}

void probe_nap(long ms) {
    struct timespec nap = {ms / 1000, (ms % 1000) * 1000000};
    nanosleep(&nap, NULL);
}

/* Waits until this process's group is the terminal's foreground group: the supervisor makes it so
 * after the spawn, and a read of the terminal before that stops the process. */
void probe_wait_foreground(void) {
    struct timespec tick = {0, 1000000};
    for (int k = 0; k < 5000 && tcgetpgrp(0) != getpgrp(); k++) nanosleep(&tick, NULL);
}

/* Waits to be signalled, and ends by itself after two minutes, so that a scenario that stops
 * early, or whose runner is stopped, leaves no child in its group of its own. */
void probe_wait_forever(void) {
    for (time_t end = time(NULL) + 120; time(NULL) < end;) sleep(1);
    _exit(0);
}

/* Reads one key from standard input; its value. */
long probe_read_key(void) {
    unsigned char c = 0;
    return read(0, &c, 1) == 1 ? c : -1;
}

void probe_abort(void) { abort(); }

/* The signals' host numbers, for the table above. */
long probe_host_signal(long tag) {
    switch (tag) {
    case 0: return SIGTERM;
    case 1: return SIGHUP;
    case 2: return SIGINT;
    case 3: return SIGTSTP;
    case 4: return SIGKILL;
    case 5: return SIGSEGV;
    case 6: return SIGBUS;
    default: return SIGABRT;
    }
}
