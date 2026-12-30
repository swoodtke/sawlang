/* The C half of runtime_seams_file_extended_attributes.saw: the twin, which asks
 * the system itself what a file's extended attributes hold, the files the probe
 * makes them on, and the thread that changes one value as fast as it can. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/xattr.h>
#include <unistd.h>

#ifdef __APPLE__
#define NO_ATTRIBUTE ENOATTR
static ssize_t get(int fd, const char *p, const char *n, void *v, size_t s, long f) {
    return p ? getxattr(p, n, v, s, 0, f ? 0 : XATTR_NOFOLLOW) : fgetxattr(fd, n, v, s, 0, 0);
}
static int put(int fd, const char *p, const char *n, const void *v, size_t s, long f) {
    return p ? setxattr(p, n, v, s, 0, f ? 0 : XATTR_NOFOLLOW) : fsetxattr(fd, n, v, s, 0, 0);
}
static ssize_t list(int fd, const char *p, char *b, size_t s, long f) {
    return p ? listxattr(p, b, s, f ? 0 : XATTR_NOFOLLOW) : flistxattr(fd, b, s, 0);
}
static int take(int fd, const char *p, const char *n, long f) {
    return p ? removexattr(p, n, f ? 0 : XATTR_NOFOLLOW) : fremovexattr(fd, n, 0);
}
long probe_is_apple(void) { return 1; }
#else
#define NO_ATTRIBUTE ENODATA
static ssize_t get(int fd, const char *p, const char *n, void *v, size_t s, long f) {
    return !p ? fgetxattr(fd, n, v, s) : f ? getxattr(p, n, v, s) : lgetxattr(p, n, v, s);
}
static int put(int fd, const char *p, const char *n, const void *v, size_t s, long f) {
    return !p ? fsetxattr(fd, n, v, s, 0) : f ? setxattr(p, n, v, s, 0) : lsetxattr(p, n, v, s, 0);
}
static ssize_t list(int fd, const char *p, char *b, size_t s, long f) {
    return !p ? flistxattr(fd, b, s) : f ? listxattr(p, b, s) : llistxattr(p, b, s);
}
static int take(int fd, const char *p, const char *n, long f) {
    return !p ? fremovexattr(fd, n) : f ? removexattr(p, n) : lremovexattr(p, n);
}
long probe_is_apple(void) { return 0; }
#endif

static char joined[1024];
static const char *under(const char *dir, const char *name) {
    snprintf(joined, sizeof joined, "%s/%s", dir, name);
    return joined;
}

/* A file `f` of 3 bytes, a link `l` to it, a file `ro` of mode 0444 and a pipe `fifo`. */
long probe_make_scratch(const char *dir) {
    if (mkdir(dir, 0755) != 0 && errno != EEXIST) return -1;
    int fd = open(under(dir, "f"), O_CREAT | O_WRONLY | O_TRUNC, 0644);
    if (fd < 0 || write(fd, "abc", 3) != 3) return -2;
    close(fd);
    if (symlink("f", under(dir, "l")) != 0) return -3;
    fd = open(under(dir, "ro"), O_CREAT | O_WRONLY | O_TRUNC, 0444);
    if (fd < 0) return -4;
    close(fd);
    if (mkfifo(under(dir, "fifo"), 0644) != 0) return -5;
    return 0;
}

long probe_remove_scratch(const char *dir) {
    static const char *names[] = {"f", "l", "ro", "fifo"};
    for (unsigned k = 0; k < sizeof names / sizeof names[0]; k++) unlink(under(dir, names[k]));
    return rmdir(dir);
}

/* A descriptor of the file for reading and writing, or -1. */
long probe_open(const char *path) {
    int fd = open(path, O_RDWR | O_CLOEXEC);
    return fd >= 0 ? fd : open(path, O_RDONLY | O_CLOEXEC);
}

long probe_close(long fd) {
    return close((int)fd);
}

/* What the system answers, as the size or the negated errno. */
long probe_system_get(long fd, const char *path, const char *name, long follow, char *buffer, long count) {
    ssize_t got = get((int)fd, path, name, count ? buffer : NULL, (size_t)count, follow);
    return got < 0 ? -errno : (long)got;
}

long probe_system_set(long fd, const char *path, const char *name, long follow, const char *bytes, long count) {
    return put((int)fd, path, name, count ? bytes : "", (size_t)count, follow) == 0 ? 0 : -errno;
}

long probe_system_take(long fd, const char *path, const char *name, long follow) {
    return take((int)fd, path, name, follow) == 0 ? 0 : -errno;
}

/* The number of names the system lists, or the negated errno. */
long probe_system_count(long fd, const char *path, long follow) {
    static char names[65536];
    ssize_t got = list((int)fd, path, names, sizeof names, follow);
    if (got < 0) return -errno;
    long count = 0;
    for (ssize_t k = 0; k < got; k++) if (names[k] == 0) count++;
    return count;
}

/* 1 when the system lists `name`. */
long probe_system_has(long fd, const char *path, const char *name, long follow) {
    static char names[65536];
    ssize_t got = list((int)fd, path, names, sizeof names, follow);
    for (ssize_t k = 0; k < got; k += (ssize_t)strlen(names + k) + 1)
        if (strcmp(names + k, name) == 0) return 1;
    return 0;
}

/* The tag the design's table gives a system code, 256 added when it is the attribute that is missing. */
long probe_expected_tag(long code) {
    if (code == NO_ATTRIBUTE) return 266;
    if (code == EPERM || code == EACCES) return 11;
    if (code == ENOTSUP || code == EOPNOTSUPP) return 25;
    if (code == ENOSPC || code == EDQUOT) return 31;
    if (code == E2BIG) return 32;
    if (code == ERANGE || code == EINVAL || code == ENAMETOOLONG) return 14;
    if (code == EBADF) return 22;
    return 16;
}

/* `length` bytes of the letter number `letter`, cycling a to z. */
const char *probe_value(long length, long letter) {
    static char value[70000];
    memset(value, 'a' + letter % 26, (size_t)length);
    return value;
}

char *probe_buffer(void) {
    static char buffer[70000];
    return buffer;
}

/* The one letter every byte of `buffer` is, or -1. */
long probe_letter_of(const char *buffer, long count) {
    if (count < 1) return -1;
    for (long k = 1; k < count; k++) if (buffer[k] != buffer[0]) return -1;
    return buffer[0];
}

long probe_same_bytes(const char *first, const char *second, long count) {
    return memcmp(first, second, (size_t)count) == 0;
}

/* The number of names in a block of NUL-ended names ended by a second NUL. */
long probe_names_in(const char *block) {
    long count = 0;
    while (*block != 0) {
        block += strlen(block) + 1;
        count++;
    }
    return count;
}

/* 1 when the block holds `name`. */
long probe_names_hold(const char *block, const char *name) {
    while (*block != 0) {
        if (strcmp(block, name) == 0) return 1;
        block += strlen(block) + 1;
    }
    return 0;
}

/* A name that is not UTF-8 beside what Linux takes: "user.caf" and the byte 0xE9. */
const char *probe_name_not_utf8(void) {
    return "user.caf\xe9";
}

/* A file on a file system that keeps no attributes, or NULL where there is none to name. */
const char *probe_tmpfs_file(void) {
#ifdef __linux__
    static char path[128];
    snprintf(path, sizeof path, "/dev/shm/saw_attributes_%d", (int)getpid());
    int fd = open(path, O_CREAT | O_WRONLY | O_TRUNC, 0644);
    if (fd < 0) return NULL;
    close(fd);
    return path;
#else
    return NULL;
#endif
}

void probe_tmpfs_remove(const char *path) {
    unlink(path);
}

/* A name of `length` letters after the prefix `user.`. */
const char *probe_long_name(long length) {
    static char name[6000];
    memcpy(name, "user.", 5);
    memset(name + 5, 'n', (size_t)length);
    name[5 + length] = 0;
    return name;
}

/* ---- the thread that makes a value longer and shorter ---- */

static pthread_t racer;
static atomic_int racing;
static atomic_long rounds;
static char race_path[1024];
static char race_name[64];

static void *race(void *unused) {
    (void)unused;
    static char value[4000];
    long k = 0;
    while (atomic_load(&racing)) {
        /* A length from 300 to 3,000 and a letter of its own, so two writes never look alike. */
        long length = 300 + (k * 977) % 2700;
        memset(value, 'a' + k % 26, (size_t)length);
        put(-1, race_path, race_name, value, (size_t)length, 1);
        atomic_fetch_add(&rounds, 1);
        k++;
    }
    return NULL;
}

long probe_race_start(const char *path, const char *name) {
    snprintf(race_path, sizeof race_path, "%s", path);
    snprintf(race_name, sizeof race_name, "%s", name);
    atomic_store(&racing, 1);
    atomic_store(&rounds, 0);
    return pthread_create(&racer, NULL, race, NULL);
}

/* Ends the thread and says how many values it wrote. */
long probe_race_stop(void) {
    atomic_store(&racing, 0);
    pthread_join(racer, NULL);
    return atomic_load(&rounds);
}

/* The resource fork on a Mac, which a write goes over and does not replace, and
 * an attribute of its own elsewhere. */
const char *probe_fork_name(void) {
#ifdef __APPLE__
    return XATTR_RESOURCEFORK_NAME;
#else
    return "user.fork";
#endif
}

/* How many values the thread has written so far. */
long probe_race_rounds(void) {
    return atomic_load(&rounds);
}
