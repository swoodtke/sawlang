/* Holds a thread that has been given its wake and has not run yet, as a system
   that is busy elsewhere may, while other threads look for a deadlock. The
   runtime's calls bind to these definitions ahead of the C library's. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

#define PATIENCE_MS 20000

/* How many polls the other threads begin before a held thread is let go. A
   thread with nothing to run looks for a deadlock ahead of each. */
#define LOOKS 6

/* Where a thread is held: as a condition variable wakes it, ahead of taking the
   lock again, as a thread it joins has ended, or as its poll returns. */
enum { NOWHERE, AT_WAKE, AT_JOIN, AT_POLL };
static _Thread_local int where;
static atomic_int held;
static atomic_long polls;

/* Whether the thread that is to be held at its wake waits for that wake. */
static atomic_int awaits_wake;

/* The course of the look one thread, the looker, makes for a deadlock: wanted,
   stopped once it has read its first pool, which is one of its own, and let go. */
enum { FREE, WANTED, STOPPED, LET_GO };
static atomic_int look;
static _Thread_local int is_looker, tried, read_a_pool;

/* How long a held thread waits for a look, which a program that came to it too
   soon never makes. */
#define LOOKER_MS 2000

/* What a held thread waits for: the others' looks, or the looker's stop, after
   which it is the thread that lets the looker go, or leaves that to another. */
enum { FOR_LOOKS, FOR_THE_LOOKER, WITH_THE_LOOKER };
static atomic_int hold_for;

/* How long the looker stays stopped once it is let go, for the thread that was
   held to block again or to end, and that thread before it wants a look. */
#define REST_MS 50

/* How many threads are inside of a poll now, and how many wait on a condition
   variable, for the message of a wait that ran out of patience. */
static atomic_int in_poll, in_wait;

static void patiently(int waited, const char *what) {
    if (waited > PATIENCE_MS) {
        fprintf(stderr, "woken_thread_held: %s (%d threads in a poll, %d on a condition variable, %ld polls begun)\n",
                what, atomic_load(&in_poll), atomic_load(&in_wait), atomic_load(&polls));
        _exit(1);
    }
    usleep(1000);
}

/* Returns once the other threads have begun `LOOKS` more polls. A pool polls only
   while one of its tasks waits: with none left its workers wait on its condition
   variable, so the caller sees to it that a task still waits. */
void probe_await_looks(void) {
    long from = atomic_load(&polls);
    for (int waited = 0; atomic_load(&polls) - from < LOOKS; waited++) patiently(waited, "nobody looked");
}

/* With delays on, one passing in ONE_IN of any place stops for up to
   LONGEST_STOP_US, whichever thread it is. */
#define ONE_IN 6
#define LONGEST_STOP_US 1500
static atomic_uint delays;
static _Thread_local unsigned dice;

static void delayed(void) {
    unsigned seed = atomic_load(&delays);
    if (seed == 0) return;
    if (dice == 0) dice = (seed + (unsigned)((uintptr_t)&dice >> 4)) | 1;
    dice ^= dice << 13;
    dice ^= dice >> 17;
    dice ^= dice << 5;
    if ((dice >> 8) % ONE_IN == 0) usleep((dice >> 12) % LONGEST_STOP_US);
}

/* The polls begun when the last thread that ran something of the program's came
   to its next wait, and the time; how many threads are yet to; and how many more
   polls may begin before the report. A thread that passes a wake on polls again
   at once, so while the system keeps the one it is for from running the polls
   mount up in no time, and a report is late only when it took long as well. */
static atomic_long stuck_from, stuck_at_ms, most_looks;
#define LATE_MS 2000
static atomic_int to_wait;
static _Thread_local int noted;

static long now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

/* The thread is about to block. */
static void blocks(void) {
    if (!noted) return;
    noted = 0;
    atomic_store(&stuck_from, atomic_load(&polls));
    atomic_store(&stuck_at_ms, now_ms());
    atomic_fetch_sub(&to_wait, 1);
}

static void passed(int here) {
    delayed();
    if (where != here) return;
    where = NOWHERE;
    atomic_store(&held, 1);
    if (atomic_load(&hold_for) == FOR_LOOKS) {
        probe_await_looks();
        return;
    }
    /* What it waited for may be yet to come, where something else woke it. */
    usleep(REST_MS * 1000);
    atomic_store(&look, WANTED);
    for (int waited = 0; atomic_load(&look) != STOPPED && waited < LOOKER_MS; waited++) usleep(1000);
    if (atomic_load(&hold_for) == WITH_THE_LOOKER) atomic_store(&look, LET_GO);
}

/* How many threads from now the one is that is held as it starts. */
static atomic_int starts;

typedef struct { void *(*body)(void *); void *argument; } start_t;

static void *late(void *at) {
    start_t start = *(start_t *)at;
    free(at);
    if (atomic_load(&delays) == 0) {
        atomic_store(&held, 1);
        probe_await_looks();
    }
    delayed();
    return start.body(start.argument);
}

/* Whether a poll never ends at the executor's cap for one that several threads may
   make. */
static atomic_int unlimited;
#define CAP_MS 50

#define REAL(name) ((__typeof__(&name))dlsym(RTLD_NEXT, #name))

int pthread_mutex_trylock(pthread_mutex_t *m) {
    int done = REAL(pthread_mutex_trylock)(m);
    if (done == 0) tried = 1;
    return done;
}

int pthread_mutex_unlock(pthread_mutex_t *m) {
    int wanted = WANTED;
    int done = REAL(pthread_mutex_unlock)(m);
    /* Only a look tries a lock, so this thread has just read a pool. */
    if (is_looker && tried && read_a_pool++ == 0 && atomic_compare_exchange_strong(&look, &wanted, STOPPED)) {
        for (int waited = 0; atomic_load(&look) != LET_GO; waited++) patiently(waited, "the looker was never let go");
        usleep(REST_MS * 1000);
    }
    tried = 0;
    delayed();
    return done;
}

int pthread_cond_wait(pthread_cond_t *c, pthread_mutex_t *m) {
#if defined(__linux__) && defined(__x86_64__)
    /* The name's oldest version there is another protocol. */
    int (*real)(pthread_cond_t *, pthread_mutex_t *) =
        (int (*)(pthread_cond_t *, pthread_mutex_t *))dlvsym(RTLD_NEXT, "pthread_cond_wait", "GLIBC_2.3.2");
#else
    int (*real)(pthread_cond_t *, pthread_mutex_t *) = REAL(pthread_cond_wait);
#endif
    blocks();
    /* With the lock held, which whoever ends the wait takes first. */
    if (where == AT_WAKE) atomic_store(&awaits_wake, 1);
    atomic_fetch_add(&in_wait, 1);
    int done = real(c, m);
    atomic_fetch_sub(&in_wait, 1);
    if (where == AT_WAKE || atomic_load(&delays) != 0) {
        REAL(pthread_mutex_unlock)(m);
        passed(AT_WAKE);
        REAL(pthread_mutex_lock)(m);
    }
    return done;
}

int pthread_create(pthread_t *thread, const pthread_attr_t *attributes, void *(*body)(void *), void *argument) {
    if (atomic_load(&delays) == 0 && (atomic_load(&starts) == 0 || atomic_fetch_sub(&starts, 1) != 1)) {
        return REAL(pthread_create)(thread, attributes, body, argument);
    }
    start_t *start = malloc(sizeof *start);
    *start = (start_t){body, argument};
    return REAL(pthread_create)(thread, attributes, late, start);
}

int pthread_join(pthread_t thread, void **value) {
    blocks();
    int done = REAL(pthread_join)(thread, value);
    passed(AT_JOIN);
    return done;
}

#if defined(__APPLE__)
#include <sys/event.h>
int kevent64(int kq, const struct kevent64_s *changes, int nchanges, struct kevent64_s *events, int nevents,
             unsigned int flags, const struct timespec *timeout) {
    if (nevents == 0) return REAL(kevent64)(kq, changes, nchanges, events, nevents, flags, timeout);
    read_a_pool = 0;
    delayed();
    blocks();
    atomic_fetch_add(&polls, 1);
    if (atomic_load(&unlimited) && timeout && timeout->tv_sec == 0 && timeout->tv_nsec == CAP_MS * 1000000) timeout = NULL;
    atomic_fetch_add(&in_poll, 1);
    int n = REAL(kevent64)(kq, changes, nchanges, events, nevents, flags, timeout);
    atomic_fetch_sub(&in_poll, 1);
    passed(AT_POLL);
    return n;
}
#else
#include <sys/epoll.h>
int epoll_wait(int epfd, struct epoll_event *events, int maxevents, int timeout) {
    read_a_pool = 0;
    delayed();
    blocks();
    atomic_fetch_add(&polls, 1);
    if (atomic_load(&unlimited) && timeout == CAP_MS) timeout = -1;
    atomic_fetch_add(&in_poll, 1);
    int n = REAL(epoll_wait)(epfd, events, maxevents, timeout);
    atomic_fetch_sub(&in_poll, 1);
    passed(AT_POLL);
    return n;
}
#endif

/* The calling thread is held when it next passes `at`. */
void probe_hold_me(int at) { where = at; }

/* Returns once a thread is held. */
void probe_await_held(void) {
    for (int waited = 0; !atomic_load(&held); waited++) patiently(waited, "no thread was held");
}

/* Returns once the thread to be held at its wake waits for it. What ends that wait
   calls this first: a thread that came too late to wait would be held at a later
   wait instead, with no task left for anybody to look for. */
void probe_await_waiting(void) {
    for (int waited = 0; !atomic_load(&awaits_wake); waited++) patiently(waited, "the thread to hold never waited");
}

/* The calling thread is the looker. */
void probe_look_for_me(void) { is_looker = 1; }

/* A held thread is held until the looker has stopped in the middle of a look,
   and lets it go itself when `with` is not 0. */
void probe_hold_for_the_looker(int with) { atomic_store(&hold_for, with ? WITH_THE_LOOKER : FOR_THE_LOOKER); }

void probe_let_the_looker_go(void) { atomic_store(&look, LET_GO); }

/* The `count`th thread made from now is held before it begins. */
void probe_hold_a_start(int count) { atomic_store(&starts, count); }

void probe_pause(void) { usleep(1000); }

/* Every place a thread may be held at stops some that pass it from now on. */
void probe_delay_all(int seed) { atomic_store(&delays, (unsigned)seed * 2654435761u | 1); }


static void reported(int signal) {
    long looks = atomic_load(&to_wait) > 0 ? 0 : atomic_load(&polls) - atomic_load(&stuck_from);
    long ms = now_ms() - atomic_load(&stuck_at_ms);
    int late = looks > atomic_load(&most_looks) && ms > LATE_MS;
    dprintf(2, late ? "reported late, after %ld looks and %ld ms\n" : "reported in time\n", looks, ms);
    (void)signal;
}

/* Takes the cap off every poll, so a program that rests on it is ended. */
void probe_limit_no_poll(void) {
    atomic_store(&unlimited, 1);
    alarm(PATIENCE_MS / 1000 * 6);
}

/* The caller has nothing left to do but wait. */
void probe_waits_now(int most) {
    atomic_store(&most_looks, most);
    if (!noted) atomic_fetch_add(&to_wait, 1);
    noted = 1;
    signal(SIGABRT, reported);
    alarm(PATIENCE_MS / 1000);
}
