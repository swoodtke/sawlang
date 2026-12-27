/* The C half of process_identity.saw: what the C library says of this process, the twin of
 * `Process.identity`, one word at a time in the order of its fields. */
#include <unistd.h>

long probe_twin(long which) {
    switch (which) {
    case 0: return getpid();
    case 1: return getppid();
    case 2: return getpgrp();
    case 3: return getsid(0);
    case 4: return getuid();
    case 5: return geteuid();
    case 6: return getgid();
    case 7: return getegid();
    default: return -1;
    }
}

/* The process group of the process `pid`, or -1. */
long probe_group_of(long pid) { return getpgid((pid_t)pid); }
