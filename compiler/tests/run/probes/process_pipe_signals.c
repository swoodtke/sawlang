/* The C side of process_pipe_write_raises_no_signal.saw: what this process does
   with SIGPIPE, which Saw has no name for, and the pipe seams called with what
   std never gives them. */
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <string.h>
#include <unistd.h>

static atomic_long heard;

static void hear(int signal) {
    (void)signal;
    atomic_fetch_add(&heard, 1);
}

/* 0 the default, 1 ignored, 2 counted by a handler. */
void probe_pipe_action(long how) {
    struct sigaction action;
    memset(&action, 0, sizeof action);
    sigemptyset(&action.sa_mask);
    action.sa_handler = how == 0 ? SIG_DFL : how == 1 ? SIG_IGN : hear;
    sigaction(SIGPIPE, &action, NULL);
}

/* The same numbers for the disposition as it stands. */
long probe_pipe_action_now(void) {
    struct sigaction action;
    sigaction(SIGPIPE, NULL, &action);
    return action.sa_handler == SIG_DFL ? 0 : action.sa_handler == SIG_IGN ? 1 : 2;
}

long probe_heard(void) { return atomic_exchange(&heard, 0); }

static long masked(void) {
    sigset_t now;
    pthread_sigmask(SIG_BLOCK, NULL, &now);
    return sigismember(&now, SIGPIPE);
}

static long is_pending(void) {
    sigset_t pending;
    sigpending(&pending);
    return sigismember(&pending, SIGPIPE);
}

long probe_pipe_masked(void) { return masked(); }

/* Blocks SIGPIPE in this thread, the only one, and raises one that stays pending:
   for the thread, or for the process when `whole` is not 0. */
void probe_leave_one_pending(long whole) {
    sigset_t one;
    sigemptyset(&one);
    sigaddset(&one, SIGPIPE);
    pthread_sigmask(SIG_BLOCK, &one, NULL);
    if (whole) kill(getpid(), SIGPIPE);
    else pthread_kill(pthread_self(), SIGPIPE);
}

/* Whether SIGPIPE is still blocked here, with one pending. */
long probe_one_is_pending(void) { return masked() && is_pending(); }

/* Lets the pending one through, and unblocks the signal. */
void probe_let_it_through(void) {
    sigset_t one;
    sigemptyset(&one);
    sigaddset(&one, SIGPIPE);
    pthread_sigmask(SIG_UNBLOCK, &one, NULL);
}

long probe_blocks(long fd) { return (fcntl((int)fd, F_GETFL) & O_NONBLOCK) == 0; }

long probe_closes_on_exec(long fd) { return (fcntl((int)fd, F_GETFD) & FD_CLOEXEC) != 0; }

void probe_close(long fd) { close((int)fd); }
