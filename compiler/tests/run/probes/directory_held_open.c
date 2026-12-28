/* The C half of directory_held_open.saw: the named pipe and the socket that a
 * listing has to call by their kind, made by the system's own calls. */
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>

long probe_make_fifo(const char *path) {
    return mkfifo(path, 0600);
}

/* A socket with a name in the file system; the path is the caller's and short
 * enough for a socket's address. */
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
