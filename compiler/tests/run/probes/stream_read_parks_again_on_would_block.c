/* The C half of stream_read_parks_again_on_would_block.saw: a `read` of this
 * program's own, which the runtime's stream read calls in the same link, so a
 * stream whose descriptor is ready can answer `EAGAIN`. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stddef.h>
#include <sys/types.h>

static long budget = 0;
static long answered = 0;

/* The next `count` reads of a descriptor above the standard three answer
 * `EAGAIN` whatever it holds. */
void probe_would_block_next(long count) {
    budget = count;
    answered = 0;
}

long probe_would_blocks_answered(void) {
    return answered;
}

ssize_t read(int fd, void *bytes, size_t count) {
    if (budget > 0 && fd > 2) {
        budget--;
        answered++;
        errno = EAGAIN;
        return -1;
    }
    static ssize_t (*real)(int, void *, size_t);
    if (!real) real = (ssize_t (*)(int, void *, size_t))dlsym(RTLD_NEXT, "read");
    return real(fd, bytes, count);
}
