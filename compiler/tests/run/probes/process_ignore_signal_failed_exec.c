/* The C half of process_ignore_signal_failed_exec.saw: whether this process has a child it has
 * not reaped. */
#include <errno.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

/* The id of a child of this process that has ended and is not reaped, 0 when it has no child at
 * all, and -1 when one still runs after two seconds. Reaps what it finds. */
long probe_unreaped_child(void) {
    struct timespec tick = {0, 1000000};
    for (int look = 0; look < 2000; look++) {
        int status;
        pid_t got = waitpid(-1, &status, WNOHANG);
        if (got > 0) return (long)got;
        if (got < 0) return errno == ECHILD ? 0 : -1;
        nanosleep(&tick, NULL);
    }
    return -1;
}
