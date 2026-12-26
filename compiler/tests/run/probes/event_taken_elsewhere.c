/* Has the event one thread waits for taken by another thread's poll. One thread of
   the program is the taker, and those it starts are takers too. While the door is
   shut every other thread is held as it is about to poll, or, when a row asks for
   it, at a look at the clock before that, which it makes between its last look at
   its tasks and its poll. No poll ends at the executor's cap, so a thread that is
   not roused sleeps on, and the program is ended. The runtime's calls bind to
   these definitions ahead of the C library's. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stddef.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

/* A program nothing rouses is ended by a signal. */
#define PATIENCE_S 20

/* The executor's cap on a poll that several threads may make, in milliseconds. */
#define CAP_MS 50

static atomic_int shut, held;
static _Thread_local int is_taker;
/* How many more looks at the clock the calling thread makes ahead of the one it is
   held at, or 0 when it is held at none. */
static _Thread_local int clocks;

static void hold(void) {
    if (is_taker || !atomic_load(&shut)) return;
    atomic_fetch_add(&held, 1);
    while (atomic_load(&shut)) usleep(100);
}

#define REAL(name) ((__typeof__(&name))dlsym(RTLD_NEXT, #name))

typedef struct { void *(*body)(void *); void *argument; } start_t;

static void *takes(void *at) {
    start_t start = *(start_t *)at;
    free(at);
    is_taker = 1;
    return start.body(start.argument);
}

int pthread_create(pthread_t *thread, const pthread_attr_t *attributes, void *(*body)(void *), void *argument) {
    if (!is_taker) return REAL(pthread_create)(thread, attributes, body, argument);
    start_t *start = malloc(sizeof *start);
    *start = (start_t){body, argument};
    return REAL(pthread_create)(thread, attributes, takes, start);
}

int clock_gettime(clockid_t which, struct timespec *now) {
    int done = REAL(clock_gettime)(which, now);
    if (clocks > 0 && --clocks == 0) hold();
    return done;
}

#if defined(__APPLE__)
#include <sys/event.h>
int kevent64(int kq, const struct kevent64_s *changes, int nchanges, struct kevent64_s *events, int nevents,
             unsigned int flags, const struct timespec *timeout) {
    if (nevents > 0 && !(flags & KEVENT_FLAG_IMMEDIATE)) {
        hold();
        if (timeout && timeout->tv_sec == 0 && timeout->tv_nsec == CAP_MS * 1000000) timeout = NULL;
    }
    return REAL(kevent64)(kq, changes, nchanges, events, nevents, flags, timeout);
}
#else
#include <sys/epoll.h>
int epoll_wait(int epfd, struct epoll_event *events, int maxevents, int timeout) {
    if (timeout != 0) hold();
    return REAL(epoll_wait)(epfd, events, maxevents, timeout == CAP_MS ? -1 : timeout);
}
#endif

/* Shuts the door: from now on no thread but the taker polls. */
void probe_shut_the_door(void) {
    alarm(PATIENCE_S);
    atomic_store(&held, 0);
    atomic_store(&shut, 1);
}

/* Returns once `count` threads are held. */
void probe_await_the_held(int count) {
    while (atomic_load(&held) < count) usleep(100);
}

void probe_open_the_door(void) { atomic_store(&shut, 0); }

/* Whether the calling thread is the taker. */
void probe_take_for_them(int taker) { is_taker = taker; }

/* The calling thread is held at its `count`th look at the clock from now. */
void probe_hold_at_the_clock(int count) { clocks = count; }

void probe_plain_work(void) { usleep(1000); }
