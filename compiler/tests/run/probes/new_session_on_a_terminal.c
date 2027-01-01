/* The C half of new_session_on_a_terminal.saw: the stand-in for the call that starts the program, which holds
 * a child between taking its terminal and being the program, and the thread that types a key at the terminal's
 * keyboard meanwhile. Nothing here signals a process. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

void probe_alarm(long seconds) { alarm((unsigned)seconds); }

static volatile long exec_hold_ms;

void probe_hold_exec(long ms) { exec_hold_ms = ms; }

/* The stand-in. The launch's child makes the call after its session has taken the terminal and its signals are
 * open: while it holds the call the child is in front of the terminal and is not the program yet. Everything it
 * calls is safe between `fork` and `execve`. */
int execve(const char *path, char *const argv[], char *const envp[]) {
    long ms = exec_hold_ms;
    if (ms > 0) {
        struct timespec t = {ms / 1000, (ms % 1000) * 1000000L};
        while (nanosleep(&t, &t) != 0 && errno == EINTR) {}
    }
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    return (int)syscall(SYS_execve, path, argv, envp);
#pragma clang diagnostic pop
}

/* The number of a descriptor of this process that is the master of a pseudo-terminal, or -1. */
static int master_number(void) {
    for (int fd = 3; fd < 256; fd++) {
        char name[128];
#ifdef __APPLE__
        if (ioctl(fd, TIOCPTYGNAME, name) == 0) return fd;
#else
        if (ptsname_r(fd, name, sizeof name) == 0) return fd;
#endif
    }
    return -1;
}

static long typed_keys;
static long typing_delay_ms;
static char typing_key;

static void *typist(void *unused) {
    (void)unused;
    int master = master_number();
    struct timespec t = {typing_delay_ms / 1000, (typing_delay_ms % 1000) * 1000000L};
    while (nanosleep(&t, &t) != 0 && errno == EINTR) {}
    if (master >= 0 && write(master, &typing_key, 1) == 1) __atomic_add_fetch(&typed_keys, 1, __ATOMIC_SEQ_CST);
    return NULL;
}

/* Types `key` at the keyboard of the pseudo-terminal this process holds, `delay_ms` from now, from a thread of its
 * own, and the number of keys typed so far is `probe_typed`. */
void probe_type_later(long delay_ms, long key) {
    typing_delay_ms = delay_ms;
    typing_key = (char)key;
    pthread_t thread;
    if (pthread_create(&thread, NULL, typist, NULL) == 0) pthread_detach(thread);
}

long probe_typed(void) { return __atomic_load_n(&typed_keys, __ATOMIC_SEQ_CST); }
