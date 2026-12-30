/* The C side of process_wait_change.saw and its thread-context twin: what process_change_seam.c waits for, and the
   disposition of SIGCHLD, which the waits for a change must never set. */
#include "process_change_seam.c"

/* The address of SIGCHLD's handler, 0 for the default. */
long probe_chld_handler(void) {
    struct sigaction now;
    if (sigaction(SIGCHLD, NULL, &now) != 0) return -1;
    return (long)now.sa_handler;
}

/* SIGCHLD's flags: SA_NOCLDSTOP and the rest, which C code may have set. */
long probe_chld_flags(void) {
    struct sigaction now;
    if (sigaction(SIGCHLD, NULL, &now) != 0) return -1;
    return now.sa_flags;
}
