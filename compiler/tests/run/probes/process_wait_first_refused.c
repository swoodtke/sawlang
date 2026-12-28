/* The C side of process_wait_first_refused.saw: a limit on open files that the
   next open reaches, and the processor time this process has used. */
#include <sys/resource.h>
#include <sys/time.h>
#include <unistd.h>

static struct rlimit saved;

/* Lowers the limit on open files to the lowest number that is free, so every
   open after it is refused. Returns 0, or -1 when it could not. */
int probe_refuse_descriptors(void) {
    int spare = dup(0);
    if (spare < 0 || getrlimit(RLIMIT_NOFILE, &saved) != 0) {
        return -1;
    }
    close(spare);
    struct rlimit lowered = saved;
    lowered.rlim_cur = (rlim_t)spare;
    return setrlimit(RLIMIT_NOFILE, &lowered);
}

/* Gives the limit back. */
int probe_allow_descriptors(void) {
    return setrlimit(RLIMIT_NOFILE, &saved);
}

/* The processor time of every thread of this process, in microseconds. */
long long probe_processor_microseconds(void) {
    struct rusage used;
    if (getrusage(RUSAGE_SELF, &used) != 0) {
        return -1;
    }
    return ((long long)used.ru_utime.tv_sec + used.ru_stime.tv_sec) * 1000000LL + used.ru_utime.tv_usec + used.ru_stime.tv_usec;
}
