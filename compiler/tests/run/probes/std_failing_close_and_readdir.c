/* The C half of std_failing_close_and_readdir.saw: a `readdir`, a `closedir`
 * and a `close` of this program's own, which the runtime's seams call in the
 * same link, so a directory read and a descriptor's close can be made to fail
 * with EIO, an entry can have a name that is not text, and each stream's close
 * is counted. A failing close still closes the descriptor, as the system's does. */
#define _GNU_SOURCE
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <stddef.h>
#include <string.h>
#include <unistd.h>

static long failing_read = 0;
static long failing_close = 0;
static long close_calls = 0;
static long stream_closes = 0;

/* 1 fails the next read, and 2 gives, before the real entries, one named by a byte that is no text. */
void probe_fail_readdir(long on) { failing_read = on; }
long probe_stream_closes(void) { return stream_closes; }
void probe_fail_close(long on) { failing_close = on; }

/* The closes made since the last reset. */
void probe_reset_closes(void) { close_calls = 0; }
long probe_closes(void) { return close_calls; }

struct dirent *readdir(DIR *stream) {
    if (failing_read == 1) {
        errno = EIO;
        return NULL;
    }
    if (failing_read == 2) {
        /* Once, and then the real entries: a listing keeps the name. */
        static struct dirent odd;
        memset(&odd, 0, sizeof odd);
        odd.d_name[0] = (char)0xFF;
#ifdef __APPLE__
        odd.d_namlen = 1;
#endif
        failing_read = 0;
        return &odd;
    }
    static struct dirent *(*real)(DIR *);
    if (!real) real = (struct dirent *(*)(DIR *))dlsym(RTLD_NEXT, "readdir");
    return real(stream);
}

int closedir(DIR *stream) {
    static int (*real)(DIR *);
    if (!real) real = (int (*)(DIR *))dlsym(RTLD_NEXT, "closedir");
    stream_closes++;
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
