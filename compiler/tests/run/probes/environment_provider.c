/* The C half of environment_provider.saw and unsupported_provider.saw: the blocking-extern
 * offload, which Saw cannot write since it cannot call the thunk's function pointer. Each call
 * runs on the caller's thread, to its end, before `start` returns, so a job is done at once and
 * nothing parks. */
#include <stdlib.h>
#include <unistd.h>

struct job {
    long result;
    int pipe_r;
    int pipe_w;
};

long provider_offload_start(long (*fn)(long), long argp, long argc, long *job_out) {
    struct job *job = malloc(sizeof *job);
    if (!job) return -15; /* Exhausted */
    int fds[2];
    if (pipe(fds) != 0) {
        free(job);
        return -15;
    }
    job->pipe_r = fds[0];
    job->pipe_w = fds[1];
    job->result = fn(argp);
    *job_out = (long)job;
    return 0;
}

long provider_offload_done(long job) { (void)job; return 1; }

long provider_offload_pipe_fd(long job) { return ((struct job *)job)->pipe_r; }

long provider_offload_take(long job) {
    struct job *j = (struct job *)job;
    long result = j->result;
    close(j->pipe_r);
    close(j->pipe_w);
    free(j);
    return result;
}
