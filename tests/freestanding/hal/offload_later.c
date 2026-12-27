// An offload provider whose call runs after `start` has returned: the
// `__saw_rt_offload_*` seams of runtime/ABI.md over one hart, which has no
// other thread, so the executor's own check of the job is the other context.
// `start` copies the argument slots and then overwrites the caller's, as a
// caller's stack temporary would be gone by the time a worker thread reads
// them; the first `done` answers not yet (the task parks), and the second
// runs the compiler's thunk on the copy and answers done (SL-1464).
//
// A slot is a word of the target and `argc` counts slots, so this file reads
// the record the thunk reads, at a word's alignment and no more.

typedef long word;

#define JOBS 8
#define SLOTS 24
#define SCRIBBLE 0x5A5A5A5A

struct job {
    word slots[SLOTS];
    word argc;
    word fn;
    word result;
    int asked;
    int live;
};

static struct job jobs[JOBS];

word __saw_rt_offload_start(word fn, word argp, word argc, word *job_out) {
    if (argc > SLOTS) return -1;
    for (int i = 0; i < JOBS; i++) {
        struct job *j = &jobs[i];
        if (j->live) continue;
        word *from = (word *)argp;
        for (word k = 0; k < argc; k++) j->slots[k] = from[k];
        for (word k = 0; k < argc; k++) from[k] = SCRIBBLE;
        j->argc = argc;
        j->fn = fn;
        j->asked = 0;
        j->live = 1;
        *job_out = (word)j;
        return 0;
    }
    return -1;
}

word __saw_rt_offload_done(word job) {
    struct job *j = (struct job *)job;
    j->asked++;
    if (j->asked < 2) return 0;
    if (j->asked == 2) j->result = ((word (*)(word))j->fn)(j->argc > 0 ? (word)j->slots : 0);
    return 1;
}

word __saw_rt_offload_pipe_fd(word job) {
    (void)job;
    return -1;
}

void __saw_rt_reactor_wake(word r);

// The park arms the job's descriptor, which here is no descriptor: a wake
// stands in for the event a worker's end would raise, so the executor's next
// poll returns and it asks whether the job is done.
word __saw_rt_reactor_register(word r, word fd, word write, word token) {
    (void)fd; (void)write; (void)token;
    __saw_rt_reactor_wake(r);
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
