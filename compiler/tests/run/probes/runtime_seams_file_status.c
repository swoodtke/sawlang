/* The C half of runtime_seams_file_status.saw: the twin, which asks the system
 * itself what `__saw_rt_fs_status` and `__saw_rt_descriptor_status` answer, and
 * the files they are asked about. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/types.h>
#include <sys/un.h>
#include <unistd.h>
#ifdef __linux__
#include <sys/sysmacros.h>
#endif

#define WORDS 19

/* What the system says of a file, as the record's words; 0, or the errno. */
static int twin_words(long directory, const char *path, long fd, int follow, int64_t w[WORDS]) {
    struct stat st;
    int at = directory < 0 ? AT_FDCWD : (int)directory;
    int rc = fd >= 0 ? fstat((int)fd, &st) : fstatat(at, path, &st, follow ? 0 : AT_SYMLINK_NOFOLLOW);
    if (rc != 0) return errno;
    mode_t m = st.st_mode;
    int device_node = S_ISCHR(m) || S_ISBLK(m);
    w[0] = S_ISREG(m) ? 0 : S_ISDIR(m) ? 1 : S_ISLNK(m) ? 2 : S_ISFIFO(m) ? 4 : S_ISSOCK(m) ? 5 : S_ISCHR(m) ? 6 : S_ISBLK(m) ? 7 : 3;
    w[1] = st.st_size;
    w[2] = m & 07777;
    w[3] = st.st_nlink;
    w[4] = st.st_uid;
    w[5] = st.st_gid;
#ifdef __APPLE__
    w[6] = (uint32_t)st.st_dev;
#else
    w[6] = st.st_dev;
#endif
    w[7] = st.st_ino;
    w[8] = (int64_t)st.st_blocks * 512;
    w[9] = device_node ? major(st.st_rdev) : 0;
    w[10] = device_node ? minor(st.st_rdev) : 0;
#ifdef __APPLE__
    w[11] = st.st_atimespec.tv_sec; w[12] = st.st_atimespec.tv_nsec;
    w[13] = st.st_mtimespec.tv_sec; w[14] = st.st_mtimespec.tv_nsec;
    w[15] = st.st_ctimespec.tv_sec; w[16] = st.st_ctimespec.tv_nsec;
    w[17] = st.st_birthtimespec.tv_sec; w[18] = st.st_birthtimespec.tv_nsec;
#else
    w[11] = st.st_atim.tv_sec; w[12] = st.st_atim.tv_nsec;
    w[13] = st.st_mtim.tv_sec; w[14] = st.st_mtim.tv_nsec;
    w[15] = st.st_ctim.tv_sec; w[16] = st.st_ctim.tv_nsec;
    struct statx sx;
    int got = fd >= 0 ? statx((int)fd, "", AT_EMPTY_PATH, STATX_BTIME, &sx)
                      : statx(at, path, follow ? 0 : AT_SYMLINK_NOFOLLOW, STATX_BTIME, &sx);
    if (got == 0 && (sx.stx_mask & STATX_BTIME)) {
        w[17] = sx.stx_btime.tv_sec;
        w[18] = sx.stx_btime.tv_nsec;
    } else {
        w[17] = 0;
        w[18] = -1;
    }
#endif
    return 0;
}

/* How many of the first `count` words of `got` differ from the system's own
 * answer for `path` (or for the open file `fd`, when it is not negative), or -1
 * when the system cannot say. */
long probe_status_mismatches(long directory, const char *path, long fd, long follow, const int64_t *got, long count) {
    int64_t want[WORDS];
    if (twin_words(directory, path, fd, (int)follow, want) != 0) return -1;
    long bad = 0;
    for (long k = 0; k < count && k < WORDS; k++)
        if (got[k] != want[k]) bad++;
    return bad;
}

/* One buffer of sentinel words, which a call that fails or fills fewer words
 * must leave. */
static int64_t buffer[64];

int64_t *probe_buffer(void) {
    for (int k = 0; k < 64; k++) buffer[k] = -77;
    return buffer;
}

/* The longest name the probe asks about: 5,000 bytes. */
const char *probe_long_name(void) {
    static char name[5001];
    memset(name, 'a', 5000);
    name[5000] = 0;
    return name;
}

static char path_of[1024];
static const char *under(const char *dir, const char *name) {
    snprintf(path_of, sizeof path_of, "%s/%s", dir, name);
    return path_of;
}

/* The files the probe asks about, in `dir`: a file of 5 bytes and mode 0644, a
 * directory, a link that leads nowhere, a link to the file, a FIFO, a socket,
 * a file in a directory nobody may enter, and a second name of the file. */
long probe_make_fixtures(const char *dir) {
    if (mkdir(dir, 0755) != 0 && errno != EEXIST) return -9;
    int fd = open(under(dir, "file"), O_CREAT | O_WRONLY | O_TRUNC, 0644);
    if (fd < 0 || write(fd, "hello", 5) != 5) return -1;
    close(fd);
    chmod(under(dir, "file"), 0644);
    if (mkdir(under(dir, "directory"), 0755) != 0) return -2;
    if (symlink("nowhere", under(dir, "dangling")) != 0) return -3;
    if (symlink("file", under(dir, "alias")) != 0) return -4;
    if (mkfifo(under(dir, "fifo"), 0644) != 0) return -5;
    int s = socket(AF_UNIX, SOCK_STREAM, 0);
    struct sockaddr_un a;
    memset(&a, 0, sizeof a);
    a.sun_family = AF_UNIX;
    strncpy(a.sun_path, under(dir, "sock"), sizeof a.sun_path - 1);
    if (s < 0 || bind(s, (struct sockaddr *)&a, sizeof a) != 0) return -6;
    close(s);
    if (mkdir(under(dir, "closed"), 0755) != 0) return -7;
    close(open(under(dir, "closed/inside"), O_CREAT | O_WRONLY, 0644));
    chmod(under(dir, "closed"), 0);
    char second[1024];
    snprintf(second, sizeof second, "%s/second", dir);
    if (link(under(dir, "file"), second) != 0) return -8;
    return 0;
}

long probe_remove_fixtures(const char *dir) {
    chmod(under(dir, "closed"), 0755);
    unlink(under(dir, "closed/inside"));
    rmdir(under(dir, "closed"));
    unlink(under(dir, "sock"));
    unlink(under(dir, "fifo"));
    unlink(under(dir, "alias"));
    unlink(under(dir, "dangling"));
    unlink(under(dir, "second"));
    unlink(under(dir, "file"));
    rmdir(under(dir, "directory"));
    return rmdir(dir);
}

/* A block device that exists here, or NULL. */
const char *probe_block_device(void) {
    static const char *names[] = {"/dev/loop0", "/dev/disk0", "/dev/vda", "/dev/sda", "/dev/nvme0n1", "/dev/ram0"};
    for (unsigned k = 0; k < sizeof names / sizeof names[0]; k++) {
        struct stat st;
        if (lstat(names[k], &st) == 0 && S_ISBLK(st.st_mode)) return names[k];
    }
    return NULL;
}

long probe_is_superuser(void) {
    return geteuid() == 0;
}

/* Sets both times of `path` to `seconds` and `nanoseconds`, which may be
 * before 1970. */
long probe_set_both_times(const char *path, long seconds, long nanoseconds) {
    struct timespec t[2] = {{seconds, nanoseconds}, {seconds, nanoseconds}};
    return utimensat(AT_FDCWD, path, t, 0);
}
