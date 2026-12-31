/* The job-control half of process_start_seam.saw: `waitid`'s options and the
 * signal numbers differ by host. And the guard in front of `kill` and `killpg`:
 * the probe asks the runtime to signal 0 and -1, so a runtime that does not
 * refuse them must find these here and not the system. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <signal.h>
#include "probe_signal.h"
#include <string.h>
#include <sys/wait.h>

/* Returns once the child `pid` has stopped, leaving the report of it unread. */
void probe_await_stopped(long pid) {
    siginfo_t info;
    memset(&info, 0, sizeof info);
    waitid(P_PID, (id_t)pid, &info, WSTOPPED | WNOWAIT);
}

static long stopped_here;

/* How many calls the guard has kept from the system. */
long probe_stopped_here(void) { return stopped_here; }

static int guarded(const char *call, pid_t number, int signal_number) {
    if (number < 2) {
        stopped_here++;
        errno = EPERM;
        return -1;
    }
    int (*real)(pid_t, int) = (int (*)(pid_t, int))dlsym(RTLD_NEXT, call);
    return real(number, signal_number);
}

int kill(pid_t pid, int signal_number) { return guarded("kill", pid, signal_number); }

int killpg(pid_t group, int signal_number) { return guarded("killpg", group, signal_number); }

void probe_continue(long pid) {
    probe_signal_child(pid, SIGCONT);
}
