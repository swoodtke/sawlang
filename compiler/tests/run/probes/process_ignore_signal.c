/* The C half of process_ignore_signal.saw. A constructor writes down which signals this
 * program was started ignoring or blocking, before any code of the runtime runs, so a child
 * that is this program again says what its launch left it. `kill` and `killpg` are
 * interposed to let a call through only to a process this program was told of. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <string.h>
#include <unistd.h>

#define LIMIT 65
static unsigned char started_ignored[LIMIT];
static unsigned char started_blocked[LIMIT];

__attribute__((constructor)) static void probe_snapshot(void) {
    sigset_t mask;
    sigprocmask(SIG_BLOCK, NULL, &mask);
    for (int number = 1; number < NSIG && number < LIMIT; number++) {
        struct sigaction action;
        if (sigaction(number, NULL, &action) == 0) {
            started_ignored[number] = (action.sa_flags & SA_SIGINFO) == 0 && action.sa_handler == SIG_IGN;
        }
        started_blocked[number] = sigismember(&mask, number) == 1;
    }
}

long probe_started_ignored(long number) { return number > 0 && number < LIMIT && started_ignored[number]; }
long probe_started_blocked(long number) { return number > 0 && number < LIMIT && started_blocked[number]; }

/* 0 the default, 1 ignored, 2 a handler, as it is now. */
long probe_disposition(long number) {
    struct sigaction action;
    if (sigaction((int)number, NULL, &action) != 0) return -1;
    if (action.sa_flags & SA_SIGINFO) return 2;
    return action.sa_handler == SIG_DFL ? 0 : action.sa_handler == SIG_IGN ? 1 : 2;
}

/* Blocks `number` in the calling thread. */
void probe_block(long number) {
    sigset_t one;
    sigemptyset(&one);
    sigaddset(&one, (int)number);
    pthread_sigmask(SIG_BLOCK, &one, NULL);
}

/* This program ignores `number` from here on, so that a child that keeps what it was started
 * with shows it. */
void probe_ignore_here(long number) { signal((int)number, SIG_IGN); }

/* The pieces of a raw start request: a shell that sends itself SIGHUP and then exits with 7,
 * which it does only when it was started ignoring it, and two names nothing has. */
static char *shell_arguments[] = {"sh", "-c", "kill -HUP $$; exit 7", NULL};
char *const *probe_shell_arguments(void) { return shell_arguments; }
const char *probe_shell(void) { return "/bin/sh"; }
const char *probe_missing_program(void) { return "/no/such/program"; }
const char *probe_missing_directory(void) { return "/no/such/directory/for/ignore/signal"; }

long probe_leads_group(void) { return getpgrp() == getpid(); } // own group: it only asks, and makes no group
long probe_group(void) { return getpgrp(); }

#define ALLOWED_MAX 32
static pid_t allowed[ALLOWED_MAX];
static int allowed_count;
static long strays;

void probe_allow(long pid) { if (allowed_count < ALLOWED_MAX) allowed[allowed_count++] = (pid_t)pid; }
long probe_strays(void) { return strays; }

static int is_allowed(pid_t pid) {
    for (int k = 0; k < allowed_count; k++) if (allowed[k] == pid) return 1;
    return 0;
}

static int (*real_kill)(pid_t, int);
static int (*real_killpg)(int, int);

int kill(pid_t pid, int number) {
    if (!real_kill) real_kill = dlsym(RTLD_NEXT, "kill");
    if (pid < 1 || !is_allowed(pid)) { strays++; errno = EPERM; return -1; }
    return real_kill(pid, number);
}

int killpg(int group, int number) {
    if (!real_killpg) real_killpg = dlsym(RTLD_NEXT, "killpg");
    if (group < 1 || !is_allowed((pid_t)group)) { strays++; errno = EPERM; return -1; }
    return real_killpg(group, number);
}

/* A thread that keeps writing one byte to each page of 64 MB it holds, as a program whose
 * threads work in a large heap does, and the number of minor page faults this process has had.
 * A launch that copies this process's pages (`fork`) makes every one of those writes fault
 * again, once for each page, for each launch. */
#include <pthread.h>
#include <stdatomic.h>
#include <sys/mman.h>
#include <sys/resource.h>

#define TOUCHED_BYTES (64L << 20)
#define PAGE 4096
static atomic_int toucher_passes;
static atomic_int toucher_stop;
static pthread_t toucher_thread;
static unsigned char *toucher_memory;

static void *toucher_body(void *unused) {
    (void)unused;
    while (!atomic_load(&toucher_stop)) {
        for (long at = 0; at < TOUCHED_BYTES; at += PAGE) toucher_memory[at]++;
        atomic_fetch_add(&toucher_passes, 1);
    }
    return NULL;
}

/* Starts the thread, and answers once it has been over every page twice. */
long probe_start_toucher(void) {
    toucher_memory = mmap(NULL, TOUCHED_BYTES, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (toucher_memory == MAP_FAILED) return -1;
    if (pthread_create(&toucher_thread, NULL, toucher_body, NULL) != 0) return -1;
    while (atomic_load(&toucher_passes) < 2) usleep(1000);
    return 0;
}

void probe_stop_toucher(void) {
    atomic_store(&toucher_stop, 1);
    pthread_join(toucher_thread, NULL);
    munmap(toucher_memory, TOUCHED_BYTES);
}

long probe_minor_faults(void) {
    struct rusage usage;
    getrusage(RUSAGE_SELF, &usage);
    return usage.ru_minflt;
}

/* Whether this host's `vfork` shares the parent's pages with the child: Linux does, and macOS
 * copies as `fork` does. */
long probe_vfork_shares_memory(void) {
#ifdef __linux__
    return 1;
#else
    return 0;
#endif
}
