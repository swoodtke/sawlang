/* The C side of the probe of the member that a look misses: it makes the miss happen at the one moment it can, with no
   race to hope for. The runtime's calls bind to the definitions here ahead of the C library's.
   - `late_after_kill(group)` arms it: the next SIGKILL sent to the group is followed at once by a new member of the
     group, one the signal never reached, and the next look at the group's members finds nobody, as a look does that is
     taken while the member is being made.
   - `late_hide_next()` makes the next look find nobody, with no member made.
   - `late_blind_until_signal()` makes the armed miss last: the looks that follow find nobody until another SIGKILL has
     gone to the group, as they do over a member that goes on making others.
   - `late_after_nth_kill(group, n)` makes the member at the n-th SIGKILL, with the looks left true.
   - `late_oversleep_once(us)` makes the signal that makes the member take that much longer, as one does on a loaded host.
   - `late_swallow_kills(n)` makes the next n SIGKILLs go nowhere, and the looks are counted. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <signal.h>
#include "probe_signal.h"
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __APPLE__
#include <sys/proc.h>
#include <sys/sysctl.h>
#else
#include <dirent.h>
#endif

static atomic_long armed_group;
static atomic_long hides;
static atomic_long looks;
static atomic_long late_pid;
static atomic_long blind_until_signal;
static atomic_long armed_count;
static atomic_long oversleep_us;
static atomic_long swallow;

/* Hides the next look from the members, and counts it. */
void late_hide_next(void) { atomic_store(&hides, 1); }

void late_blind_until_signal(void) { atomic_store(&blind_until_signal, 1); }

void late_after_kill(long group) {
    atomic_store(&late_pid, 0);
    atomic_store(&armed_count, 1);
    atomic_store(&armed_group, group);
}

/* The member is made after the `n`-th SIGKILL to the group, and no look misses it. */
void late_after_nth_kill(long group, long n) {
    atomic_store(&late_pid, 0);
    atomic_store(&armed_count, n);
    atomic_store(&armed_group, -group);
}

void late_oversleep_once(long us) { atomic_store(&oversleep_us, us); }

void late_swallow_kills(long on) { atomic_store(&swallow, on); }

/* A SIGKILL that does reach the group, for the clean-up after a swallowed one. */
void late_kill_for_real(long group) {
    atomic_store(&swallow, 0);
    int (*real)(pid_t, int) = (int (*)(pid_t, int))dlsym(RTLD_NEXT, "killpg");
    for (int i = 0; i < 20; i++) {
        real((pid_t)group, SIGKILL);
        usleep(1000);
    }
}

long late_looks(void) { return atomic_load(&looks); }
void late_reset_looks(void) { atomic_store(&looks, 0); }

/* The member made after the signal: its pid, 0 when none has been. */
long late_member(void) { return atomic_load(&late_pid); }

/* Whether the late member, a child of this program, runs: one that ended and is not reaped does not. */
long late_runs(void) {
    long pid = atomic_load(&late_pid);
    if (pid == 0) return 0;
    siginfo_t info;
    memset(&info, 0, sizeof info);
    return waitid(P_PID, (id_t)pid, &info, WEXITED | WNOHANG | WNOWAIT) == 0 && info.si_pid == 0;
}

/* Ends and reaps the late member, if there is one. */
void late_clean(void) {
    atomic_store(&blind_until_signal, 0);
    atomic_store(&swallow, 0);
    atomic_store(&oversleep_us, 0);
    long pid = atomic_exchange(&late_pid, 0);
    if (pid == 0) return;
    probe_signal_child(pid, SIGKILL);
    waitpid((pid_t)pid, NULL, 0);
}

static int is_child(pid_t pid) {
    siginfo_t info;
    memset(&info, 0, sizeof info);
    return pid > 0 && waitid(P_PID, (id_t)pid, &info, WEXITED | WNOHANG | WNOWAIT) == 0;
}

/* After the signal has gone to the armed group, a member of it that no signal has reached, and a look that misses it. */
int killpg(pid_t group, int number) {
    int (*real)(pid_t, int) = (int (*)(pid_t, int))dlsym(RTLD_NEXT, "killpg");
    if (number == SIGKILL && atomic_load(&swallow) > 0) {
        atomic_fetch_sub(&swallow, 1);
        return 0;
    }
    int answer = real(group, number);
    int code = errno;
    if (number == SIGKILL && atomic_load(&hides) == 2) atomic_store(&hides, 0);
    long armed = atomic_load(&armed_group);
    int quiet = armed < 0;
    if (number == SIGKILL && (armed == (long)group || armed == -(long)group) && is_child(group)) {
        if (atomic_fetch_sub(&armed_count, 1) > 1) goto done;
        atomic_store(&armed_group, 0);
        pid_t pid = fork();
        if (pid == 0) {
            // own group: it ends by its own alarm, or by the probe's clean-up.
            setpgid(0, group);
            alarm(20);
            for (;;) pause();
        }
        // own group: it ends by its own alarm, or by the probe's clean-up.
        setpgid(pid, group);
        atomic_store(&late_pid, pid);
        if (!quiet) atomic_store(&hides, atomic_load(&blind_until_signal) ? 2 : 1);
        long stall = atomic_exchange(&oversleep_us, 0);
        if (stall > 0) {
            struct timespec t = {stall / 1000000, (stall % 1000000) * 1000};
            nanosleep(&t, NULL);
        }
    }
done:
    errno = code;
    return answer;
}

/* Whether this look is hidden: one look is a pair of calls on macOS, the second with room to write, which consumes it. */
#ifdef __APPLE__
int sysctl(int *mib, u_int n, void *old, size_t *size, void *new, size_t new_size) {
    int (*real)(int *, u_int, void *, size_t *, void *, size_t) =
        (int (*)(int *, u_int, void *, size_t *, void *, size_t))dlsym(RTLD_NEXT, "sysctl");
    if (n == 4 && mib[0] == CTL_KERN && mib[1] == KERN_PROC && mib[2] == KERN_PROC_PGRP) {
        if (old != NULL) atomic_fetch_add(&looks, 1);
        if (atomic_load(&hides) != 0) {
            if (old != NULL && atomic_load(&hides) == 1) atomic_store(&hides, 0);
            *size = 0;
            return 0;
        }
    }
    return real(mib, n, old, size, new, new_size);
}
#else
static char empty_directory[64];

DIR *opendir(const char *path) {
    DIR *(*real)(const char *) = (DIR * (*)(const char *)) dlsym(RTLD_NEXT, "opendir");
    if (strcmp(path, "/proc") == 0) {
        atomic_fetch_add(&looks, 1);
        long hidden = atomic_load(&hides);
        if (hidden == 1) atomic_store(&hides, 0);
        if (hidden != 0) {
            if (empty_directory[0] == 0) {
                strcpy(empty_directory, "/tmp/saw_late_XXXXXX");
                if (mkdtemp(empty_directory) == NULL) empty_directory[0] = 0;
            }
            return real(empty_directory);
        }
    }
    return real(path);
}
#endif
