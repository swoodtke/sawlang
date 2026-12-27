// An offload provider whose call runs where it starts: the
// `__saw_rt_offload_*` seams of runtime/ABI.md over one hart, which has no
// thread to run a blocking call on. `start` copies the argument slots, as a
// provider must, since the caller's are not kept for the call's thread, and
// hands the copy to the compiler's thunk at once; the job is done before
// `start` returns, so a task that offloads never parks (SL-1464).
//
// A slot is a word of the target and `argc` counts slots, so this file reads
// the record the thunk reads, at a word's alignment and no more.

typedef long word;

#define JOBS 8
#define SLOTS 24

struct job {
    word slots[SLOTS];
    word result;
    int live;
};

static struct job jobs[JOBS];

word __saw_rt_offload_start(word fn, word argp, word argc, word *job_out) {
    if (argc > SLOTS) return -1;
    for (int i = 0; i < JOBS; i++) {
        struct job *j = &jobs[i];
        if (j->live) continue;
        const word *from = (const word *)argp;
        for (word k = 0; k < argc; k++) j->slots[k] = from[k];
        j->live = 1;
        j->result = ((word (*)(word))fn)(argc > 0 ? (word)j->slots : 0);
        *job_out = (word)j;
        return 0;
    }
    return -1;
}

word __saw_rt_offload_done(word job) {
    (void)job;
    return 1;
}

word __saw_rt_offload_pipe_fd(word job) {
    (void)job;
    return -1;
}

// What the executor's descriptor arming links against; a job that is done
// from the start parks on none.
word __saw_rt_reactor_register(word r, word fd, word write, word token) {
    (void)r; (void)fd; (void)write; (void)token;
    return 0;
}

void __saw_rt_reactor_unregister(word r, word fd, word write) {
    (void)r; (void)fd; (void)write;
}

word __saw_rt_offload_take(word job) {
    struct job *j = (struct job *)job;
    j->live = 0;
    return j->result;
}
