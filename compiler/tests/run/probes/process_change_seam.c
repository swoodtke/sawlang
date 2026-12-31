/* The C side of process_change_seam.saw and process_wait_change.saw: waits that the system itself answers, so that
   no clock decides when a child has stopped, gone on or ended. Each call returns once the system reports the state to
   a parent and leaves the report unread. */
#define _GNU_SOURCE
#include <errno.h>
#include <sched.h>
#include <signal.h>
#include "probe_signal.h"
#include <stdio.h>
#include <string.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __APPLE__
#include <libproc.h>
#include <sys/proc.h>
#endif

/* Whether the process runs no more, because a signal stopped it. */
static int is_stopped(pid_t pid) {
#ifdef __APPLE__
    struct proc_bsdinfo info;
    if (proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, &info, sizeof info) != (int)sizeof info) return 0;
    return info.pbi_status == SSTOP;
#else
    char path[64], text[512];
    snprintf(path, sizeof path, "/proc/%d/stat", (int)pid);
    FILE *file = fopen(path, "r");
    if (file == NULL) return 0;
    size_t count = fread(text, 1, sizeof text - 1, file);
    fclose(file);
    text[count] = '\0';
    char *after = strrchr(text, ')');
    return after != NULL && after[1] == ' ' && (after[2] == 'T' || after[2] == 't');
#endif
}

/* Whether the system reports `code` for the child, without taking the report. */
static int reports(pid_t pid, int options, int code) {
    siginfo_t info;
    memset(&info, 0, sizeof info);
    if (waitid(P_PID, (id_t)pid, &info, options | WNOHANG | WNOWAIT) != 0) return 0;
    return info.si_pid != 0 && info.si_code == code;
}

/* Stops the child with SIGSTOP and returns once it is stopped and its parent can be told so. A signal sent to a
   process that is still being made may be lost, so it is sent again until the stop is there. */
void probe_stop(long pid) {
    while (!is_stopped((pid_t)pid) || !reports((pid_t)pid, WSTOPPED, CLD_STOPPED)) {
        probe_signal_child(pid, SIGSTOP);
        sched_yield();
    }
}

/* Returns once the child has gone on after a stop and its parent can be told so. */
void probe_await_continued(long pid) {
    while (is_stopped((pid_t)pid) || !reports((pid_t)pid, WCONTINUED, CLD_CONTINUED)) sched_yield();
}

/* Returns once the child has ended, which is left to be reaped. */
void probe_await_end(long pid) {
    siginfo_t info;
    memset(&info, 0, sizeof info);
    while (waitid(P_PID, (id_t)pid, &info, WEXITED | WNOWAIT) != 0 && errno == EINTR) {
    }
}

/* Stops the child as `probe_stop` does and returns once it is stopped, whether or not its parent has already been
   told: for a stop that another thread of the parent is waiting to take. */
void probe_stop_state(long pid) {
    while (!is_stopped((pid_t)pid)) {
        probe_signal_child(pid, SIGSTOP);
        sched_yield();
    }
}

/* Gives the other threads the processor for a moment. */
void probe_pause(void) { usleep(200); }
