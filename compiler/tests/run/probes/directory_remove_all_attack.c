/* The C half of directory_remove_all_attack.saw: a second process that swaps a
 * directory for a link or adds files as fast as it goes, and a count of what a
 * directory holds. */
#define _GNU_SOURCE
#include <dirent.h>
#include <fcntl.h>
#include <sched.h>
#include <signal.h>
#include "probe_signal.h"
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static char root[512];

/* The only directory the swapper and the adder may touch. */
long probe_root(const char *path) {
    if (strlen(path) >= sizeof root) return -1;
    strcpy(root, path);
    return 0;
}

/* Whether `path` is the root or lies below it, with no `..` component. */
static int below_root(const char *path) {
    size_t n = strlen(root);
    if (n == 0 || strncmp(path, root, n) != 0 || (path[n] != 0 && path[n] != '/')) return 0;
    return strstr(path, "/../") == NULL && !(strlen(path) >= 3 && strcmp(path + strlen(path) - 3, "/..") == 0);
}

/* Files whose names begin with `f` in `dir`, or -1. */
long probe_count_files(const char *dir) {
    long n = 0;
    DIR *d = opendir(dir);
    if (d == NULL) return -1;
    for (struct dirent *e; (e = readdir(d));) n += e->d_name[0] == 'f';
    closedir(d);
    return n;
}

/* The swaps made so far. */
long probe_swaps(void);

/* What the swapper and its parent share: whether it may swap, whether it rests, and how
 * many swaps it has made. */
static struct shared { long go, resting, swaps; } *shared;

long probe_swaps(void) { return __atomic_load_n(&shared->swaps, __ATOMIC_SEQ_CST); }

/* Another process that swaps `one` and `two` as fast as it goes while it may, until its
 * parent is gone or it is killed. It begins at rest. */
long probe_swap_start(const char *one, const char *two) {
    if (!below_root(one) || !below_root(two)) return -1;
    shared = mmap(NULL, sizeof *shared, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANON, -1, 0);
    if (shared == MAP_FAILED) return -1;
    pid_t parent = getpid();
    pid_t swapper = fork();
    if (swapper != 0) return swapper;
    for (;;) {
        if (getppid() != parent) _exit(0);
        if (!__atomic_load_n(&shared->go, __ATOMIC_SEQ_CST)) {
            __atomic_store_n(&shared->resting, 1, __ATOMIC_SEQ_CST);
            sched_yield();
            continue;
        }
#ifdef __APPLE__
        int r = renamex_np(one, two, RENAME_SWAP);
#else
        int r = renameat2(AT_FDCWD, one, AT_FDCWD, two, RENAME_EXCHANGE);
#endif
        if (r == 0) __atomic_add_fetch(&shared->swaps, 1, __ATOMIC_SEQ_CST);
    }
}

/* Waits for `word` to differ from `was`, ten seconds at most: 0 when it does. */
static long wait_change(long *word, long was) {
    time_t end = time(NULL) + 10;
    while (__atomic_load_n(word, __ATOMIC_SEQ_CST) == was) {
        if (time(NULL) > end) return -1;
        sched_yield();
    }
    return 0;
}

/* Makes the swapper rest, and returns once no swap is under way: 0, or -1 when it does not. */
long probe_swap_rest(void) {
    __atomic_store_n(&shared->resting, 0, __ATOMIC_SEQ_CST);
    __atomic_store_n(&shared->go, 0, __ATOMIC_SEQ_CST);
    return wait_change(&shared->resting, 0);
}

/* Waits for one more swap: 0, or -1 when none comes, as when one of the two is gone. */
long probe_swap_next(void) { return wait_change(&shared->swaps, probe_swaps()); }

/* Lets the swapper go, and returns once it has made a swap: 0, or -1 when it makes none. */
long probe_swap_go(void) {
    long was = probe_swaps();
    __atomic_store_n(&shared->go, 1, __ATOMIC_SEQ_CST);
    return wait_change(&shared->swaps, was);
}

/* Another process that makes files `n0`, `n1`, ... in `dir` as fast as it goes. */
long probe_adder_start(const char *dir) {
    if (!below_root(dir)) return -1;
    pid_t parent = getpid();
    pid_t adder = fork();
    if (adder != 0) return adder;
    for (long i = 0;; i++) {
        if (getppid() != parent) _exit(0);
        char path[1100];
        snprintf(path, sizeof path, "%s/n%ld", dir, i);
        int fd = open(path, O_CREAT | O_WRONLY, 0600);
        if (fd >= 0) close(fd);
    }
}

long probe_stop(long pid) {
    probe_signal_child(pid, SIGKILL);
    waitpid((pid_t)pid, NULL, 0);
    return 0;
}
