/* The C side of the probe of the look `terminate` takes at a group: it answers the runtime's look at the group's
   members with the truth, with an empty list, or with a failure, for a while or for good, makes one member another
   user's, whom this program may not signal, and counts the looks and the SIGKILLs sent to a group. The runtime's calls
   bind to the definitions here ahead of the C library's. */
#define _GNU_SOURCE
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __APPLE__
#include <sys/proc.h>
#include <sys/sysctl.h>
#endif

/* What the look finds: 0 the truth, 1 an empty list, 2 a failure, for good, 3 a failure for the next `failures` looks, 4 the
   truth for `failures` looks and a failure after them. */
static atomic_long mode, failures, looks, kills, strays, spared;

void looks_mode(long to, long count) {
    atomic_store(&mode, to);
    atomic_store(&failures, count);
}
long looks_made(void) { return atomic_load(&looks); }
long kills_sent(void) { return atomic_load(&kills); }
long strays_sent(void) { return atomic_load(&strays); }
void looks_reset(void) {
    atomic_store(&looks, 0);
    atomic_store(&kills, 0);
}

/* Whether the look is to fail now. */
static int fails_now(void) {
    long how = atomic_load(&mode);
    if (how == 2) return 1;
    if (how == 3 && atomic_fetch_sub(&failures, 1) > 0) return 1;
    if (how == 4 && atomic_fetch_sub(&failures, 1) <= 0) return 1;
    return 0;
}

#ifdef __APPLE__
static int real_sysctl(int *a, u_int b, void *c, size_t *d, void *e, size_t f) {
    int (*real)(int *, u_int, void *, size_t *, void *, size_t) =
        (int (*)(int *, u_int, void *, size_t *, void *, size_t))dlsym(RTLD_NEXT, "sysctl");
    return real(a, b, c, d, e, f);
}

int sysctl(int *mib, u_int n, void *old, size_t *size, void *new, size_t new_size) {
    if (n == 4 && mib[0] == CTL_KERN && mib[1] == KERN_PROC && mib[2] == KERN_PROC_PGRP) {
        /* A look is a pair of calls, the second with room to write: it is the one that is counted and made to fail. */
        if (old != NULL) {
            atomic_fetch_add(&looks, 1);
            if (fails_now()) {
                errno = EMFILE;
                return -1;
            }
        }
        if (atomic_load(&mode) == 1) {
            *size = 0;
            return 0;
        }
    }
    return real_sysctl(mib, n, old, size, new, new_size);
}

/* The members of `group`, as the system lists them. */
static struct kinfo_proc *members(long group, size_t *count) {
    int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_PGRP, (int)group};
    size_t size = 0;
    *count = 0;
    if (real_sysctl(mib, 4, NULL, &size, NULL, 0)) return NULL;
    size += 16 * sizeof(struct kinfo_proc);
    struct kinfo_proc *all = malloc(size);
    if (real_sysctl(mib, 4, all, &size, NULL, 0)) {
        free(all);
        return NULL;
    }
    *count = size / sizeof *all;
    return all;
}

static long each_member(long group, long *pids, long room, int running_only) {
    size_t count = 0;
    struct kinfo_proc *all = members(group, &count);
    long found = 0;
    for (size_t i = 0; i < count; i++) {
        if (running_only && all[i].kp_proc.p_stat == SZOMB) continue;
        if (found < room) pids[found] = all[i].kp_proc.p_pid;
        found++;
    }
    free(all);
    return found;
}
#else
static char empty_directory[64];
static DIR *(*real_opendir_fn)(const char *);

DIR *opendir(const char *path) {
    if (real_opendir_fn == NULL) real_opendir_fn = (DIR * (*)(const char *)) dlsym(RTLD_NEXT, "opendir");
    if (strcmp(path, "/proc") == 0) {
        atomic_fetch_add(&looks, 1);
        if (fails_now()) {
            errno = EMFILE;
            return NULL;
        }
        if (atomic_load(&mode) == 1) {
            if (empty_directory[0] == 0) {
                strcpy(empty_directory, "/tmp/saw_looks_XXXXXX");
                if (mkdtemp(empty_directory) == NULL) empty_directory[0] = 0;
            }
            return real_opendir_fn(empty_directory);
        }
    }
    return real_opendir_fn(path);
}

/* The running members of `group`: /proc, read plainly. */
static long each_member(long group, long *pids, long room, int running_only) {
    DIR *proc = real_opendir_fn ? real_opendir_fn("/proc") : opendir("/proc");
    long found = 0;
    struct dirent *entry;
    while (proc != NULL && (entry = readdir(proc)) != NULL) {
        if (entry->d_name[0] < '1' || entry->d_name[0] > '9') continue;
        pid_t pid = (pid_t)atol(entry->d_name);
        if (getpgid(pid) != (pid_t)group) continue;
        if (running_only) {
            char path[64], text[512];
            snprintf(path, sizeof path, "/proc/%d/stat", (int)pid);
            FILE *f = fopen(path, "r");
            if (f == NULL) continue;
            size_t n = fread(text, 1, sizeof text - 1, f);
            fclose(f);
            text[n] = 0;
            char *e = strrchr(text, ')');
            if (e == NULL || e[2] == 'Z' || e[2] == 'X' || e[2] == 'x') continue;
        }
        if (found < room) pids[found] = pid;
        found++;
    }
    if (proc != NULL) closedir(proc);
    return found;
}
#endif

static int is_child(pid_t pid) {
    siginfo_t info;
    memset(&info, 0, sizeof info);
    return pid > 0 && waitid(P_PID, (id_t)pid, &info, WEXITED | WNOHANG | WNOWAIT) == 0;
}

/* A member this program may not signal, as another user's cannot be. */
int kill(pid_t pid, int number) {
    int (*real)(pid_t, int) = (int (*)(pid_t, int))dlsym(RTLD_NEXT, "kill");
    if (number != 0 && !is_child(pid) && pid != (pid_t)atomic_load(&spared)) {
        atomic_fetch_add(&strays, 1);
        errno = ESRCH;
        return -1;
    }
    if (pid != 0 && pid == (pid_t)atomic_load(&spared)) {
        errno = EPERM;
        return -1;
    }
    return real(pid, number);
}

/* With a member spared, the host's rule for a group one of whose members is another user's: each member this program may
   signal is, and the answer is 0 when there was one (Linux counts a zombie, which still takes the signal, macOS does
   not), EPERM when there was none and a member was refused. */
int killpg(pid_t group, int number) {
    int (*real)(pid_t, int) = (int (*)(pid_t, int))dlsym(RTLD_NEXT, "killpg");
    int (*one)(pid_t, int) = (int (*)(pid_t, int))dlsym(RTLD_NEXT, "kill");
    if (!is_child(group) || group == getpgrp()) {
        atomic_fetch_add(&strays, 1);
        errno = ESRCH;
        return -1;
    }
    if (number == SIGKILL) atomic_fetch_add(&kills, 1);
    long keep = atomic_load(&spared);
    if (keep == 0) return real(group, number);
    long pids[256];
    /* A zombie takes the signal on Linux, which has not released it, and is skipped on macOS. */
#ifdef __APPLE__
    long count = each_member(group, pids, 256, 1);
#else
    long count = each_member(group, pids, 256, 0);
#endif
    if (count > 256) count = 256;
    int reached = 0, refused = 0;
    for (long i = 0; i < count; i++) {
        if (pids[i] == keep) {
            refused = 1;
            continue;
        }
        one((pid_t)pids[i], number);
        reached = 1;
    }
    if (reached) return 0;
    errno = refused ? EPERM : ESRCH;
    return -1;
}

/* Whether the host's `killpg` counts an ended member that is not reaped as signalled (Linux), so that a group of nothing but
   such members and one another user's is answered 0 and not refused. */
long zombies_take_signals(void) {
#ifdef __APPLE__
    return 0;
#else
    return 1;
#endif
}

/* A running member of `group` that is not its leader and the newest, made another user's from now on; its pid, or 0. The
   system lists the newest first on macOS, which a look that stops at the first member would take for all. */
long spare_member(long group) {
    long pids[256];
    long count = each_member(group, pids, 256, 1);
    long found = 0;
    for (long i = 0; i < count && i < 256; i++) {
        if (pids[i] != group && pids[i] > found) found = pids[i];
    }
    atomic_store(&spared, found);
    return found;
}

void spare_none(void) { atomic_store(&spared, 0); }

/* How many members of `group` have not ended, by the helper's own look. */
long true_members(long group) {
    long pids[256];
    long count = each_member(group, pids, 256, 1);
    return count;
}

/* Reaps the child `pid` behind the runtime's back, as C code that waits for every child does. */
long reaps(long pid) { return waitpid((pid_t)pid, NULL, 0); }
