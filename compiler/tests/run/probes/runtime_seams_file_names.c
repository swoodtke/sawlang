/* The C half of runtime_seams_file_names.saw: the twin, which asks the system
 * itself what a name holds, and the files the probe makes names for. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

#define AT_AT(directory) ((directory) < 0 ? AT_FDCWD : (int)(directory))

static char joined[1024];
static const char *under(const char *dir, const char *name) {
    snprintf(joined, sizeof joined, "%s/%s", dir, name);
    return joined;
}

/* A file `f` of 3 bytes, a directory `sub`, a link `l` to `f` and a link `d`
 * that leads nowhere. */
long probe_make_scratch(const char *dir) {
    if (mkdir(dir, 0755) != 0 && errno != EEXIST) return -1;
    int fd = open(under(dir, "f"), O_CREAT | O_WRONLY | O_TRUNC, 0644);
    if (fd < 0 || write(fd, "abc", 3) != 3) return -2;
    close(fd);
    if (mkdir(under(dir, "sub"), 0755) != 0) return -3;
    if (symlink("f", under(dir, "l")) != 0) return -4;
    if (symlink("nowhere", under(dir, "d")) != 0) return -5;
    return 0;
}

/* Removes every name in `dir` the probe may have made, then `dir`. */
long probe_remove_scratch(const char *dir) {
    static const char *names[] = {"f", "l", "d", "h1", "h2", "h3", "h4", "s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "t0", "t1", "t2", "t3", "t4", "t5", "t6", "t7"};
    for (unsigned k = 0; k < sizeof names / sizeof names[0]; k++) unlink(under(dir, names[k]));
    rmdir(under(dir, "sub"));
    return rmdir(dir);
}

/* 1 when `path` is a symbolic link itself. */
long probe_is_link(long directory, const char *path) {
    struct stat st;
    return fstatat(AT_AT(directory), path, &st, AT_SYMLINK_NOFOLLOW) == 0 && S_ISLNK(st.st_mode);
}

/* Whether `first` and `second`, followed, are one file. */
long probe_same_file(long directory, const char *first, const char *second) {
    struct stat a, b;
    if (fstatat(AT_AT(directory), first, &a, 0) != 0 || fstatat(AT_AT(directory), second, &b, 0) != 0) return 0;
    return a.st_dev == b.st_dev && a.st_ino == b.st_ino;
}

long probe_link_count(long directory, const char *path) {
    struct stat st;
    return fstatat(AT_AT(directory), path, &st, 0) == 0 ? (long)st.st_nlink : -1;
}

/* Whether the link at `path` holds exactly `text`, as the system reads it. */
long probe_link_holds(long directory, const char *path, const char *text) {
    char *buffer = malloc(8192);
    ssize_t n = readlinkat(AT_AT(directory), path, buffer, 8192);
    long same = n >= 0 && (size_t)n == strlen(text) && memcmp(buffer, text, (size_t)n) == 0;
    free(buffer);
    return same;
}

/* Whether the two C strings are equal. */
long probe_equal(const char *first, const char *second) {
    return strcmp(first, second) == 0;
}

/* A string of `length` letters, cycling a to z. */
const char *probe_text(long length) {
    static char text[6000];
    for (long k = 0; k < length; k++) text[k] = (char)('a' + k % 26);
    text[length] = 0;
    return text;
}

/* A name on another file system than `dir`, or NULL where there is none to
 * name. */
const char *probe_other_file_system(const char *dir) {
    struct stat here, there;
    if (stat(dir, &here) != 0 || stat("/dev/shm", &there) != 0) return NULL;
    return here.st_dev != there.st_dev ? "/dev/shm/saw_file_names_across" : NULL;
}

/* A name of 5,000 bytes. */
const char *probe_long_name(void) {
    static char name[5001];
    memset(name, 'a', 5000);
    name[5000] = 0;
    return name;
}
