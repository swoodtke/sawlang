/* The C half of runtime_seams_signals.saw: the host's own signal numbers, and
 * a process with no descriptor left. */
#include <errno.h>
#include <signal.h>
#include <sys/resource.h>
#include <unistd.h>

/* The number this host gives the portable tag, as the header names it. */
long probe_signal(long tag) {
    switch (tag) {
    case 1: return SIGTERM;
    case 2: return SIGINT;
    case 3: return SIGHUP;
    case 4: return SIGQUIT;
    case 5: return SIGUSR1;
    case 6: return SIGUSR2;
    case 7: return SIGWINCH;
    case 8: return SIGKILL;
    case 9: return SIGBUS;
    case 10: return SIGABRT;
    case 11: return SIGALRM;
    case 12: return SIGCHLD;
    case 13: return SIGCONT;
    case 14: return SIGFPE;
    case 15: return SIGILL;
    case 16: return SIGPIPE;
#ifdef SIGPOLL
    case 17: return SIGPOLL;
#endif
    case 18: return SIGPROF;
    case 19: return SIGSEGV;
    case 20: return SIGSTOP;
    case 21: return SIGSYS;
    case 22: return SIGTRAP;
    case 23: return SIGTSTP;
    case 24: return SIGTTIN;
    case 25: return SIGTTOU;
    case 26: return SIGURG;
    case 27: return SIGVTALRM;
    case 28: return SIGXCPU;
    case 29: return SIGXFSZ;
    default: return -1;
    }
}

#define HELD_MAX 256
static int held[HELD_MAX];
static int held_count = 0;

/* Opens descriptors until the process has none left. */
long probe_exhaust(void) {
    struct rlimit limit;
    getrlimit(RLIMIT_NOFILE, &limit);
    limit.rlim_cur = 64;
    setrlimit(RLIMIT_NOFILE, &limit);
    for (;;) {
        int fd = dup(0);
        if (fd < 0) return errno == EMFILE;
        if (held_count == HELD_MAX) return 0;
        held[held_count++] = fd;
    }
}

void probe_release(void) {
    while (held_count > 0) close(held[--held_count]);
}
