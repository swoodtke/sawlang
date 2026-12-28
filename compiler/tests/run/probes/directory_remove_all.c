/* The C half of directory_remove_all.saw: what Saw cannot make itself, a pipe, a
 * socket and a name that is not text, and the descriptor limit. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/un.h>
#include <unistd.h>

long probe_make_fifo(const char *path) {
    return mkfifo(path, 0600);
}

/* A socket with a name in the file system. */
long probe_make_socket(const char *path) {
    struct sockaddr_un address;
    if (strlen(path) >= sizeof address.sun_path) return -2;
    memset(&address, 0, sizeof address);
    address.sun_family = AF_UNIX;
    strcpy(address.sun_path, path);
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) return -1;
    int rc = bind(fd, (struct sockaddr *)&address, sizeof address);
    close(fd);
    return rc;
}

/* Makes the file `dir`/caf\xE9, and a directory `dir`/d\xFF with a file in it,
 * where the system takes such names: 0 when it did, else the errno (macOS's file
 * system keeps names that are text alone). */
long probe_make_odd_names(const char *dir) {
    char path[1024];
    snprintf(path, sizeof path, "%s/caf\xE9", dir);
    int fd = open(path, O_CREAT | O_WRONLY, 0600);
    if (fd < 0) return errno;
    close(fd);
    snprintf(path, sizeof path, "%s/d\xFF", dir);
    if (mkdir(path, 0700) != 0) return errno;
    snprintf(path, sizeof path, "%s/d\xFF/in\xC3", dir);
    fd = open(path, O_CREAT | O_WRONLY, 0600);
    if (fd < 0) return errno;
    close(fd);
    return 0;
}

long probe_is_root(void) {
    return geteuid() == 0;
}

static struct rlimit before_limit;

/* Allows `extra` more descriptors than the process has open now. */
long probe_limit_descriptors(long extra) {
    getrlimit(RLIMIT_NOFILE, &before_limit);
    int taken[64], highest = -1;
    if (extra > 64) return -1;
    for (long i = 0; i < extra; i++) {
        taken[i] = open("/", O_RDONLY | O_CLOEXEC);
        if (taken[i] > highest) highest = taken[i];
    }
    for (long i = 0; i < extra; i++) close(taken[i]);
    struct rlimit few = before_limit;
    few.rlim_cur = (rlim_t)highest + 1;
    return setrlimit(RLIMIT_NOFILE, &few);
}

long probe_restore_limit(void) {
    return setrlimit(RLIMIT_NOFILE, &before_limit);
}
