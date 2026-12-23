/* The signal half of process_child_starts_with_default_signals.saw: signal
 * numbers and `sigset_t` differ by host. */
#include <signal.h>
#include <stddef.h>

/* Ignores SIGHUP, SIGTERM and SIGPIPE, and blocks SIGUSR1 and SIGQUIT on the
 * calling thread. */
void probe_signals_disturb(void) {
    sigset_t blocked;
    signal(SIGHUP, SIG_IGN);
    signal(SIGTERM, SIG_IGN);
    signal(SIGPIPE, SIG_IGN);
    sigemptyset(&blocked);
    sigaddset(&blocked, SIGUSR1);
    sigaddset(&blocked, SIGQUIT);
    pthread_sigmask(SIG_BLOCK, &blocked, NULL);
}

void probe_child_signal_ignore(void) {
    signal(SIGCHLD, SIG_IGN);
}

/* How many signals this process ignores or blocks. */
long probe_signals_disturbed(void) {
    long count = 0;
    sigset_t blocked;
    pthread_sigmask(SIG_BLOCK, NULL, &blocked);
    for (int s = 1; s < 32; s++) {
        struct sigaction now;
        if (sigaction(s, NULL, &now) == 0 && now.sa_handler == SIG_IGN) count++;
        if (sigismember(&blocked, s) == 1) count++;
    }
    return count;
}
