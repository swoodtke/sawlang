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
enum { NOT_YET, ROUSED, RAN_OUT, SENT_LATE };
static atomic_int hold;
static atomic_int taken;
static atomic_int found;
/* When the busy thread last acted, by its looks, and when it last came back from standing
   still, in microseconds. Until the held poll is in, the thread takes its own wake at each
   look and sends it on again, and one that loses its core between the two keeps the wake
   for as long. So a wait that ran out is a loss only when the thread was at work through
   the last AT_WORK_US of it, with no pause of PAUSE_US. */
#define PAUSE_US 5000
#define AT_WORK_US 30000
static atomic_long acted;
static atomic_long came_back;

static long now_us(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000 + t.tv_nsec / 1000;
}

static long now_ms(void) { return now_us() / 1000; }

/* The busy thread acts: at the start of a look and at its end. */
static void act(void) {
    long now = now_us();
    if (now - atomic_exchange(&acted, now) > PAUSE_US) atomic_store(&came_back, now);
}

static int at_work(void) {
    long now = now_us();
    return now - atomic_load(&acted) <= PAUSE_US && now - atomic_load(&came_back) > AT_WORK_US;
}

/* Before a poll: whether it is the one to hold, which then waits here, for
   PATIENCE_MS by the clock, since a short sleep may last twice what it asks for. */
static int before(int may_block) {
    int asked = ASKED;
    atomic_fetch_add(may_block ? &waits : &looks, 1);
    if (!may_block) act();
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
    if (!may_block) act();
    if (held) atomic_store(&found, events > 0 ? ROUSED : at_work() ? RAN_OUT : SENT_LATE);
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

/* 0 until the held poll has returned, then 1 when something roused it, 2 when its time
   ran out though the busy thread was at work, and 3 when it ran out while that thread stood
   still, without its core. */
long probe_held_wait_found(void) { return atomic_load(&found); }
