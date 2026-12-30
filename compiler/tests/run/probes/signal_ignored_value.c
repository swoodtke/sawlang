/* The C half of signal_ignored_value.saw: the dispositions a program's own C code sets, and a
 * look at one without changing it. */
#include <signal.h>
#include <stddef.h>

static void theirs(int signo) { (void)signo; }

void probe_default(long number) { signal((int)number, SIG_DFL); }
void probe_ignore(long number) { signal((int)number, SIG_IGN); }
void probe_install_handler(long number) { signal((int)number, theirs); }

long probe_is_ignored(long number) {
    struct sigaction now;
    return sigaction((int)number, NULL, &now) == 0 && now.sa_handler == SIG_IGN && !(now.sa_flags & SA_SIGINFO);
}

long probe_is_default(long number) {
    struct sigaction now;
    return sigaction((int)number, NULL, &now) == 0 && now.sa_handler == SIG_DFL && !(now.sa_flags & SA_SIGINFO);
}

long probe_is_theirs(long number) {
    struct sigaction now;
    return sigaction((int)number, NULL, &now) == 0 && now.sa_handler == theirs && !(now.sa_flags & SA_SIGINFO);
}

/* How many signals have a disposition that is not the default. */
long probe_non_default(void) {
    long count = 0;
    for (int s = 1; s < NSIG; s++) {
        struct sigaction now;
        if (sigaction(s, NULL, &now) != 0) continue;
        if (now.sa_handler != SIG_DFL || (now.sa_flags & SA_SIGINFO)) count++;
    }
    return count;
}
