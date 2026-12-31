/* The C half of runtime_seams_directory_swap.saw: empties a tree while another
 * process swaps one of its directories for a link that leads outside it, once
 * by paths and once by names in held directories through the runtime's seams,
 * and counts the rounds in which a file outside was lost. Then a tree deeper
 * than a path may be long, taken apart with few descriptors. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <signal.h>
#include "probe_signal.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

long __saw_rt_fs_directory_open(long directory, const char *path, long follow);
void *__saw_rt_fs_directory_entries(long fd, long *status_out);
void *__saw_rt_fs_readdir(void *dir, long *status_out);
const char *__saw_rt_fs_dirent_name(const void *entry);
long __saw_rt_fs_dirent_kind(const void *entry);
long __saw_rt_fs_remove_at(long directory, const char *path, long what);
long __saw_rt_fs_mkdir_at(long directory, const char *path, long mode);
long __saw_rt_fs_closedir(void *dir);
long __saw_rt_descriptor_close(long fd);
long __saw_rt_descriptor_status(long fd, int64_t *out, long count);

#define FILES 2

static char root[512];

static const char *at(const char *name) {
    static char path[1024];
    snprintf(path, sizeof path, "%s/%s", root, name);
    return path;
}

static void fill(const char *directory) {
    char path[1100];
    for (int i = 0; i < FILES; i++) {
        snprintf(path, sizeof path, "%s/f%d", directory, i);
        int fd = open(path, O_CREAT | O_WRONLY, 0600);
        if (fd >= 0) close(fd);
    }
}

static int count(const char *directory) {
    int n = 0;
    DIR *d = opendir(directory);
    if (d == NULL) return -1;
    for (struct dirent *e; (e = readdir(d));) n += e->d_name[0] == 'f';
    closedir(d);
    return n;
}

/* As a program with paths alone does it: look, then list, then remove. */
static void by_paths(const char *path) {
    struct stat st;
    if (lstat(path, &st) != 0 || !S_ISDIR(st.st_mode)) return;
    DIR *d = opendir(path);
    if (d == NULL) return;
    for (struct dirent *e; (e = readdir(d));) {
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
        char inner[2048];
        snprintf(inner, sizeof inner, "%s/%s", path, e->d_name);
        if (e->d_type == DT_DIR) by_paths(inner); else if (e->d_type == DT_REG) unlink(inner);
    }
    closedir(d);
}

/* The same with each name looked up in the directory held open, through the
 * seams, following no link. */
static void by_names(long parent, const char *name) {
    long fd = __saw_rt_fs_directory_open(parent, name, 0);
    if (fd < 0) return;
    long status;
    void *stream = __saw_rt_fs_directory_entries(fd, &status);
    if (stream == NULL) { __saw_rt_descriptor_close(fd); return; }
    for (void *e; (e = __saw_rt_fs_readdir(stream, &status));) {
        const char *entry = __saw_rt_fs_dirent_name(e);
        if (!strcmp(entry, ".") || !strcmp(entry, "..")) continue;
        long kind = __saw_rt_fs_dirent_kind(e);
        char copy[256];
        snprintf(copy, sizeof copy, "%s", entry);
        if (kind == 1) by_names(fd, copy);
        else if (kind == 0) __saw_rt_fs_remove_at(fd, copy, 0);
    }
    __saw_rt_fs_closedir(stream);
    __saw_rt_descriptor_close(fd);
}

/* Ends with the process that started it, so a walk that is killed leaves no
 * swapper spinning. */
static void swap_for_ever(pid_t parent) {
    char one[1100], two[1100];
    snprintf(one, sizeof one, "%s/tree/b", root);
    snprintf(two, sizeof two, "%s/other", root);
    for (;;) {
        if (getppid() != parent) _exit(0);
#ifdef __APPLE__
        renamex_np(one, two, RENAME_SWAP);
#else
        renameat2(AT_FDCWD, one, AT_FDCWD, two, RENAME_EXCHANGE);
#endif
    }
}

/* A tree `tree/b`, a directory `outside`, and a link `other` to it. */
long probe_swap_setup(const char *where) {
    snprintf(root, sizeof root, "%s", where);
    char path[1100], target[1200];
    if (mkdir(root, 0700) != 0) return -1;
    snprintf(path, sizeof path, "%s/tree", root);
    if (mkdir(path, 0700) != 0) return -2;
    snprintf(path, sizeof path, "%s/tree/b", root);
    if (mkdir(path, 0700) != 0) return -3;
    snprintf(path, sizeof path, "%s/outside", root);
    if (mkdir(path, 0700) != 0) return -4;
    snprintf(target, sizeof target, "%s/outside", root);
    snprintf(path, sizeof path, "%s/other", root);
    if (symlink(target, path) != 0) return -5;
    snprintf(path, sizeof path, "%s/tree/b", root);
    fill(path);
    return 0;
}

/* Rounds, of `rounds`, in which a file outside the tree was lost. */
long probe_swap_attack(long by_name, long rounds) {
    pid_t swapper = fork();
    if (swapper < 0) return -1;
    if (swapper == 0) swap_for_ever(getppid());
    char outside[1100], b[1100], tree[1100];
    snprintf(outside, sizeof outside, "%s/outside", root);
    snprintf(b, sizeof b, "%s/tree/b", root);
    snprintf(tree, sizeof tree, "%s/tree", root);
    long lost = 0;
    /* The walk by paths is the control: it goes on, up to ten times as many
     * rounds, until it has lost a file, since a host that swaps rarely gives
     * it no chance in a few thousand. */
    long most = by_name ? rounds : 10 * rounds;
    for (long i = 0; i < most && (by_name || i < rounds || lost == 0); i++) {
        fill(outside);
        if (by_name) by_names(-1, tree); else by_paths(tree);
        lost += count(outside) < FILES;
        fill(b);
    }
    probe_signal_child(swapper, SIGKILL);
    waitpid(swapper, NULL, 0);
    return lost;
}

/* A chain of `depth` directories made and taken apart by names, with
 * `descriptors` more descriptors allowed than the process has open (a translator
 * the program runs under may hold some), each step up by `..` checked against the
 * device and number noted on the way down. Answers how many were removed, or a
 * negative number for what went wrong; `-100` is a parent that moved away. */
long probe_deep(long depth, long descriptors) {
    static struct { int64_t device, inode; } above[4096];
    char path[1100];
    snprintf(path, sizeof path, "%s/deep", root);
    if (mkdir(path, 0700) != 0 || depth >= 4096) return -1;
    long at = __saw_rt_fs_directory_open(-1, path, 0);
    if (at < 0) return -2;
    for (long i = 0; i < depth; i++) {
        if (__saw_rt_fs_mkdir_at(at, "d", 0700) != 0) return -3;
        long next = __saw_rt_fs_directory_open(at, "d", 0);
        if (next < 0) return -4;
        __saw_rt_descriptor_close(at);
        at = next;
    }
    __saw_rt_descriptor_close(at);

    struct rlimit before, few;
    getrlimit(RLIMIT_NOFILE, &before);
    few = before;
    int taken[64], highest = -1;
    if (descriptors > 64) return -7;
    for (long i = 0; i < descriptors; i++) {
        taken[i] = open("/", O_RDONLY | O_CLOEXEC);
        if (taken[i] > highest) highest = taken[i];
    }
    for (long i = 0; i < descriptors; i++) close(taken[i]);
    few.rlim_cur = (rlim_t)highest + 1;
    if (setrlimit(RLIMIT_NOFILE, &few) != 0) return -5;
    long result = 0;
    at = __saw_rt_fs_directory_open(-1, path, 0);
    long down = 0;
    int64_t words[19];
    for (;;) {
        if (at < 0 || __saw_rt_descriptor_status(at, words, 19) != 19) { result = -6; break; }
        above[down].device = words[6];
        above[down].inode = words[7];
        long next = __saw_rt_fs_directory_open(at, "d", 0);
        if (next < 0) break;
        __saw_rt_descriptor_close(at);
        at = next;
        down++;
    }
    long removed = 0;
    while (result == 0 && down > 0) {
        long up = __saw_rt_fs_directory_open(at, "..", 0);
        if (up < 0 || __saw_rt_descriptor_status(up, words, 19) != 19) { result = -7; break; }
        down--;
        if (words[6] != above[down].device || words[7] != above[down].inode) { result = -100; break; }
        __saw_rt_descriptor_close(at);
        at = up;
        if (__saw_rt_fs_remove_at(at, "d", 1) != 0) { result = -8; break; }
        removed++;
    }
    if (at >= 0) __saw_rt_descriptor_close(at);
    setrlimit(RLIMIT_NOFILE, &before);
    rmdir(path);
    return result != 0 ? result : removed;
}

long probe_swap_teardown(void) {
    char command[1200];
    snprintf(command, sizeof command, "chmod -R u+rwx '%s' 2>/dev/null; rm -rf '%s'", root, root);
    return system(command);
}

/* The depth the probe asks for, or `fallback` when SAW_PROBE_DEPTH says none. */
long probe_depth(long fallback) {
    const char *asked = getenv("SAW_PROBE_DEPTH");
    return asked != NULL ? atol(asked) : fallback;
}
