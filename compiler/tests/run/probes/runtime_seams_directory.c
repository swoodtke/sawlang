/* The C half of runtime_seams_directory.saw: the files the probe works on and
 * the twin's own reading of them. */
#define _GNU_SOURCE
#include <dirent.h>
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

/* `dir` holds a file `f` of 5 bytes, a directory `sub` with a file `x`, a
 * directory `other` and one `empty`, links `lf` to `f`, `ld` to `sub` and
 * `dangling` to `nowhere`, a directory `d311` that may be searched and written
 * and not read, holding `victim`, an empty directory `locked` nobody may open,
 * and a directory `readable` that may be read and not searched. */
long probe_make_tree(const char *dir) {
    if (mkdir(dir, 0755) != 0 && errno != EEXIST) return -1;
    int fd = open(under(dir, "f"), O_CREAT | O_WRONLY | O_TRUNC, 0644);
    if (fd < 0 || write(fd, "hello", 5) != 5) return -2;
    close(fd);
    if (mkdir(under(dir, "sub"), 0755) != 0) return -3;
    close(open(under(dir, "sub/x"), O_CREAT | O_WRONLY, 0644));
    if (mkdir(under(dir, "other"), 0755) != 0 || mkdir(under(dir, "empty"), 0755) != 0) return -4;
    if (mkfifo(under(dir, "fifo"), 0644) != 0) return -9;
    if (symlink("f", under(dir, "lf")) != 0 || symlink("sub", under(dir, "ld")) != 0
        || symlink("nowhere", under(dir, "dangling")) != 0) return -5;
    if (mkdir(under(dir, "d311"), 0755) != 0) return -6;
    close(open(under(dir, "d311/victim"), O_CREAT | O_WRONLY, 0644));
    chmod(under(dir, "d311"), 0311);
    if (mkdir(under(dir, "locked"), 0755) != 0) return -7;
    chmod(under(dir, "locked"), 0);
    if (mkdir(under(dir, "readable"), 0755) != 0) return -8;
    close(open(under(dir, "readable/y"), O_CREAT | O_WRONLY, 0644));
    chmod(under(dir, "readable"), 0444);
    return 0;
}

long probe_remove_tree(const char *dir) {
    char command[1200];
    snprintf(command, sizeof command, "chmod -R u+rwx '%s' 2>/dev/null; rm -rf '%s'", dir, dir);
    return system(command);
}

/* 1 when the two descriptors are one file. */
long probe_same_descriptor(long first, long second) {
    struct stat a, b;
    if (fstat((int)first, &a) != 0 || fstat((int)second, &b) != 0) return 0;
    return a.st_dev == b.st_dev && a.st_ino == b.st_ino;
}

/* 1 when `name` in `directory` is there, a link itself counting. */
long probe_exists(long directory, const char *name) {
    struct stat st;
    return fstatat(AT_AT(directory), name, &st, AT_SYMLINK_NOFOLLOW) == 0;
}

long probe_size_at(long directory, const char *name) {
    struct stat st;
    return fstatat(AT_AT(directory), name, &st, 0) == 0 ? (long)st.st_size : -1;
}

long probe_mode_at(long directory, const char *name) {
    struct stat st;
    return fstatat(AT_AT(directory), name, &st, AT_SYMLINK_NOFOLLOW) == 0 ? (long)(st.st_mode & 07777) : -1;
}

long probe_is_link_at(long directory, const char *name) {
    struct stat st;
    return fstatat(AT_AT(directory), name, &st, AT_SYMLINK_NOFOLLOW) == 0 && S_ISLNK(st.st_mode);
}

long probe_is_directory_at(long directory, const char *name) {
    struct stat st;
    return fstatat(AT_AT(directory), name, &st, AT_SYMLINK_NOFOLLOW) == 0 && S_ISDIR(st.st_mode);
}

/* An entry as a directory stream would give it, with the given `d_type`. */
const void *probe_fake_entry(long type) {
    static struct dirent entry;
    memset(&entry, 0, sizeof entry);
    strcpy(entry.d_name, "fake");
    entry.d_type = (unsigned char)type;
    return &entry;
}

long probe_type_regular(void) { return DT_REG; }
long probe_type_directory(void) { return DT_DIR; }
long probe_type_link(void) { return DT_LNK; }
long probe_type_pipe(void) { return DT_FIFO; }
long probe_type_socket(void) { return DT_SOCK; }
long probe_type_character(void) { return DT_CHR; }
long probe_type_block(void) { return DT_BLK; }
long probe_type_unknown(void) { return DT_UNKNOWN; }

/* 1 when the descriptor closes on an exec, and when the stream's does. */
long probe_closes_on_exec(long fd) {
    int flags = fcntl((int)fd, F_GETFD);
    return flags >= 0 && (flags & FD_CLOEXEC) != 0;
}

long probe_stream_closes_on_exec(void *stream) {
    return probe_closes_on_exec(dirfd((DIR *)stream));
}

long probe_is_superuser(void) { return geteuid() == 0; }

/* A buffer of words the seams may fill or read. */
int64_t *probe_words(void) {
    static int64_t words[64];
    memset(words, 0, sizeof words);
    return words;
}
