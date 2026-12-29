/* The C side of pool_{spawn,cancel}_while_a_reactor_is_made.saw: holds the
   making of the process's reactor open until the program has posted its change
   (a spawn, a cancel), so a poke meets a worker that is about to poll a reactor
   no one can poke yet. The runtime's calls bind to these definitions ahead of
   the C library's.

   Until the program says its change was seen, a poll waits PATIENCE_MS whatever
   timeout it was given, so a change no worker looks for is a failure here
   rather than a short delay. */
#define _GNU_SOURCE
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

#define PATIENCE_MS 10000

static atomic_int makers;
static atomic_int posted;
static atomic_int seen;

static long now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

/* Looks at `word` until it reaches `least`, for PATIENCE_MS by the clock, since a
   short sleep may last twice what it asks for. */
static void wait_for(atomic_int *word, int least, const char *what) {
    long until = now_ms() + PATIENCE_MS;
    while (atomic_load(word) < least) {
        if (now_ms() > until) {
            fprintf(stderr, "reactor_made_late: %s\n", what);
            _exit(1);
        }
        usleep(1000);
    }
}

/* Returns once `threads` threads are making the reactor. */
void probe_await_makers(long threads) {
    wait_for(&makers, (int)threads, "no worker made the reactor");
}

void probe_posted(void) { atomic_store(&posted, 1); }

void probe_seen(void) { atomic_store(&seen, 1); }

static void hold_maker(void) {
    atomic_fetch_add(&makers, 1);
    wait_for(&posted, 1, "the program never posted its change");
}

static void refuse_unseen(int events) {
    if (events == 0 && !atomic_load(&seen)) {
        fprintf(stderr, "reactor_made_late: a worker polled past the change, and nothing woke it\n");
        _exit(1);
    }
}

#ifdef __APPLE__
#include <dlfcn.h>
#include <sys/event.h>

int kevent64(int kq, const struct kevent64_s *changes, int nchanges, struct kevent64_s *events, int nevents,
             unsigned int flags, const struct timespec *timeout) {
    /* The one call that adds the wake event is the reactor's making, before any
       thread can see it. Not `kqueue`: the runtime makes one descriptor at a time,
       so a second maker held there would never be counted. */
    if (nevents == 0 && nchanges == 1 && changes[0].filter == EVFILT_USER && (changes[0].flags & EV_ADD)) hold_maker();
    static const struct timespec patience = {PATIENCE_MS / 1000, 0};
    int (*real)(int, const struct kevent64_s *, int, struct kevent64_s *, int, unsigned int,
                const struct timespec *) =
        (int (*)(int, const struct kevent64_s *, int, struct kevent64_s *, int, unsigned int,
                 const struct timespec *))dlsym(RTLD_NEXT, "kevent64");
    if (nevents == 0 || atomic_load(&seen)) {
        return real(kq, changes, nchanges, events, nevents, flags, timeout);
    }
    int n = real(kq, changes, nchanges, events, nevents, 0, &patience);
    refuse_unseen(n);
    return n;
}
#else
#include <sys/epoll.h>
#include <sys/syscall.h>

int epoll_create1(int flags) {
    hold_maker();
    return (int)syscall(SYS_epoll_create1, flags);
}

int epoll_wait(int epfd, struct epoll_event *events, int maxevents, int timeout) {
    int patient = !atomic_load(&seen);
    int n = (int)syscall(SYS_epoll_pwait, epfd, events, maxevents, patient ? PATIENCE_MS : timeout, NULL, 8);
    if (patient) {
        refuse_unseen(n);
    }
    return n;
}
#endif
