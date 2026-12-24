/* Stops a thread between taking an event from the kernel and the latch the
   reactor's poll then makes, so another thread can end or move on the task the
   event was for. One thread of the program is the taker: while an event is
   wanted or held, one another thread takes is kept for the taker's next poll. The
   runtime's calls bind to these definitions ahead of the C library's. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

/* Less than a run lane gives a program, so the reason is told. */
#define PATIENCE_MS 10000
#define MOST_KEPT 64

/* The taker's course: free to poll, to stop at the next task's event it takes,
   stopped there, and let go until its latch is made, after which it waits at the
   door of its next poll. */
enum { FREE, WANTED, STOPPED, LET_GO, AT_THE_DOOR };
static atomic_int state;
static atomic_long arms;
static atomic_int arm_held;
static atomic_int job_ended;
static _Thread_local int is_taker;

static long now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

/* By the clock, since a short sleep may last twice what it asks for. */
static void patiently(long since, const char *what) {
    if (now_ms() - since > PATIENCE_MS) {
        fprintf(stderr, "reactor_event_held: %s\n", what);
        _exit(1);
    }
    usleep(1000);
}

static void await_state(int wanted, const char *what) {
    long since = now_ms();
    while (atomic_load(&state) != wanted) patiently(since, what);
}

/* A descriptor was armed for a task: the thread stays here while arms are held. */
static void armed(void) {
    atomic_fetch_add(&arms, 1);
    long since = now_ms();
    while (atomic_load(&arm_held)) patiently(since, "the arm was never let go");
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

#if defined(__APPLE__)
#include <sys/event.h>
typedef struct kevent64_s event_t;
#define TOKEN(event) ((uint64_t)(event).udata)
#else
#include <sys/epoll.h>
typedef struct epoll_event event_t;
#define TOKEN(event) ((uint64_t)(event).data.u64)
#endif

/* The events other threads took while the taker was to have them. */
static pthread_mutex_t keeping = PTHREAD_MUTEX_INITIALIZER;
static event_t kept[MOST_KEPT];
static int kept_count;

/* Before a poll of the taker's: what was kept for it, moved into `events`. */
static int before(event_t *events) {
    int let_go = LET_GO;
    if (!is_taker) return 0;
    if (atomic_compare_exchange_strong(&state, &let_go, AT_THE_DOOR)) {
        while (atomic_load(&state) == AT_THE_DOOR) usleep(100);
    }
    pthread_mutex_lock(&keeping);
    int n = kept_count;
    for (int i = 0; i < n; i++) events[i] = kept[i];
    /* No token stays here for a leak checker to find. */
    memset(kept, 0, sizeof kept);
    kept_count = 0;
    pthread_mutex_unlock(&keeping);
    return n;
}

/* After a poll that took `n` events: the taker stops with a task's, and another
   thread gives such events up. Answers how many the caller still has. */
static int after(event_t *events, int n) {
    int tokens = 0, left = 0, wanted = WANTED;
    for (int i = 0; i < n; i++) tokens += TOKEN(events[i]) != 0;
    if (tokens == 0) return n;
    if (is_taker) {
        if (atomic_compare_exchange_strong(&state, &wanted, STOPPED)) {
            await_state(LET_GO, "the taker was never let go");
        }
    } else if (atomic_load(&state) != FREE) {
        pthread_mutex_lock(&keeping);
        for (int i = 0; i < n; i++) {
            if (TOKEN(events[i]) != 0 && kept_count < MOST_KEPT) {
                kept[kept_count++] = events[i];
            } else {
                events[left++] = events[i];
            }
        }
        pthread_mutex_unlock(&keeping);
        n = left;
    }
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
    if (nevents == 0) {
        int done = real(kq, changes, nchanges, events, nevents, flags, timeout);
        if (nchanges > 0 && (changes[0].flags & EV_ADD) && changes[0].filter != EVFILT_USER) armed();
        return done;
    }
    int n = before(events);
    if (n == 0) n = real(kq, changes, nchanges, events, nevents, flags, timeout);
    return after(events, n);
}
#else
int epoll_wait(int epfd, struct epoll_event *events, int maxevents, int timeout) {
    int (*real)(int, struct epoll_event *, int, int) =
        (int (*)(int, struct epoll_event *, int, int))dlsym(RTLD_NEXT, "epoll_wait");
    int n = before(events);
    if (n == 0) n = real(epfd, events, maxevents, timeout);
    return after(events, n);
}

int epoll_ctl(int epfd, int op, int fd, struct epoll_event *event) {
    int (*real)(int, int, int, struct epoll_event *) =
        (int (*)(int, int, int, struct epoll_event *))dlsym(RTLD_NEXT, "epoll_ctl");
    int done = real(epfd, op, fd, event);
    if (done == 0 && op != EPOLL_CTL_DEL && event->data.u64 != 0) armed();
    return done;
}
#endif

#if defined(__linux__)
/* glibc keeps an exited thread's stack mapped for the next thread, unless it is
   larger than all it would keep, so a late write into one would go unseen. */
#define STACK_TOO_LARGE_TO_KEEP ((size_t)64 << 20)

int pthread_create(pthread_t *thread, const pthread_attr_t *asked, void *(*run)(void *), void *argument) {
    int (*real)(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *) =
        (int (*)(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *))dlsym(RTLD_NEXT, "pthread_create");
    pthread_attr_t large;
    if (asked) {
        /* The runtime's own, which it makes for this one thread. */
        pthread_attr_setstacksize((pthread_attr_t *)asked, STACK_TOO_LARGE_TO_KEEP);
        return real(thread, asked, run, argument);
    }
    pthread_attr_init(&large);
    pthread_attr_setstacksize(&large, STACK_TOO_LARGE_TO_KEEP);
    int failed = real(thread, &large, run, argument);
    pthread_attr_destroy(&large);
    return failed;
}
#endif

/* How many times a descriptor was armed for a task. */
long probe_arms(void) { return atomic_load(&arms); }

/* Whether a thread that arms a descriptor stays in the arm. */
void probe_hold_arms(int hold) { atomic_store(&arm_held, hold); }

/* The calling thread is the taker. */
void probe_take_events(void) { is_taker = 1; }

/* The taker stops with the next task's event. */
void probe_stop_the_taker(void) { atomic_store(&state, WANTED); }

void probe_await_the_taker(void) { await_state(STOPPED, "the taker took no event"); }

/* Returns once the taker has latched what it took. It then polls no more. */
void probe_let_the_taker_latch(void) {
    atomic_store(&state, LET_GO);
    await_state(AT_THE_DOOR, "the taker never polled again");
}

void probe_free_the_taker(void) { atomic_store(&state, FREE); }

/* A call the program offloads, and what ends it. */
int probe_job(int answer) {
    while (!atomic_load(&job_ended)) usleep(1000);
    return answer;
}

void probe_end_the_job(void) { atomic_store(&job_ended, 1); }
