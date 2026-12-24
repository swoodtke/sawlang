/* Makes the reactor's latches late: a thread that has taken a task's event stops
   for a while before the poll latches it, and events that were latched already
   are handed to later polls again, as a thread stopped for longer would latch
   them. The runtime's calls bind to these definitions ahead of the C library's. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

/* How many past events are kept to be handed out again. */
#define PAST 256
/* One poll in this many stops before its latches, for up to LONGEST_STOP_US, and
   as many hand out an old event. */
#define ONE_IN 4
#define LONGEST_STOP_US 300

#if defined(__APPLE__)
#include <sys/event.h>
typedef struct kevent64_s event_t;
#define TOKEN(event) ((uint64_t)(event).udata)
#else
#include <sys/epoll.h>
typedef struct epoll_event event_t;
#define TOKEN(event) ((uint64_t)(event).data.u64)
#endif

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static event_t past[PAST];
static unsigned past_count;
static uint64_t dice = 88172645463325252u;
static atomic_long replayed;

static unsigned roll(void) {
    dice ^= dice << 13;
    dice ^= dice >> 7;
    dice ^= dice << 17;
    return (unsigned)(dice >> 32);
}

/* The poll is about to read and write the word `token` names. The runtime's
   objects are not instrumented, so a sanitized program asks here whether that
   word is still allocated, and is reported as if the poll had read it. */
static void check(uint64_t token) {
    int (*poisoned)(const volatile void *) =
        (int (*)(const volatile void *))dlsym(RTLD_DEFAULT, "__asan_address_is_poisoned");
    if (token == 0 || !poisoned || !poisoned((const void *)(uintptr_t)token)) return;
    ((void (*)(uintptr_t))dlsym(RTLD_DEFAULT, "__asan_report_load8"))((uintptr_t)token);
    abort();
}

/* The `n` events a poll with room for `most` took, and how many it hands on. */
static int late(event_t *events, int n, int most) {
    unsigned stop = 0;
    if (n < 0) return n;
    pthread_mutex_lock(&lock);
    for (int i = 0; i < n; i++) {
        if (TOKEN(events[i]) != 0) past[past_count++ % PAST] = events[i];
    }
    if (roll() % ONE_IN == 0) stop = roll() % LONGEST_STOP_US;
    if (n < most && past_count > 0 && roll() % ONE_IN == 0) {
        events[n++] = past[roll() % (past_count < PAST ? past_count : PAST)];
        atomic_fetch_add(&replayed, 1);
    }
    pthread_mutex_unlock(&lock);
    if (n > 0 && stop > 0) usleep(stop);
    for (int i = 0; i < n; i++) check(TOKEN(events[i]));
    return n;
}

#if defined(__APPLE__)
int kevent64(int kq, const struct kevent64_s *changes, int nchanges, struct kevent64_s *events, int nevents,
             unsigned int flags, const struct timespec *timeout) {
    int (*real)(int, const struct kevent64_s *, int, struct kevent64_s *, int, unsigned int,
                const struct timespec *) =
        (int (*)(int, const struct kevent64_s *, int, struct kevent64_s *, int, unsigned int,
                 const struct timespec *))dlsym(RTLD_NEXT, "kevent64");
    int n = real(kq, changes, nchanges, events, nevents, flags, timeout);
    return nevents == 0 ? n : late(events, n, nevents);
}
#else
int epoll_wait(int epfd, struct epoll_event *events, int maxevents, int timeout) {
    int (*real)(int, struct epoll_event *, int, int) =
        (int (*)(int, struct epoll_event *, int, int))dlsym(RTLD_NEXT, "epoll_wait");
    return late(events, real(epfd, events, maxevents, timeout), maxevents);
}
#endif

/* How many events were handed out again. */
long probe_replayed(void) { return atomic_load(&replayed); }
