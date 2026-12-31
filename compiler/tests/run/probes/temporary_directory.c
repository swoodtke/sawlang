/* The C half of temporary_directory.saw: the creation mask, a stand-in for the C library's mkdir
 * that answers "taken" a number of times, a TMPDIR that is not text, and stand-ins for mkdir and
 * unlinkat that swap a directory at one moment. What they move lies below the probe's own directory,
 * by the paths the probe gives them. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static long taken_left = 0;
static long mkdir_calls = 0;

enum { AFTER_MKDIR_FULL = 1, AFTER_MKDIR_LINK, BEFORE_LAST_RMDIR, DURING_THE_WALK, KEEPS_NO_MODE };
static long moment = 0;
static char other[1024], aside[1024];

/* The next `count` calls of mkdir answer EEXIST and make nothing; a negative count answers it for
 * ever. 0 puts the real call back. */
void probe_take_names(long count) {
    taken_left = count;
    mkdir_calls = 0;
}

long probe_mkdir_calls(void) {
    return mkdir_calls;
}

/* The stand-in. Only the runtime's creation of a directory by its path comes here. */
int mkdir(const char *path, mode_t mode) {
    mkdir_calls += 1;
    if (taken_left != 0) {
        if (taken_left > 0) taken_left -= 1;
        errno = EEXIST;
        return -1;
    }
    int rc = mkdirat(AT_FDCWD, path, mode);
    /* A place that keeps no permissions shows every directory so. */
    if (rc == 0 && moment == KEEPS_NO_MODE) chmod(path, 0777);
    if (rc == 0 && (moment == AFTER_MKDIR_FULL || moment == AFTER_MKDIR_LINK)) {
        int which = moment;
        moment = 0;
        if (rename(path, aside) != 0) perror("swap, aside");
        if (which == AFTER_MKDIR_FULL && rename(other, path) != 0) perror("swap, a full directory");
        if (which == AFTER_MKDIR_LINK && symlink(other, path) != 0) perror("swap, a link");
    }
    return rc;
}

/* Stands before the runtime's removals by an open directory. */
int unlinkat(int at, const char *name, int flags) {
    int (*real)(int, const char *, int) = (int (*)(int, const char *, int))dlsym(RTLD_NEXT, "unlinkat");
    const char *last = strrchr(other, '/');
    if (moment == BEFORE_LAST_RMDIR && (flags & AT_REMOVEDIR) && last != NULL && strcmp(last + 1, name) == 0) {
        moment = 0;
        if (rename(other, aside) != 0 || mkdirat(AT_FDCWD, other, 0755) != 0) perror("swap, before the last step");
        char mine[1100];
        snprintf(mine, sizeof mine, "%s/mine", other);
        int fd = open(mine, O_CREAT | O_WRONLY, 0644);
        if (fd < 0) perror("swap, a file in it"); else close(fd);
    } else if (moment == DURING_THE_WALK && !(flags & AT_REMOVEDIR)) {
        moment = 0;
        if (rename(other, aside) != 0) perror("swap, during the walk");
    }
    return real(at, name, flags);
}

void probe_swap(long which, const char *other_path, const char *aside_path) {
    snprintf(other, sizeof other, "%s", other_path);
    snprintf(aside, sizeof aside, "%s", aside_path);
    moment = which;
}

/* Whether the armed moment came. */
long probe_swap_done(void) { return moment == 0; }

long probe_umask(long mask) {
    return (long)umask((mode_t)mask);
}

long probe_is_root(void) {
    return geteuid() == 0;
}

/* Makes TMPDIR a name that is not UTF-8. */
long probe_set_tmpdir_not_text(void) {
    return setenv("TMPDIR", "/tmp/\xff\xfe", 1);
}
