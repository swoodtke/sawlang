/* The signals a probe's C helper sends to a process or a group it started.
   `kill` and `killpg` take 0, -1 and 1 for the caller's own group, every
   process the caller may signal and the init process, so a pid that a failed
   `fork` or `posix_spawn` left behind, or a field never set, must never reach
   them. These two refuse a number under 2 (or one that does not fit a pid_t)
   with a line on standard error and an answer of -1, errno EINVAL, before the
   system call. A helper that signals anything but `getpid()` goes through them.

   ENTRY POINTS:
     probe_signal_child
     probe_signal_group

   A test builds this header with `kill` and `killpg` defined as stubs
   (tools/test_child_groups.py). */
#ifndef PROBE_SIGNAL_H
#define PROBE_SIGNAL_H

#include <errno.h>
#include <limits.h>
#include <signal.h>
#include <stdio.h>
#include <sys/types.h>

static inline int probe_signal_refuses(const char *call, long number) {
    if (number >= 2 && number <= INT_MAX) return 0;
    fprintf(stderr, "probe_signal: %s of %ld refused\n", call, number);
    errno = EINVAL;
    return 1;
}

static inline int probe_signal_child(long pid, int signal_number) {
    if (probe_signal_refuses("kill", pid)) return -1;
    return kill((pid_t)pid, signal_number);
}

static inline int probe_signal_group(long group, int signal_number) {
    if (probe_signal_refuses("killpg", group)) return -1;
    return killpg((pid_t)group, signal_number);
}

#endif
