/* The job-control half of process_start_seam.saw: `waitid`'s options and the
 * signal numbers differ by host. */
#include <signal.h>
#include <string.h>
#include <sys/wait.h>

/* Returns once the child `pid` has stopped, leaving the report of it unread. */
void probe_await_stopped(long pid) {
    siginfo_t info;
    memset(&info, 0, sizeof info);
    waitid(P_PID, (id_t)pid, &info, WSTOPPED | WNOWAIT);
}

void probe_continue(long pid) {
    kill((pid_t)pid, SIGCONT);
}
