/* What a process finds at a descriptor, for the probes of a child's
 * surroundings: `struct stat` and the `fcntl` numbers differ by host. */
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

/* The numbers a stray is looked for in: above what an emulated program starts
 * with, since Rosetta opens a few of its own. */
enum { FIRST_STRAY = 20, PAST_STRAYS = 200 };

/* 0 closed, 1 the null device, 2 a regular file, 3 a pipe, 4 a socket, 5
 * anything else. */
long probe_stands(long fd) {
    struct stat at, null;
    if (fstat((int)fd, &at) != 0) return 0;
    if (S_ISREG(at.st_mode)) return 2;
    if (S_ISFIFO(at.st_mode)) return 3;
    if (S_ISSOCK(at.st_mode)) return 4;
    if (S_ISCHR(at.st_mode) && stat("/dev/null", &null) == 0 && at.st_rdev == null.st_rdev) return 1;
    return 5;
}

/* Which file a regular file's descriptor is. */
long probe_inode(long fd) {
    struct stat at;
    return fstat((int)fd, &at) == 0 ? (long)at.st_ino : -1;
}

long probe_file(const char *path) {
    struct stat at;
    return stat(path, &at) == 0 ? (long)at.st_ino : -1;
}

/* Whether a read of `fd` would wait for its bytes, as a program expects. */
long probe_blocks(long fd) {
    int flags = fcntl((int)fd, F_GETFL, 0);
    return flags >= 0 && (flags & O_NONBLOCK) == 0;
}

/* How many descriptors are open that nobody is expected to have, `given`
 * aside. */
long probe_strays(long given) {
    long count = 0;
    for (int fd = FIRST_STRAY; fd < PAST_STRAYS; fd++) {
        if (fd != given && fcntl(fd, F_GETFD, 0) >= 0) count++;
    }
    return count;
}

/* Opens `at` as a descriptor an exec would keep. */
void probe_stray_open(long at) {
    dup2(2, (int)at);
}

long probe_write(long fd, const char *text, long count) {
    return write((int)fd, text, (size_t)count);
}
