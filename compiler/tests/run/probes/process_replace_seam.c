/* The C half of process_replace_seam.saw: what the process looks like to itself, the threads that
 * look while a launch in place fails, the signals that are sent meanwhile, and a terminal. A
 * program it becomes (`tell`) says what it was started with in one line. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <spawn.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

#ifndef NSIG
#define NSIG 65
#endif

extern long __saw_rt_proc_replace(long *request);
extern long __saw_rt_fs_creation_mask(long mask);

extern char **environ;

/* The names of the signals a launch may leave ignored, which are the ones a line can show alike on
 * both hosts. */
static const char *name_of(int s) {
    switch (s) {
    case SIGHUP: return "HUP";
    case SIGINT: return "INT";
    case SIGQUIT: return "QUIT";
    case SIGPIPE: return "PIPE";
    case SIGALRM: return "ALRM";
    case SIGTERM: return "TERM";
    case SIGUSR1: return "USR1";
    case SIGUSR2: return "USR2";
    default: return NULL;
    }
}

/* The numbers of the signals this process has ignored or blocked, and its descriptors, as `tell`
 * prints them. Rosetta's own descriptors are among them, which is why a test compares a program
 * with a child and never with a fixed list. */
void probe_tell(void) {
    char line[4096];
    size_t at = 0;
    char cwd[1024];
    at += (size_t)snprintf(line + at, sizeof line - at, "tell cwd=%s", getcwd(cwd, sizeof cwd) ? cwd : strerror(errno));
    mode_t mask = umask(0);
    umask(mask);
    at += (size_t)snprintf(line + at, sizeof line - at, " umask=%03o ignored=", (unsigned)mask);
    for (int s = 1; s < NSIG; s++) {
        struct sigaction now;
        if (sigaction(s, NULL, &now) != 0 || now.sa_handler != SIG_IGN) continue;
        const char *name = name_of(s);
        if (name) at += (size_t)snprintf(line + at, sizeof line - at, "%s,", name);
        else at += (size_t)snprintf(line + at, sizeof line - at, "%d,", s);
    }
    sigset_t blocked;
    sigprocmask(SIG_SETMASK, NULL, &blocked);
    at += (size_t)snprintf(line + at, sizeof line - at, " blocked=");
    for (int s = 1; s < NSIG; s++) {
        if (sigismember(&blocked, s) != 1) continue;
        at += (size_t)snprintf(line + at, sizeof line - at, "%d,", s);
    }
    at += (size_t)snprintf(line + at, sizeof line - at, " open=");
    for (int fd = 0; fd < 256; fd++) {
        if (fcntl(fd, F_GETFD) >= 0) at += (size_t)snprintf(line + at, sizeof line - at, "%d,", fd);
    }
    struct termios t;
    at += (size_t)snprintf(line + at, sizeof line - at, " tty=%s",
                           tcgetattr(0, &t) != 0 ? "none" : (t.c_lflag & ICANON) ? "cooked" : "raw");
    const char *added = getenv("SAW_PROBE_NEW"), *gone = getenv("SAW_PROBE_GONE"), *kept = getenv("SAW_PROBE_KEPT");
    at += (size_t)snprintf(line + at, sizeof line - at, " env=%s,%s,%s pid=%d\n", added ? added : "-", gone ? gone : "-",
                           kept ? kept : "-", (int)getpid());
    (void)!write(1, line, at);
}

/* ---- What the process holds, as one snapshot to compare with ------------------------------ */

static struct {
    struct stat fds[256];
    int flags[256];
    int open[256];
    struct sigaction actions[NSIG];
    int have_action[NSIG];
    sigset_t mask;
    char cwd[1024];
    mode_t umask_before;
} was;

void probe_snapshot(void) {
    for (int fd = 0; fd < 256; fd++) {
        was.flags[fd] = fcntl(fd, F_GETFD);
        was.open[fd] = was.flags[fd] >= 0 && fstat(fd, &was.fds[fd]) == 0;
    }
    for (int s = 1; s < NSIG; s++) was.have_action[s] = sigaction(s, NULL, &was.actions[s]) == 0;
    sigprocmask(SIG_SETMASK, NULL, &was.mask);
    (void)!getcwd(was.cwd, sizeof was.cwd);
    was.umask_before = umask(0);
    umask(was.umask_before);
}

/* x86_64 Linux's C library marks every disposition it installs with the flag of the return trampoline,
 * which a read then shows; it says nothing about what the signal does. */
#ifdef __linux__
#define NOT_A_DISPOSITION 0x04000000 /* SA_RESTORER, which the C library's header keeps to itself */
#else
#define NOT_A_DISPOSITION 0
#endif

/* How many things of the snapshot are different now, each said on standard error: descriptors (open, close-on-exec, which file),
 * dispositions, the mask of this thread, the directory and the creation mask. */
long probe_differences(void) {
    long different = 0;
    for (int fd = 0; fd < 256; fd++) {
        int flags = fcntl(fd, F_GETFD);
        int open = flags >= 0;
        struct stat now;
        if (open != was.open[fd] || (open && flags != was.flags[fd])) {
            fprintf(stderr, "descriptor %d: open %d -> %d, flags %d -> %d\n", fd, was.open[fd], open, was.flags[fd], flags);
            different++;
            continue;
        }
        if (open && (fstat(fd, &now) != 0 || now.st_ino != was.fds[fd].st_ino || now.st_dev != was.fds[fd].st_dev)) {
            fprintf(stderr, "descriptor %d is another file\n", fd);
            different++;
        }
    }
    for (int s = 1; s < NSIG; s++) {
        struct sigaction now;
        if (!was.have_action[s] || sigaction(s, NULL, &now) != 0) continue;
        if (now.sa_handler != was.actions[s].sa_handler || (now.sa_flags & ~NOT_A_DISPOSITION) != (was.actions[s].sa_flags & ~NOT_A_DISPOSITION)) {
            fprintf(stderr, "signal %d: handler %p -> %p, flags %x -> %x\n", s, (void *)was.actions[s].sa_handler,
                    (void *)now.sa_handler, (unsigned)was.actions[s].sa_flags, (unsigned)now.sa_flags);
            different++;
        }
    }
    sigset_t mask;
    sigprocmask(SIG_SETMASK, NULL, &mask);
    for (int s = 1; s < NSIG; s++) {
        if (sigismember(&mask, s) == sigismember(&was.mask, s)) continue;
        fprintf(stderr, "signal %d: blocked %d -> %d\n", s, sigismember(&was.mask, s), sigismember(&mask, s));
        different++;
    }
    char cwd[1024];
    if (!getcwd(cwd, sizeof cwd) || strcmp(cwd, was.cwd) != 0) {
        fprintf(stderr, "directory changed\n");
        different++;
    }
    mode_t now = umask(0);
    umask(now);
    if (now != was.umask_before) {
        fprintf(stderr, "creation mask %03o -> %03o\n", (unsigned)was.umask_before, (unsigned)now);
        different++;
    }
    return different;
}

/* The state a process that is to become a program starts from: a hang-up and a broken pipe it
 * ignores, a termination its thread blocks, and descriptor 40, which is not close-on-exec. */
void probe_arrange(void) {
    signal(SIGHUP, SIG_IGN);
    signal(SIGPIPE, SIG_IGN);
    sigset_t term;
    sigemptyset(&term);
    sigaddset(&term, SIGTERM);
    pthread_sigmask(SIG_BLOCK, &term, NULL);
    int null = open("/dev/null", O_RDONLY);
    if (null != 40) { dup2(null, 40); close(null); }
    umask(027);
}

/* Whether this process is as `probe_arrange` left it. */
long probe_arranged(void) {
    struct sigaction now;
    sigaction(SIGHUP, NULL, &now);
    int hup = now.sa_handler == SIG_IGN;
    sigaction(SIGUSR2, NULL, &now);
    int usr2 = now.sa_handler == SIG_DFL;
    sigset_t blocked;
    sigprocmask(SIG_SETMASK, NULL, &blocked);
    return hup && usr2 && sigismember(&blocked, SIGTERM) == 1 && sigismember(&blocked, SIGINT) == 0;
}

/* ---- Threads that look while a launch in place fails -------------------------------------- */

static struct stat standard[4];
static char home[1024];
static atomic_int stop, ready, wrong_fd, wrong_directory, wrong_hup, looks, epipes, other_errors, other_errno;
static pthread_t lookers[3], sender;
static int sending;

static void *looker(void *unused) {
    (void)unused;
    char cwd[1024];
    int dead[2] = {-1, -1};
    /* Under load the table of open files may be full: a thread with no pipe writes nothing. */
    if (pipe(dead) == 0) close(dead[0]);
    atomic_fetch_add(&ready, 1);
    while (!atomic_load(&stop)) {
        struct stat now;
        for (int fd = 1; fd <= 3; fd++) {
            if (fstat(fd, &now) != 0 || now.st_ino != standard[fd].st_ino || now.st_dev != standard[fd].st_dev) atomic_fetch_add(&wrong_fd, 1);
        }
        if (!getcwd(cwd, sizeof cwd) || strcmp(cwd, home) != 0) atomic_fetch_add(&wrong_directory, 1);
        struct sigaction hup;
        sigaction(SIGHUP, NULL, &hup);
        if (hup.sa_handler == SIG_DFL) atomic_fetch_add(&wrong_hup, 1);
        /* SIGPIPE is ignored, so a write to a pipe nobody reads is refused and never ends the process. */
        if (dead[1] >= 0) {
            if (write(dead[1], "x", 1) < 0 && errno == EPIPE) atomic_fetch_add(&epipes, 1);
            else {
                atomic_store(&other_errno, errno);
                atomic_fetch_add(&other_errors, 1);
            }
        }
        atomic_fetch_add(&looks, 1);
    }
    if (dead[1] >= 0) close(dead[1]);
    return NULL;
}

/* Sends the process a hang-up, over and over: a moment in which the disposition is the default ends
 * the process. */
static void *hanger(void *unused) {
    (void)unused;
    struct timespec tick = {0, 20000};
    while (!atomic_load(&stop)) {
        kill(getpid(), SIGHUP);
        nanosleep(&tick, NULL);
    }
    return NULL;
}

void probe_lookers_start(long hang_up) {
    (void)!getcwd(home, sizeof home);
    for (int fd = 1; fd <= 3; fd++) fstat(fd, &standard[fd]);
    atomic_store(&stop, 0);
    atomic_store(&ready, 0);
    for (int i = 0; i < 3; i++) pthread_create(&lookers[i], NULL, looker, NULL);
    /* A launch has a copy of the descriptors while it tries, so a read end closed meanwhile is
     * open until it has gone: each looker's is closed before the first launch. */
    while (atomic_load(&ready) < 3) sched_yield();
    sending = hang_up != 0;
    if (sending) pthread_create(&sender, NULL, hanger, NULL);
}

/* The looks made, those that saw another file, another directory and a hang-up at its default, then
 * the writes to the dead pipe: refused as they should be, and otherwise, with the last error of another kind. */
void probe_lookers_stop(long *out) {
    atomic_store(&stop, 1);
    for (int i = 0; i < 3; i++) pthread_join(lookers[i], NULL);
    if (sending) pthread_join(sender, NULL);
    out[0] = atomic_load(&looks);
    out[1] = atomic_load(&wrong_fd);
    out[2] = atomic_load(&wrong_directory);
    out[3] = atomic_load(&wrong_hup);
    out[4] = atomic_load(&epipes);
    out[5] = atomic_load(&other_errors);
    out[6] = atomic_load(&other_errno);
}

/* ---- A watched signal ----------------------------------------------------------------------- */

static atomic_long came;
static void counted(int s) { (void)s; atomic_fetch_add(&came, 1); }

void probe_watch_user1(void) { signal(SIGUSR1, counted); }
void probe_send_user1(void) { kill(getpid(), SIGUSR1); }
long probe_user1_came(void) { return atomic_load(&came); }
long probe_user2_number(void) { return SIGUSR2; }

/* ---- Programs that start at the same time ----------------------------------------------------- */

static atomic_int launching;
static pthread_t launchers[2];

static void *by_spawn(void *unused) {
    (void)unused;
    char *none[] = {"true", NULL};
    while (atomic_load(&launching)) {
        pid_t pid;
        if (posix_spawn(&pid, "/usr/bin/true", NULL, NULL, none, environ) == 0) waitpid(pid, NULL, 0);
    }
    return NULL;
}

#pragma clang diagnostic ignored "-Wdeprecated-declarations"
static void *by_vfork(void *unused) {
    (void)unused;
    while (atomic_load(&launching)) {
        pid_t pid = vfork();
        if (pid == 0) {
            execl("/usr/bin/true", "true", (char *)NULL);
            _exit(1);
        }
        if (pid > 0) waitpid(pid, NULL, 0);
    }
    return NULL;
}

/* Rosetta ends a busy process at any exec, whatever makes it, so no thread there starts a program. */
static int emulated(void) {
    return access("/proc/sys/fs/binfmt_misc/rosetta", F_OK) == 0 || access("/run/rosetta/rosetta", F_OK) == 0;
}

/* Two threads that start programs until the process is replaced: how many it has, 0 where the
 * system would end the process (Rosetta). */
long probe_launchers_start(void) {
#if defined(__linux__) && defined(__x86_64__)
    if (emulated()) return 0;
#endif
    atomic_store(&launching, 1);
    pthread_create(&launchers[0], NULL, by_spawn, NULL);
    pthread_create(&launchers[1], NULL, by_vfork, NULL);
    return 2;
}

/* ---- The replacement from another thread, and an asker of the creation mask -------------------- */

static long replaced_from_thread;

static void *replacer(void *request) {
    replaced_from_thread = __saw_rt_proc_replace((long *)request);
    return NULL;
}

long probe_replace_in_thread(long *request) {
    pthread_t t;
    pthread_create(&t, NULL, replacer, request);
    pthread_join(t, NULL);
    return replaced_from_thread;
}

static void *asker(void *unused) {
    (void)unused;
    for (;;) (void)__saw_rt_fs_creation_mask(-1);
    return NULL;
}

void probe_mask_asker_start(void) {
    pthread_t t;
    pthread_create(&t, NULL, asker, NULL);
}

/* ---- A terminal ------------------------------------------------------------------------------- */

/* A pseudo-terminal: the master and the slave in `out`, or -1 in both. */
void probe_pty_open(long *out) {
    out[0] = out[1] = -1;
    int master = posix_openpt(O_RDWR | O_NOCTTY);
    if (master < 0 || grantpt(master) != 0 || unlockpt(master) != 0) return;
    char *name = ptsname(master);
    if (!name) return;
    int slave = open(name, O_RDWR | O_NOCTTY);
    if (slave < 0) return;
    out[0] = master;
    out[1] = slave;
}

/* 1 raw (no line editing), 0 cooked, -1 no terminal. */
long probe_terminal_state(long fd) {
    struct termios t;
    if (tcgetattr((int)fd, &t) != 0) return -1;
    return (t.c_lflag & ICANON) ? 0 : 1;
}

/* A file at `path`, close-on-exec, for writing: its descriptor, or -1. */
long probe_open_for_writing(const char *path) {
    return open(path, O_CREAT | O_TRUNC | O_WRONLY | O_CLOEXEC, 0644);
}

long probe_open_for_reading(const char *path) {
    return open(path, O_RDONLY | O_CLOEXEC);
}
