/* The C half of file_making_and_setting.saw: the twin, which makes and sets
 * files with the system's own calls and reads them back, and the fixtures
 * and races around it. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

long probe_make_directory(const char *dir) {
    return mkdir(dir, 0755);
}

/* Removes `path` and what is under it, links as themselves. */
static void remove_tree(const char *path) {
    struct stat st;
    if (lstat(path, &st) != 0) return;
    if (S_ISDIR(st.st_mode)) {
        chmod(path, 0700);
        DIR *d = opendir(path);
        if (d != NULL) {
            struct dirent *e;
            while ((e = readdir(d)) != NULL) {
                if (strcmp(e->d_name, ".") == 0 || strcmp(e->d_name, "..") == 0) continue;
                char child[2048];
                snprintf(child, sizeof child, "%s/%s", path, e->d_name);
                remove_tree(child);
            }
            closedir(d);
        }
        rmdir(path);
    } else {
        unlink(path);
    }
}

long probe_remove_tree(const char *dir) {
    remove_tree(dir);
    struct stat st;
    return lstat(dir, &st) == 0 ? -1 : 0;
}

long probe_umask(long mask) {
    return (long)umask((mode_t)mask);
}

/* The low twelve bits of the mode, or -1 when the system cannot say. */
long probe_mode_of(const char *path, long follow) {
    struct stat st;
    int rc = follow ? stat(path, &st) : lstat(path, &st);
    return rc == 0 ? (long)(st.st_mode & 07777) : -1;
}

/* 0, or the errno. */
long probe_create(const char *path, long mode) {
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, (mode_t)mode);
    if (fd < 0) return errno;
    close(fd);
    return 0;
}

long probe_create_new(const char *path, long mode) {
    int fd = open(path, O_WRONLY | O_CREAT | O_EXCL, (mode_t)mode);
    if (fd < 0) return errno;
    close(fd);
    return 0;
}

long probe_mkdir(const char *path, long mode) {
    return mkdir(path, (mode_t)mode) == 0 ? 0 : errno;
}

long probe_write_text(const char *path, const char *text) {
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0) return errno;
    long n = (long)write(fd, text, strlen(text));
    close(fd);
    return n;
}

/* The bytes of the file, as text, or "?" when it cannot be read. */
const char *probe_read_text(const char *path) {
    static char buffer[256];
    int fd = open(path, O_RDONLY);
    if (fd < 0) return "?";
    ssize_t n = read(fd, buffer, sizeof buffer - 1);
    close(fd);
    if (n < 0) return "?";
    buffer[n] = 0;
    return buffer;
}

long probe_size_of(const char *path) {
    struct stat st;
    return stat(path, &st) == 0 ? (long)st.st_size : -1;
}

/* Which: 0 access seconds, 1 access nanoseconds, 2 modification seconds, 3
 * modification nanoseconds; -999999 when the system cannot say. */
long probe_time(const char *path, long follow, long which) {
    struct stat st;
    int rc = follow ? stat(path, &st) : lstat(path, &st);
    if (rc != 0) return -999999;
#ifdef __APPLE__
    struct timespec a = st.st_atimespec, m = st.st_mtimespec;
#else
    struct timespec a = st.st_atim, m = st.st_mtim;
#endif
    switch (which) {
    case 0: return (long)a.tv_sec;
    case 1: return a.tv_nsec;
    case 2: return (long)m.tv_sec;
    default: return m.tv_nsec;
    }
}

long probe_set_times(const char *path, long follow, long access_seconds, long access_nanoseconds,
                     long modify_seconds, long modify_nanoseconds) {
    struct timespec t[2] = {{access_seconds, access_nanoseconds}, {modify_seconds, modify_nanoseconds}};
    return utimensat(AT_FDCWD, path, t, follow ? 0 : AT_SYMLINK_NOFOLLOW) == 0 ? 0 : errno;
}

long probe_inode(const char *path, long follow) {
    struct stat st;
    int rc = follow ? stat(path, &st) : lstat(path, &st);
    return rc == 0 ? (long)st.st_ino : -1;
}

long probe_links(const char *path) {
    struct stat st;
    return lstat(path, &st) == 0 ? (long)st.st_nlink : -1;
}

long probe_owner(const char *path, long follow) {
    struct stat st;
    int rc = follow ? stat(path, &st) : lstat(path, &st);
    return rc == 0 ? (long)st.st_uid : -1;
}

long probe_group(const char *path, long follow) {
    struct stat st;
    int rc = follow ? stat(path, &st) : lstat(path, &st);
    return rc == 0 ? (long)st.st_gid : -1;
}

long probe_euid(void) {
    return (long)geteuid();
}

long probe_egid(void) {
    return (long)getegid();
}

/* A group this user is in other than its effective group, or -1. */
long probe_other_group(void) {
    gid_t groups[256];
    int n = getgroups(256, groups);
    for (int k = 0; k < n; k++) {
        if (groups[k] != getegid()) return (long)groups[k];
    }
    return -1;
}

/* 0, or the errno. */
long probe_symlink(const char *target, const char *path) {
    return symlink(target, path) == 0 ? 0 : errno;
}

long probe_link_kind(const char *path) {
    struct stat st;
    if (lstat(path, &st) != 0) return -1;
    return S_ISLNK(st.st_mode) ? 1 : S_ISREG(st.st_mode) ? 0 : 2;
}

long probe_is_linux(void) {
#ifdef __linux__
    return 1;
#else
    return 0;
#endif
}

long probe_is_superuser(void) {
    return geteuid() == 0;
}

long probe_remove(const char *path) {
    return unlink(path);
}

/* ---- two threads, one name, by the system's own call ------------------ */
static const char *race_path;
static atomic_int race_ready, race_go, race_wins;

static void *racer(void *arg) {
    (void)arg;
    atomic_fetch_add(&race_ready, 1);
    while (!atomic_load(&race_go)) { }
    int fd = open(race_path, O_WRONLY | O_CREAT | O_EXCL, 0644);
    if (fd >= 0) {
        atomic_fetch_add(&race_wins, 1);
        close(fd);
    } else if (errno != EEXIST) {
        atomic_fetch_add(&race_wins, 100);
    }
    return NULL;
}

/* Rounds in which the two threads did not split one win and one EEXIST. */
long probe_race_for_a_name(const char *path, long rounds) {
    long bad = 0;
    race_path = path;
    for (long r = 0; r < rounds; r++) {
        unlink(path);
        atomic_store(&race_ready, 0);
        atomic_store(&race_go, 0);
        atomic_store(&race_wins, 0);
        pthread_t a, b;
        pthread_create(&a, NULL, racer, NULL);
        pthread_create(&b, NULL, racer, NULL);
        while (atomic_load(&race_ready) < 2) { }
        atomic_store(&race_go, 1);
        pthread_join(a, NULL);
        pthread_join(b, NULL);
        if (atomic_load(&race_wins) != 1) bad++;
    }
    unlink(path);
    return bad;
}

/* Byte `index` of the file, or -1 past its end or when it cannot be read. */
long probe_text_byte(const char *path, long index) {
    unsigned char byte;
    int fd = open(path, O_RDONLY);
    if (fd < 0) return -1;
    ssize_t n = pread(fd, &byte, 1, (off_t)index);
    close(fd);
    return n == 1 ? (long)byte : -1;
}
