/* The C half of runtime_seams_file_attributes.saw: the twin, which asks the
 * system itself what may be done with a file and what it records afterwards,
 * and the files the probe works on. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

#define AT_AT(directory) ((directory) < 0 ? AT_FDCWD : (int)(directory))

static char joined[1024];
static const char *under(const char *dir, const char *name) {
    snprintf(joined, sizeof joined, "%s/%s", dir, name);
    return joined;
}

/* A file `f` of mode 0644, a file `g` of mode 0, a directory `sub`, a link `l`
 * to `f` and a link `d` that leads nowhere. */
long probe_make_scratch(const char *dir) {
    if (mkdir(dir, 0755) != 0 && errno != EEXIST) return -1;
    close(open(under(dir, "f"), O_CREAT | O_WRONLY | O_TRUNC, 0644));
    chmod(under(dir, "f"), 0644);
    close(open(under(dir, "g"), O_CREAT | O_WRONLY | O_TRUNC, 0644));
    chmod(under(dir, "g"), 0);
    if (mkdir(under(dir, "sub"), 0755) != 0) return -2;
    if (symlink("f", under(dir, "l")) != 0) return -3;
    if (symlink("nowhere", under(dir, "d")) != 0) return -4;
    return 0;
}

long probe_remove_scratch(const char *dir) {
    unlink(under(dir, "f"));
    unlink(under(dir, "g"));
    unlink(under(dir, "l"));
    unlink(under(dir, "d"));
    rmdir(under(dir, "sub"));
    return rmdir(dir);
}

/* What the system says of using `path` so (1 execute, 2 write, 4 read, 0 only
 * whether it is there), as the tag the runtime's table gives each errno. */
long probe_access_tag(long directory, const char *path, long wanted, long follow) {
    int mode = wanted == 0 ? F_OK : ((wanted & 1) ? X_OK : 0) | ((wanted & 2) ? W_OK : 0) | ((wanted & 4) ? R_OK : 0);
    if (faccessat(AT_AT(directory), path, mode, AT_EACCESS | (follow ? 0 : AT_SYMLINK_NOFOLLOW)) == 0) return 0;
    switch (errno) {
    case EACCES: case EPERM: return -11;
    case EROFS: return -30;
    case ENOENT: return -10;
    case ENOTDIR: return -27;
    default: return -16;
    }
}

long probe_mode_of(long directory, const char *path, long follow) {
    struct stat st;
    if (fstatat(AT_AT(directory), path, &st, follow ? 0 : AT_SYMLINK_NOFOLLOW) != 0) return -1;
    return st.st_mode & 07777;
}

/* Whether the system changes a link's own mode: setting it to what it has. */
long probe_link_mode_supported(long directory, const char *path) {
    long mode = probe_mode_of(directory, path, 0);
    return fchmodat(AT_AT(directory), path, (mode_t)mode, AT_SYMLINK_NOFOLLOW) == 0;
}

/* The access (which 0) or modification (1) time of `path`: seconds (part 0) or
 * nanoseconds (part 1). */
long probe_time_of(long directory, const char *path, long follow, long which, long part) {
    struct stat st;
    if (fstatat(AT_AT(directory), path, &st, follow ? 0 : AT_SYMLINK_NOFOLLOW) != 0) return -1;
#ifdef __APPLE__
    struct timespec t = which ? st.st_mtimespec : st.st_atimespec;
#else
    struct timespec t = which ? st.st_mtim : st.st_atim;
#endif
    return part ? t.tv_nsec : t.tv_sec;
}

long probe_now_seconds(void) {
    return (long)time(NULL);
}

long probe_owner_of(long directory, const char *path, long follow, long group) {
    struct stat st;
    if (fstatat(AT_AT(directory), path, &st, follow ? 0 : AT_SYMLINK_NOFOLLOW) != 0) return -1;
    return group ? st.st_gid : st.st_uid;
}

long probe_my_user(void) { return geteuid(); }
long probe_my_group(void) { return getegid(); }

static int64_t buffer[64];
int64_t *probe_buffer(void) {
    for (int k = 0; k < 64; k++) buffer[k] = -77;
    return buffer;
}
