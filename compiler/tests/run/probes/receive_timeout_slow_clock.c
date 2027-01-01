/* Holds one look at the monotonic clock, the nth that the arming thread makes after
   `probe_hold_look`, until the program opens it, so a receiver stopped there is
   past its deadline by the time its next look runs. The runtime's calls bind to this
   definition ahead of the C library's. A program that is never opened is ended by
   the alarm. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdatomic.h>
#include <time.h>
#include <unistd.h>

/* A program nothing opens is ended by a signal. */
#define PATIENCE_S 20

static _Thread_local int looks;
static atomic_int open_now;

int clock_gettime(clockid_t which, struct timespec *now) {
    if (looks > 0 && --looks == 0) {
        while (!atomic_load(&open_now)) usleep(100);
    }
    return ((int (*)(clockid_t, struct timespec *))dlsym(RTLD_NEXT, "clock_gettime"))(which, now);
}

void probe_hold_look(long nth) {
    alarm(PATIENCE_S);
    atomic_store(&open_now, 0);
    looks = (int)nth;
}

void probe_open(void) { atomic_store(&open_now, 1); }
