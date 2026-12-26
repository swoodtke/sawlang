/* The C half of std_failing_close_and_readdir.saw: a `readdir` and a `close`
 * of this program's own, which the runtime's seams call in the same link, so a
 * directory read and a descriptor's close can be made to fail with EIO. A
 * failing close still closes the descriptor, as the system's does. */
#define _GNU_SOURCE
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <stddef.h>
#include <unistd.h>

static long failing_read = 0;
static long failing_close = 0;
static long close_calls = 0;

void probe_fail_readdir(long on) { failing_read = on; }
void probe_fail_close(long on) { failing_close = on; }

/* The closes made since the last reset. */
void probe_reset_closes(void) { close_calls = 0; }
long probe_closes(void) { return close_calls; }

struct dirent *readdir(DIR *stream) {
    if (failing_read) {
        errno = EIO;
        return NULL;
    }
    static struct dirent *(*real)(DIR *);
    if (!real) real = (struct dirent *(*)(DIR *))dlsym(RTLD_NEXT, "readdir");
    return real(stream);
}

int close(int fd) {
    static int (*real)(int);
    if (!real) real = (int (*)(int))dlsym(RTLD_NEXT, "close");
    close_calls++;
    int answer = real(fd);
    if (failing_close && answer == 0) {
        errno = EIO;
        return -1;
    }
    return answer;
}
