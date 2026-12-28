/* The C half of runtime_seams_system.saw: the twin, which asks the system itself for its name and
 * this process's identity, and the launcher that runs this program again as a child. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __APPLE__
#include <mach-o/dyld.h>
#endif

static const char *self_path(void) {
    static char path[4096];
#ifdef __APPLE__
    uint32_t size = sizeof path;
    if (_NSGetExecutablePath(path, &size) != 0) return NULL;
#else
    ssize_t n = readlink("/proc/self/exe", path, sizeof path - 1);
    if (n < 0) return NULL;
    path[n] = 0;
#endif
    return path;
}

/* Runs this program as a child with the argument `mode`, a session's leader when `leader` is
 * nonzero; its standard output is this one's. Returns its exit status. */
long probe_run_child(const char *mode, long leader) {
    const char *self = self_path();
    pid_t pid = fork();
    if (pid == 0) {
        if (leader) setsid(); // own group: the child prints its lines and ends, and its parent waits for it
        execl(self, self, "child", mode, (char *)NULL);
        _exit(127);
    }
    int status;
    waitpid(pid, &status, 0);
    return WIFEXITED(status) ? WEXITSTATUS(status) : 255 + WTERMSIG(status);
}

/* What `uname` says, field `which`: 0 system, 1 release, 2 version, 3 machine, 4 host. */
const char *probe_uname(long which) {
    static struct utsname names;
    uname(&names);
    switch (which) {
    case 0: return names.sysname;
    case 1: return names.release;
    case 2: return names.version;
    case 3: return names.machine;
    default: return names.nodename;
    }
}

long probe_equal(const char *first, const char *second) { return strcmp(first, second) == 0; }

/* The identity words, in the seam's order. */
long probe_identity(long k) {
    switch (k) {
    case 0: return getpid();
    case 1: return getppid();
    case 2: return getpgrp();
    case 3: return getsid(0);
    case 4: return getuid();
    case 5: return geteuid();
    case 6: return getgid();
    default: return getegid();
    }
}

/* Whether this process leads a group of its own. */
long probe_leads_group(void) { return getpgrp() == getpid(); } // own group: it only asks, and makes no group
