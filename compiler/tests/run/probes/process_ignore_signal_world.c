/* The C half of process_ignore_signal_world.saw: what a child can see of the world it was
 * started in, as numbers, so that the child (this program again) can describe it. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

extern char **environ;

long probe_is_open(long fd) { return fcntl((int)fd, F_GETFD) != -1; }

/* The first byte of what descriptor `fd` holds, or -1 for one that cannot be read at its start. */
long probe_first_byte(long fd) {
    unsigned char byte;
    return pread((int)fd, &byte, 1, 0) == 1 ? (long)byte : -1;
}

/* The device (which 0) or the inode (which 1) behind `fd`, or -1 when it is closed. */
long probe_stream_id(long fd, long which) {
    struct stat st;
    if (fstat((int)fd, &st) != 0) return -1;
    return which == 0 ? (long)st.st_dev : (long)st.st_ino;
}

/* Opens the null device without close-on-exec and answers its number, as a library of this
 * process might: a child must not get it. */
long probe_leak_open(void) { return open("/dev/null", O_RDONLY); }

/* The same at `number` or the first free one above it, far above the numbers a process holds at
 * start, where a launch that closes only a few of them misses it. */
long probe_leak_open_at(long number) {
    int low = open("/dev/null", O_RDONLY);
    int high = fcntl(low, F_DUPFD, (int)number);
    close(low);
    return high;
}

long probe_close(long fd) { return close((int)fd); }
long probe_pid(void) { return getpid(); }
long probe_group(void) { return getpgrp(); }
long probe_group_of_parent(void) { return getpgid(getppid()); }

long probe_environ_count(void) {
    long count = 0;
    while (environ && environ[count]) count++;
    return count;
}
