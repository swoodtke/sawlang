/* The C side of stack_overflow_message.saw: how much of a thread's stack is
   left, waits a signal is sent into, and overflows no Saw frame makes. */
#ifdef __linux__
#define _GNU_SOURCE
#endif
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>

/* The bytes between this frame and the low end of the calling thread's
   stack. */
__attribute__((noinline)) int64_t probe_stack_left(void) {
    char here;
#ifdef __APPLE__
    char *low = (char *)pthread_get_stackaddr_np(pthread_self()) - pthread_get_stacksize_np(pthread_self());
#else
    pthread_attr_t attr;
    void *low;
    size_t size;
    if (pthread_getattr_np(pthread_self(), &attr) != 0) abort();
    pthread_attr_getstack(&attr, &low, &size);
    pthread_attr_destroy(&attr);
#endif
    return &here - (char *)low;
}

static void *measure(void *out) {
    *(int64_t *)out = probe_stack_left();
    return NULL;
}

static void in_a_plain_thread(void *(*body)(void *), void *out) {
    pthread_t t;
    if (pthread_create(&t, NULL, body, out) != 0) abort();
    pthread_join(t, NULL);
}

/* What `probe_stack_left` answers at the start of a thread made with
   `pthread_create`'s defaults. */
int64_t probe_plain_stack_left(void) {
    int64_t left = 0;
    in_a_plain_thread(measure, &left);
    return left;
}

static volatile int sink;

__attribute__((noinline)) static int c_descend(int n) {
    volatile char kept[64];
    if (n < 0) return 0;
    kept[0] = (char)n;
    sink = c_descend(n + 1) + kept[0];
    return sink;
}

int32_t probe_c_overflow(int32_t n) {
    return c_descend(n);
}

static void *overflowing(void *unused) {
    (void)unused;
    c_descend(0);
    return NULL;
}

void probe_c_thread_overflow(void) {
    in_a_plain_thread(overflowing, NULL);
}

/* Says so on standard output, then waits for a signal. */
void probe_wait(void) {
    puts("ready");
    fflush(stdout);
    alarm(60);
    for (;;) pause();
}

/* The same, while touching fresh pages: the kernel serves a page fault every
   few instructions, so the last one it recorded is recent when the signal
   comes. */
void probe_wait_faulting(void) {
    const size_t size = 1 << 20;
    puts("ready");
    fflush(stdout);
    alarm(60);
    for (;;) {
        char *p = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0);
        for (size_t i = 0; i < size; i += 4096) p[i] = 1;
        munmap(p, size);
    }
}

/* Makes standard error a pipe whose reader has gone. */
void probe_error_to_broken_pipe(void) {
    int ends[2];
    if (pipe(ends) != 0) abort();
    close(ends[0]);
    dup2(ends[1], 2);
    close(ends[1]);
}
