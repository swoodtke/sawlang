/* Counts the polls of the reactor a program makes, telling one that may block
   from one that may not, and holds a poll that may block at its door until
   another thread's look has taken an event. The runtime's calls bind to these
   definitions ahead of the C library's. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdatomic.h>
#include <stddef.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>

#define PATIENCE_MS 10000

static atomic_long looks;
static atomic_long waits;

/* A held poll: asked for, at the door, and what it found once let in. */
enum { NOT_ASKED, ASKED, AT_THE_DOOR };
enum { NOT_YET, ROUSED, RAN_OUT };
static atomic_int hold;
static atomic_int taken;
static atomic_int found;

static long now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

/* Before a poll: whether it is the one to hold, which then waits here, for
   PATIENCE_MS by the clock, since a short sleep may last twice what it asks for. */
static int before(int may_block) {
    int asked = ASKED;
    atomic_fetch_add(may_block ? &waits : &looks, 1);
    if (!may_block || !atomic_compare_exchange_strong(&hold, &asked, AT_THE_DOOR)) return 0;
    long until = now_ms() + PATIENCE_MS;
    while (atomic_load(&taken) == 0) {
        if (now_ms() > until) {
            fprintf(stderr, "reactor_polls_counted: no look took the event\n");
            _exit(1);
        }
        usleep(1000);
    }
    return 1;
}

static void after(int may_block, int held, int events) {
    if (held) atomic_store(&found, events > 0 ? ROUSED : RAN_OUT);
    if (!may_block && events > 0 && atomic_load(&hold) == AT_THE_DOOR) atomic_store(&taken, 1);
}

#if defined(__APPLE__)
#include <sys/event.h>

int kevent64(int kq, const struct kevent64_s *changes, int nchanges, struct kevent64_s *events, int nevents,
             unsigned int flags, const struct timespec *timeout) {
    int (*real)(int, const struct kevent64_s *, int, struct kevent64_s *, int, unsigned int,
                const struct timespec *) =
        (int (*)(int, const struct kevent64_s *, int, struct kevent64_s *, int, unsigned int,
                 const struct timespec *))dlsym(RTLD_NEXT, "kevent64");
    if (nevents == 0) return real(kq, changes, nchanges, events, nevents, flags, timeout);
    int may_block = (flags & KEVENT_FLAG_IMMEDIATE) == 0;
    int held = before(may_block);
    int n = real(kq, changes, nchanges, events, nevents, flags, timeout);
    after(may_block, held, n);
    return n;
}
#else
#include <sys/epoll.h>

int epoll_wait(int epfd, struct epoll_event *events, int maxevents, int timeout) {
    int (*real)(int, struct epoll_event *, int, int) =
        (int (*)(int, struct epoll_event *, int, int))dlsym(RTLD_NEXT, "epoll_wait");
    int held = before(timeout != 0);
    int n = real(epfd, events, maxevents, timeout);
    after(timeout != 0, held, n);
    return n;
}
#endif

/* How many polls that could not block, and that could, since the last ask. */
long probe_looks(void) { return atomic_exchange(&looks, 0); }

long probe_waits(void) { return atomic_exchange(&waits, 0); }

/* Holds the next poll that may block, whichever thread makes it. */
void probe_hold_a_wait(void) {
    atomic_store(&taken, 0);
    atomic_store(&found, NOT_YET);
    atomic_store(&hold, ASKED);
}

/* Whether that poll is at its door. */
long probe_wait_is_held(void) { return atomic_load(&hold) == AT_THE_DOOR; }

/* 0 until the held poll has returned, then 1 when something roused it and 2 when
   its time ran out. */
long probe_held_wait_found(void) { return atomic_load(&found); }
