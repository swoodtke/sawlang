/* The C side of the probe of what a group holds in memory: a process that takes
   a number of megabytes and touches every page of them, so that the system
   counts them as its own. */
#include <errno.h>
#include <signal.h>
#include "probe_signal.h"
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

/* A child of this program in the group `group` (its own when 0), holding `megabytes` it has touched, asleep until it is
   ended or its alarm rings. Its pid, once it holds them, or -1. */
long probe_start_hog(long group, long megabytes) {
    int ready[2];
    if (pipe(ready) != 0) return -1;
    pid_t pid = fork();
    if (pid == 0) {
        // own group: it ends by its own alarm, set at the start, or when its parent ends it.
        setpgid(0, (pid_t)group);
        alarm(30);
        close(ready[0]);
        size_t size = (size_t)megabytes << 20;
        volatile char *block = malloc(size ? size : 1);
        if (block == NULL) _exit(2);
        for (size_t at = 0; at < size; at += 4096) block[at] = (char)(at | 1);
        (void)!write(ready[1], "x", 1);
        close(ready[1]);
        for (;;) pause();
    }
    close(ready[1]);
    // own group: it ends by its own alarm, set at the start, or when its parent ends it.
    setpgid(pid, (pid_t)group);
    char byte;
    ssize_t n;
    do {
        n = read(ready[0], &byte, 1);
    } while (n < 0 && errno == EINTR);
    close(ready[0]);
    if (n != 1) {
        probe_signal_child(pid, SIGKILL);
        waitpid(pid, NULL, 0);
        return -1;
    }
    return pid;
}

/* Ends the child `pid` and leaves it to be reaped. */
long probe_kill(long pid) { return probe_signal_child(pid, SIGKILL); }

/* Blocks until the child `pid` has ended, which is left to be reaped. */
long probe_await_end(long pid) {
    siginfo_t info;
    memset(&info, 0, sizeof info);
    while (waitid(P_PID, (id_t)pid, &info, WEXITED | WNOWAIT) != 0) {
        if (errno != EINTR) return -1;
    }
    return 0;
}

/* Ends and reaps the child `pid`. */
long probe_end(long pid) {
    int status;
    probe_signal_child(pid, SIGKILL);
    return waitpid((pid_t)pid, &status, 0);
}
