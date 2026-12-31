/* The C side of the probes of process groups: counts the signals the runtime
   sends to a process or group that is no child of this program, and reads what
   the system says of a process, a group and a session. The runtime's calls bind
   to the definitions here ahead of the C library's. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <signal.h>
#include "probe_signal.h"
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
#else
#include <dirent.h>
#include <fcntl.h>
#endif

static atomic_long stray_signals;
static atomic_long group_kills;

static int real_kill(pid_t pid, int signal) {
    int (*real)(pid_t, int) = (int (*)(pid_t, int))dlsym(RTLD_NEXT, "kill");
    return real(pid, signal);
}

static int real_killpg(pid_t group, int signal) {
    int (*real)(pid_t, int) = (int (*)(pid_t, int))dlsym(RTLD_NEXT, "killpg");
    return real(group, signal);
}

/* Whether `pid` is a child not reaped yet, running or ended. */
static int is_child(pid_t pid) {
    siginfo_t info;
    memset(&info, 0, sizeof info);
    return pid > 0 && waitid(P_PID, (id_t)pid, &info, WEXITED | WNOHANG | WNOWAIT) == 0;
}

/* A signal is stray when its target is no child of this program before it or
   after it. One whose target is no child is counted and never delivered: a
   program with the bug this looks for would otherwise signal whoever has the
   id. */
int kill(pid_t pid, int signal) {
    if (signal != 0 && !is_child(pid)) {
        atomic_fetch_add(&stray_signals, 1);
        errno = ESRCH;
        return -1;
    }
    int answer = real_kill(pid, signal);
    int code = errno;
    if (signal != 0 && !is_child(pid)) atomic_fetch_add(&stray_signals, 1);
    errno = code;
    return answer;
}

/* A group is stray unless a child of this program leads it, whichever way, and
   it is never this program's own. */
int killpg(pid_t group, int signal) {
    if (signal != 0 && (!is_child(group) || group == getpgrp())) {
        atomic_fetch_add(&stray_signals, 1);
        errno = ESRCH;
        return -1;
    }
    if (signal == SIGKILL) atomic_fetch_add(&group_kills, 1);
    int answer = real_killpg(group, signal);
    int code = errno;
    if (signal != 0 && !is_child(group)) atomic_fetch_add(&stray_signals, 1);
    errno = code;
    return answer;
}

/* How many signals it sent to a process or group that was no child of it. */
long probe_stray_signals(void) { return atomic_load(&stray_signals); }

/* How many SIGKILLs it sent to a group. */
long probe_kills(void) { return atomic_load(&group_kills); }

/* Whether the process `pid` exists and has not ended: one that ended and is not
   reaped yet does not count. */
long probe_runs(long pid) {
#ifdef __APPLE__
    int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_PID, (int)pid};
    struct kinfo_proc info;
    size_t size = sizeof info;
    if (sysctl(mib, 4, &info, &size, NULL, 0) != 0 || size == 0) return 0;
    return info.kp_proc.p_stat != SZOMB;
#else
    char path[64];
    snprintf(path, sizeof path, "/proc/%ld/stat", pid);
    FILE *stat = fopen(path, "r");
    if (stat == NULL) return 0;
    char text[512];
    size_t n = fread(text, 1, sizeof text - 1, stat);
    fclose(stat);
    text[n] = 0;
    char *name_end = strrchr(text, ')');
    if (name_end == NULL || name_end[1] != ' ') return 0;
    char state = name_end[2];
    return state != 'Z' && state != 'X' && state != 'x';
#endif
}

/* How many members of the group `group` have not ended. */
long probe_group_members(long group) {
    long running = 0;
#ifdef __APPLE__
    int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_PGRP, (int)group};
    size_t size = 0;
    if (sysctl(mib, 4, NULL, &size, NULL, 0) != 0) return -1;
    size += 16 * sizeof(struct kinfo_proc);
    struct kinfo_proc *members = malloc(size);
    if (members == NULL) return -1;
    if (sysctl(mib, 4, members, &size, NULL, 0) != 0) {
        free(members);
        return -1;
    }
    for (size_t i = 0; i < size / sizeof(struct kinfo_proc); i++) {
        if (members[i].kp_proc.p_stat != SZOMB) running++;
    }
    free(members);
#else
    DIR *proc = opendir("/proc");
    if (proc == NULL) return -1;
    struct dirent *entry;
    while ((entry = readdir(proc)) != NULL) {
        if (entry->d_name[0] < '1' || entry->d_name[0] > '9') continue;
        char path[64];
        snprintf(path, sizeof path, "/proc/%.20s/stat", entry->d_name);
        FILE *stat = fopen(path, "r");
        if (stat == NULL) continue;
        char text[512];
        size_t n = fread(text, 1, sizeof text - 1, stat);
        fclose(stat);
        text[n] = 0;
        char *name_end = strrchr(text, ')');
        char state;
        long parent, in_group;
        if (name_end == NULL || sscanf(name_end + 1, " %c %ld %ld", &state, &parent, &in_group) != 3) continue;
        if (in_group == group && state != 'Z' && state != 'X' && state != 'x') running++;
    }
    closedir(proc);
#endif
    return running;
}

long probe_group_of(long pid) { return getpgid((pid_t)pid); }

long probe_session_of(long pid) { return getsid((pid_t)pid); }

long probe_own_group(void) { return getpgrp(); }

long probe_own_session(void) { return getsid(0); }

/* ---- The processes the probes start: this program again, in a role ---------
 * Each sets an alarm, so none outlives its probe by long, and each says `ready`
 * on standard output once it is as its role wants. The ones that fork count down
 * from a number a probe gives, never more than 2000. */
#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <pthread.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <time.h>

static void say(const char *text) { (void)!write(1, text, strlen(text)); }

static void nap_ms(long ms) {
    struct timespec t = {ms / 1000, (ms % 1000) * 1000000};
    nanosleep(&t, NULL);
}

enum { ROLE_STAYS = 1, ROLE_LEAVES_FOR_PARENT = 2, ROLE_LEAVES_FOR_SIBLING = 3, ROLE_COMET = 4, ROLE_FORKER = 5,
       ROLE_LINGERS = 6 };

/* A process in `role`; `n` and `extra` are the role's numbers. It never returns. */
long probe_role(long role, long n, long extra) {
    alarm(40);
    switch (role) {
    case ROLE_STAYS:
        say("ready\n");
        for (;;) pause();
    case ROLE_LEAVES_FOR_PARENT: {
        /* The leader of a group moves into its parent's group, as a program under job control may. */
        // own group: it ends by its own alarm, set at the start of its role, or when its parent's does.
        int rc = setpgid(0, getpgid(getppid()));
        /* `extra` 1: it ignores SIGTERM. */
        if (extra == 1) signal(SIGTERM, SIG_IGN);
        say(rc == 0 ? "ready\n" : "refused\n");
        for (;;) pause();
    }
    case ROLE_LEAVES_FOR_SIBLING: {
        /* ... or into the group of a process of its own, which stays when it is gone. It holds descriptor 3, which
           it answers on once it is told to, and none of the standard three. */
        pid_t other = fork();
        if (other == 0) {
            // own group: it ends by its own alarm, set at the start of its role, or when its parent's does.
            setpgid(0, 0);
            alarm(8);
            close(0);
            close(1);
            close(2);
            char byte;
            if (read(3, &byte, 1) == 1) (void)!write(3, "alive", 5);
            _exit(0);
        }
        // own group: it ends by its own alarm, set at the start of its role, or when its parent's does.
        setpgid(other, other);
        // own group: it ends by its own alarm, set at the start of its role, or when its parent's does.
        int rc = setpgid(0, other);
        char text[64];
        snprintf(text, sizeof text, "%s %d\n", rc == 0 ? "ready" : "refused", (int)other);
        say(text);
        for (;;) pause();
    }
    case ROLE_COMET: {
        /* `extra` chains, each member forking the next and leaving at once, n generations at most. The last of a chain
           stays a while, so one that got away is there to be counted. */
        if (n * extra > 2000) _exit(9);
        for (long c = 0; c < extra; c++) {
            if (fork() == 0) {
                time_t end = time(NULL) + 15;
                alarm(20);
                for (long i = 0; i < n && time(NULL) < end; i++) {
                    pid_t pid = fork();
                    if (pid < 0) _exit(1);
                    if (pid > 0) _exit(0);
                    alarm(20);
                }
                nap_ms(3000);
                _exit(0);
            }
        }
        say("ready\n");
        for (;;) pause();
    }
    case ROLE_FORKER:
        /* The leader forks n members that stay, one after the other. */
        if (n > 1000) _exit(9);
        say("ready\n");
        for (long i = 0; i < n; i++) {
            pid_t pid = fork();
            if (pid < 0) break;
            if (pid == 0) {
                alarm(10);
                for (;;) pause();
            }
        }
        for (;;) pause();
    case ROLE_LINGERS: {
        /* The leader holds a loopback connection with bytes its peer never reads and SO_LINGER of n hundredths of a
           second, so its exit takes that long on macOS. The peer is a process outside the group. `extra` 1: it ignores
           SIGTERM. */
        int l = socket(AF_INET, SOCK_STREAM, 0);
        struct sockaddr_in at = {0};
        at.sin_family = AF_INET;
        at.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        socklen_t len = sizeof at;
        if (bind(l, (struct sockaddr *)&at, sizeof at) || listen(l, 1) || getsockname(l, (struct sockaddr *)&at, &len)) _exit(7);
        pid_t peer = fork();
        if (peer == 0) {
            // own group: it ends by its own alarm, set at the start of its role, or when its parent's does.
            setpgid(0, 0);
            alarm(8);
            close(1);
            int c = accept(l, NULL, NULL);
            (void)c;
            for (;;) pause();
        }
        // own group: it ends by its own alarm, set at the start of its role, or when its parent's does.
        setpgid(peer, peer);
        close(l);
        int s = socket(AF_INET, SOCK_STREAM, 0);
        if (connect(s, (struct sockaddr *)&at, sizeof at)) _exit(6);
#ifdef __APPLE__
        struct linger how = {1, (int)n};
#else
        /* Linux counts the time in seconds. */
        struct linger how = {1, (int)((n + 99) / 100)};
#endif
        setsockopt(s, SOL_SOCKET, SO_LINGER, &how, sizeof how);
        fcntl(s, F_SETFL, O_NONBLOCK);
        static char block[65536];
        for (int i = 0; i < 200; i++) {
            if (write(s, block, sizeof block) < 0) nap_ms(1);
        }
        fcntl(s, F_SETFL, 0);
        if (extra == 1) signal(SIGTERM, SIG_IGN);
        say("ready\n");
        for (;;) pause();
    }
    }
    _exit(8);
}

/* ---- What the Linux half of a look must not miss ---------------------------- */

/* Takes every descriptor but `spare` of them, and gives them back with `probe_give_back_descriptors`. */
static int taken[4096];
static int taken_count;
long probe_take_descriptors(long spare) {
    taken_count = 0;
    int fd;
    while (taken_count < 4096 && (fd = dup(1)) >= 0) taken[taken_count++] = fd;
    for (long i = 0; i < spare && taken_count > 0; i++) close(taken[--taken_count]);
    return taken_count;
}

void probe_give_back_descriptors(void) {
    while (taken_count > 0) close(taken[--taken_count]);
}

/* A child of this program, in the group `group` (its own when 0), whose main thread has gone by `pthread_exit` while another
   thread sleeps: Linux lists it as a zombie that runs. Its pid, which is the group's. */
static void *sleeps_on(void *unused) {
    (void)unused;
    alarm(20);
    for (;;) pause();
    return NULL;
}

static void *leaves_by_pthread_exit(void *unused) {
    (void)unused;
    pthread_t other;
    pthread_create(&other, NULL, sleeps_on, NULL);
    pthread_exit(NULL);
    return NULL;
}

long probe_start_headless(long group) {
    pid_t pid = fork();
    if (pid == 0) {
        // own group: it ends by its own alarm, set at the start of its role, or when its parent's does.
        setpgid(0, (pid_t)group);
        pthread_t main_thread;
        pthread_create(&main_thread, NULL, leaves_by_pthread_exit, NULL);
        /* The first thread of the process is this one: it leaves, and the others run. */
        pthread_exit(NULL);
    }
    // own group: it ends by its own alarm, set at the start of its role, or when its parent's does.
    setpgid(pid, (pid_t)group);
    return pid;
}

/* A member of the group `group`, asleep, which ends by itself after 20 s; its pid. */
long probe_start_member(long group) {
    pid_t pid = fork();
    if (pid == 0) {
        // own group: it ends by its own alarm, set at the start of its role, or when its parent's does.
        setpgid(0, (pid_t)group);
        alarm(20);
        for (;;) pause();
    }
    // own group: it ends by its own alarm, set at the start of its role, or when its parent's does.
    setpgid(pid, (pid_t)group);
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

long probe_end(long pid) {
    int status;
    probe_signal_child(pid, SIGKILL);
    return waitpid((pid_t)pid, &status, 0);
}

/* ---- How many programs the runtime started --------------------------------- */
#include <spawn.h>

static atomic_long spawns;

/* Counts each start of a program, and makes it. */
int posix_spawn(pid_t *pid, const char *path, const posix_spawn_file_actions_t *actions, const posix_spawnattr_t *attributes,
                char *const argv[], char *const envp[]) {
    int (*real)(pid_t *, const char *, const posix_spawn_file_actions_t *, const posix_spawnattr_t *, char *const[],
                char *const[]) = dlsym(RTLD_NEXT, "posix_spawn");
    atomic_fetch_add(&spawns, 1);
    return real(pid, path, actions, attributes, argv, envp);
}

long probe_spawns(void) { return atomic_load(&spawns); }
