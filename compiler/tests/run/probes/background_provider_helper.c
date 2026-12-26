/* The C side of the hosted runtime provider the `background_provider_*` probes
   run on: the seams whose work a Saw body cannot write (a thread's start
   routine, a lock over a word, a reactor shared by threads), and the threads
   that std did not make. Each seam has a Saw function around it in
   `background_provider_seams.saw`. */
#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

/* What the program under test exports: the body of the thread std did not make,
   and the hook that thread runs as it ends. A program exports the ones it
   uses, and these weak definitions stand for the others; the third is called
   inside the clock seam. */
__attribute__((weak)) void probe_c_thread_body(void) {}
__attribute__((weak)) void probe_thread_end_hook(void) {}
__attribute__((weak)) void probe_seam_hook(void) {}

long probe_clock_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (long)ts.tv_sec * 1000000000L + ts.tv_nsec;
}

/* ---- threads -------------------------------------------------------- */

long probe_thread_spawn(long entry, void *env, long *handle_out) {
    pthread_t t;
    int rc = pthread_create(&t, NULL, (void *(*)(void *))entry, env);
    if (rc != 0) {
        return -15L; /* Exhausted */
    }
    *handle_out = (long)t;
    return 0;
}

/* The detach handshake of runtime/ABI.md: the control block's state word is at
   two words. */
long probe_thread_detach(void *ctrl) {
    unsigned char *cb = (unsigned char *)ctrl;
    pthread_t t;
    memcpy(&t, cb, sizeof(pthread_t));
    pthread_detach(t);
    long *state = (long *)(void *)(cb + 2 * sizeof(void *));
    long prev = __atomic_exchange_n(state, (long)0, __ATOMIC_ACQ_REL);
    return prev < 0 ? 1 : 0;
}

long probe_thread_identity(void) {
    return (long)pthread_self() | 1;
}

/* ---- the one-word lock: a spin lock on the word's low four bytes ----- */

void probe_lock_acquire(void *state) {
    uint32_t *word = (uint32_t *)state;
    for (;;) {
        uint32_t expected = 0;
        if (__atomic_compare_exchange_n(word, &expected, 1u, 0, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)) {
            return;
        }
        sched_yield();
    }
}

void probe_lock_release(void *state) {
    __atomic_store_n((uint32_t *)state, 0u, __ATOMIC_RELEASE);
}

long probe_lock_try_acquire(void *state) {
    uint32_t expected = 0;
    return __atomic_compare_exchange_n((uint32_t *)state, &expected, 1u, 0, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST)
               ? 1 : 0;
}

/* ---- a reactor with no descriptors, only the wake ---------------------
   A wake is state, not an edge, and rouses every poller: the poller that
   consumes it leaves it set while another is still blocked. */

typedef struct {
    pthread_mutex_t lock;
    pthread_cond_t cond;
    int woken;
    int pollers;
} Reactor;

long probe_reactor_create(long *out) {
    Reactor *r = calloc(1, sizeof(Reactor));
    if (r == NULL) {
        return -15L;
    }
    pthread_mutex_init(&r->lock, NULL);
    pthread_condattr_t attr;
    pthread_condattr_init(&attr);
#ifndef __APPLE__
    pthread_condattr_setclock(&attr, CLOCK_MONOTONIC);
#endif
    pthread_cond_init(&r->cond, &attr);
    *out = (long)r;
    return 0;
}

void probe_reactor_destroy(long handle) {
    Reactor *r = (Reactor *)handle;
    pthread_mutex_destroy(&r->lock);
    pthread_cond_destroy(&r->cond);
    free(r);
}

void probe_reactor_wake(long handle) {
    Reactor *r = (Reactor *)handle;
    pthread_mutex_lock(&r->lock);
    r->woken = 1;
    pthread_cond_broadcast(&r->cond);
    pthread_mutex_unlock(&r->lock);
}

long probe_reactor_poll(long handle, long timeout_ms) {
    Reactor *r = (Reactor *)handle;
    pthread_mutex_lock(&r->lock);
    if (!r->woken && timeout_ms != 0) {
        r->pollers += 1;
        struct timespec deadline;
        if (timeout_ms > 0) {
#ifdef __APPLE__
            clock_gettime(CLOCK_REALTIME, &deadline);
#else
            clock_gettime(CLOCK_MONOTONIC, &deadline);
#endif
            deadline.tv_sec += timeout_ms / 1000;
            deadline.tv_nsec += (timeout_ms % 1000) * 1000000L;
            if (deadline.tv_nsec >= 1000000000L) {
                deadline.tv_sec += 1;
                deadline.tv_nsec -= 1000000000L;
            }
        }
        while (!r->woken) {
            if (timeout_ms < 0) {
                pthread_cond_wait(&r->cond, &r->lock);
            } else if (pthread_cond_timedwait(&r->cond, &r->lock, &deadline) != 0) {
                break;
            }
        }
        r->pollers -= 1;
    }
    long events = 0;
    if (r->woken) {
        events = 1;
        if (r->pollers == 0) {
            r->woken = 0;
        } else {
            pthread_cond_broadcast(&r->cond);
        }
    }
    pthread_mutex_unlock(&r->lock);
    return events;
}

/* ---- events: a number is set once and waited for, never slept on ------ */

#define EVENTS 16
static pthread_mutex_t event_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t event_cond = PTHREAD_COND_INITIALIZER;
static int event_set[EVENTS];

void probe_event_set(long n) {
    pthread_mutex_lock(&event_lock);
    event_set[n] = 1;
    pthread_cond_broadcast(&event_cond);
    pthread_mutex_unlock(&event_lock);
}

void probe_event_wait(long n) {
    pthread_mutex_lock(&event_lock);
    while (!event_set[n]) {
        pthread_cond_wait(&event_cond, &event_lock);
    }
    pthread_mutex_unlock(&event_lock);
}

/* ---- a hook that runs as a thread ends, after everything std does ----- */

static pthread_key_t hook_key;
static pthread_once_t hook_once = PTHREAD_ONCE_INIT;

static void run_hook(void *value) {
    (void)value;
    probe_thread_end_hook();
}

static void make_hook_key(void) {
    pthread_key_create(&hook_key, run_hook);
}

/* The calling thread runs `probe_thread_end_hook` once its start routine has
   returned and std has ended it. */
void probe_arm_hook(void) {
    pthread_once(&hook_once, make_hook_key);
    pthread_setspecific(hook_key, (void *)1);
}

/* ---- threads that std did not make ----------------------------------- */

static void *c_thread_start(void *arg) {
    (void)arg;
    probe_c_thread_body();
    return NULL;
}

/* Runs `probe_c_thread_body` on a thread std did not make, and waits for it to
   end: the thread's close and its end are the program's own, in that body. */
void probe_run_c_thread(void) {
    pthread_t t;
    pthread_create(&t, NULL, c_thread_start, NULL);
    pthread_join(t, NULL);
}

/* The same, left running: the thread ends when the program is told, by
   `probe_c_thread_join`. */
static pthread_t started;

void probe_start_c_thread(void) {
    pthread_create(&started, NULL, c_thread_start, NULL);
}

void probe_c_thread_join(void) {
    pthread_join(started, NULL);
}

/* `rt.pthread` classifies a refused pthread call through the runtime's own
   table of error codes, which is C in sawc's runtime; one tag does for a
   provider no probe makes refuse. */
long __saw_classify_code(int code) {
    (void)code;
    return 1;
}
