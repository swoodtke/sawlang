/* The C half of runtime_seams_output_lock.saw: threads that hold, claim and try the output lock, a
 * stand-in for `ftrylockfile` that makes one thread's attempts fail while the lock is free, the
 * capture of what is written to standard output, and the descriptors `isatty` is asked about. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#ifdef __APPLE__
#include <util.h>
#else
#include <pty.h>
#endif

long __saw_rt_output_try_lock(void);
void __saw_rt_output_lock(void);
void __saw_rt_output_unlock(void);
long __saw_rt_write(const char *ptr, size_t len);

static void nap(long ms) {
    struct timespec t = {ms / 1000, (ms % 1000) * 1000000};
    nanosleep(&t, NULL);
}

/* The thread whose `ftrylockfile` always answers busy, though nobody holds the lock. */
static _Atomic pthread_t denied;
static _Atomic int denied_set;

int ftrylockfile(FILE *stream) {
    static int (*real)(FILE *);
    if (!real) real = (int (*)(FILE *))dlsym(RTLD_NEXT, "ftrylockfile");
    if (atomic_load(&denied_set) && pthread_equal(atomic_load(&denied), pthread_self())) return 1;
    return real(stream);
}

/* A thread that holds the output lock until `probe_hold_end`. */
static pthread_t holder;
static atomic_int holding, release;
static void *hold(void *unused) {
    (void)unused;
    __saw_rt_output_lock();
    atomic_store(&holding, 1);
    while (!atomic_load(&release)) nap(1);
    __saw_rt_output_unlock();
    return NULL;
}
void probe_hold_start(void) {
    atomic_store(&holding, 0);
    atomic_store(&release, 0);
    pthread_create(&holder, NULL, hold, NULL);
    while (!atomic_load(&holding)) nap(1);
}
void probe_hold_end(void) {
    atomic_store(&release, 1);
    pthread_join(holder, NULL);
}

/* A thread that claims the lock while the lock is free but its own attempts are refused, so the
 * claim stays outstanding for the second the claimer waits. */
static pthread_t claimer;
static atomic_int claiming;
static void *claim(void *unused) {
    (void)unused;
    atomic_store(&denied, pthread_self());
    atomic_store(&denied_set, 1);
    atomic_store(&claiming, 1);
    __saw_rt_output_lock();
    __saw_rt_output_unlock();
    atomic_store(&denied_set, 0);
    return NULL;
}
void probe_claim_start(void) {
    atomic_store(&claiming, 0);
    pthread_create(&claimer, NULL, claim, NULL);
    while (!atomic_load(&claiming)) nap(1);
    nap(30);
}
void probe_claim_end(void) { pthread_join(claimer, NULL); }

/* Takes and gives back the lock from another thread, once: whether it was taken. */
static atomic_long other_took;
static void *take(void *unused) {
    (void)unused;
    long got = __saw_rt_output_try_lock();
    if (got) __saw_rt_output_unlock();
    atomic_store(&other_took, got);
    return NULL;
}
long probe_other_thread_takes(void) {
    pthread_t t;
    pthread_create(&t, NULL, take, NULL);
    pthread_join(t, NULL);
    return atomic_load(&other_took);
}

/* A thread that, each time it gets the lock by a try, writes "ab" and "cd\n" in two writes with a
 * pause between: a `print` that lands inside shows as a broken pair. */
static pthread_t tryer;
static atomic_int tryer_stop;
static atomic_long tryer_took;
static void *try_and_write(void *unused) {
    (void)unused;
    while (!atomic_load(&tryer_stop)) {
        if (__saw_rt_output_try_lock()) {
            __saw_rt_write("ab", 2);
            nap(1);
            __saw_rt_write("cd\n", 3);
            __saw_rt_output_unlock();
            atomic_fetch_add(&tryer_took, 1);
        }
        /* A caller that looks again shortly, as a task does: a try held and retried in a tight loop
         * is a claim that never ends, and a plain write waits for it. */
        nap(2);
    }
    return NULL;
}
static int saved_stdout = -1;
static char capture_path[64];
void probe_capture_start(void) {
    fflush(stdout);
    saved_stdout = dup(1);
    snprintf(capture_path, sizeof capture_path, "/tmp/saw_output_lock_%d", (int)getpid());
    int fd = open(capture_path, O_CREAT | O_TRUNC | O_RDWR, 0600);
    dup2(fd, 1);
    close(fd);
    atomic_store(&tryer_stop, 0);
    atomic_store(&tryer_took, 0);
    pthread_create(&tryer, NULL, try_and_write, NULL);
}

/* Ends the capture; how many lines are neither "ab" "cd" together nor a whole line of the main
 * thread's "main line". Sets `probe_tries` to how many times the thread had the lock. */
long probe_capture_end(void) {
    atomic_store(&tryer_stop, 1);
    pthread_join(tryer, NULL);
    fflush(stdout);
    dup2(saved_stdout, 1);
    close(saved_stdout);
    FILE *f = fopen(capture_path, "r");
    char line[256];
    long bad = 0;
    while (f && fgets(line, sizeof line, f)) {
        if (strcmp(line, "abcd\n") != 0 && strcmp(line, "main line\n") != 0) bad++;
    }
    if (f) fclose(f);
    unlink(capture_path);
    return bad;
}
void probe_nap(long ms) { nap(ms); }
long probe_tries(void) { return atomic_load(&tryer_took); }

/* Descriptors for `isatty`: a pseudo-terminal's slave end, a pipe, a regular file and a closed one. */
long probe_terminal(void) {
    int master, slave;
    return openpty(&master, &slave, NULL, NULL, NULL) == 0 ? slave : -1;
}
long probe_pipe(void) {
    int ends[2];
    return pipe(ends) == 0 ? ends[0] : -1;
}
long probe_file(void) {
    char path[64];
    snprintf(path, sizeof path, "/tmp/saw_output_lock_f_%d", (int)getpid());
    int fd = open(path, O_CREAT | O_RDWR, 0600);
    unlink(path);
    return fd;
}
long probe_closed(void) {
    int fd = open("/dev/null", O_RDONLY);
    close(fd);
    return fd;
}
