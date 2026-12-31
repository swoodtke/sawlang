/* The C half of runtime_seams_panic_begins.saw. Each scenario runs this program again as a child, with
 * the standard error and the terminal it names, judges how the child ends and what it wrote, and
 * kills a child that outlives the limit. Nothing here asserts a time but that limit.
 *
 * The standard error is a pipe nobody reads until the scenario says so (its read end is held here), a
 * pipe read promptly, a pipe read in pieces every 100 ms, a pipe whose reader is away for a while and
 * then reads all, or a file. The terminal is a pseudo-terminal of the probe's own, whose slave is the
 * child's standard input.
 *
 * `ftrylockfile` is stood in for: a thread the child labels says each try on the output lock to its
 * parent, one letter a try, so the scenarios count the claims a panic makes without a clock. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include "probe_signal.h"
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>
#ifdef __APPLE__
#include <mach-o/dyld.h>
#include <util.h>
#else
#include <pty.h>
#endif

extern char **environ;

/* The child's longest life, in milliseconds. */
#define LIMIT_MS 20000
/* A slow reader takes this much each time, every PIECE_PAUSE_MS. */
#define PIECE 8192
#define PIECE_PAUSE_MS 100
/* A reader that is away reads nothing for this long after the child starts, then reads all. */
#define AWAY_MS 1500
/* The text of a scenario that calls the seams itself is the pipe's capacity and this many pieces. */
#define EXCESS_PIECES 3
#define BIG_MAX (1 << 20)

static const char *self_path(void) {
    static char path[4096];
#ifdef __APPLE__
    uint32_t size = sizeof path;
    if (_NSGetExecutablePath(path, &size) != 0) return NULL;
#else
    ssize_t n = readlink("/proc/self/exe", path, sizeof path - 1);
    if (n < 0) return NULL;
    path[n] = 0;
#endif
    return path;
}

static void pause_ms(long ms) {
    struct timespec t = {ms / 1000, (ms % 1000) * 1000000};
    nanosleep(&t, NULL);
}

static long now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

/* The child's side. */

static char big[BIG_MAX];

/* `length` bytes of a pattern a reader can check by position. */
const char *probe_big(long length) {
    if (length > BIG_MAX) length = BIG_MAX;
    for (long i = 0; i < length; i++) big[i] = (char)('a' + i % 26);
    return big;
}

/* The child says `byte` to its parent on descriptor 4, which only some scenarios give it. */
void probe_note(long byte) {
    char c = (char)byte;
    if (fcntl(4, F_GETFD) < 0) return;
    if (write(4, &c, 1) != 1) _exit(99);
}

void probe_nap(long ms) { pause_ms(ms); }

/* The label of the calling thread, 0 for none: a try on the output lock by a labelled thread is said
 * to the parent as the letter 'A' plus the label. */
static _Thread_local int label;

void probe_label(long which) { label = (int)which; }

int ftrylockfile(FILE *stream) {
    static int (*real)(FILE *);
    if (!real) real = (int (*)(FILE *))dlsym(RTLD_NEXT, "ftrylockfile");
    if (label > 0 && stream == stdout) {
        char c = (char)('A' + label);
        (void)!write(4, &c, 1);
    }
    return real(stream);
}

/* The parent's side. */

enum reader { UNREAD, PROMPT, SLOW, AWAY, FILE_ };

struct run {
    int master, slave;      /* the terminal's two ends, held here; -1 for none */
    int errors[2];          /* the child's standard error: read end, write end */
    int notes[2];
    pid_t child;
    enum reader reader;
    long away_until;
    char path[64];
    char *got;              /* what was read from the standard error */
    long got_len, got_cap;
    int status;
    int ended;
    int failed;
    const char *name;
};

static void fail(struct run *r, const char *what, long a, long b) {
    if (!r->failed) fprintf(stderr, "scenario %s: %s (%ld, %ld)\n", r->name, what, a, b);
    r->failed = 1;
}

/* The bytes a pipe holds before a write to it blocks, found with a pipe of its own. */
static long pipe_capacity(void) {
    int ends[2];
    if (pipe(ends) != 0) return -1;
    fcntl(ends[1], F_SETFL, O_NONBLOCK);
    long total = 0;
    char chunk[512];
    memset(chunk, 'x', sizeof chunk);
    for (;;) {
        ssize_t n = write(ends[1], chunk, sizeof chunk);
        if (n <= 0) break;
        total += n;
    }
    close(ends[0]);
    close(ends[1]);
    return total;
}

static void keep(struct run *r, const char *bytes, long n) {
    if (r->got_len + n > r->got_cap) {
        r->got_cap = (r->got_len + n) * 2 + 4096;
        r->got = realloc(r->got, (size_t)r->got_cap);
    }
    memcpy(r->got + r->got_len, bytes, (size_t)n);
    r->got_len += n;
}

/* Reads what the pipe holds now, at most `most` bytes, without waiting. */
static void read_some(struct run *r, long most) {
    char chunk[PIECE];
    while (most > 0) {
        struct pollfd p = {.fd = r->errors[0], .events = POLLIN};
        if (poll(&p, 1, 0) <= 0 || !(p.revents & POLLIN)) return;
        ssize_t n = read(r->errors[0], chunk, most < (long)sizeof chunk ? (size_t)most : sizeof chunk);
        if (n <= 0) return;
        keep(r, chunk, n);
        most -= n;
    }
}

/* Starts the child in `mode` with `length` as its text's length. */
static int start(struct run *r, const char *name, const char *mode, long length, int terminal, enum reader reader) {
    memset(r, 0, sizeof *r);
    r->name = name;
    r->reader = reader;
    r->master = r->slave = -1;
    r->errors[0] = r->errors[1] = r->notes[0] = r->notes[1] = -1;
    if (terminal && openpty(&r->master, &r->slave, NULL, NULL, NULL) != 0) return -1;
    if (reader == FILE_) {
        snprintf(r->path, sizeof r->path, "/tmp/saw_panic_begins_%d", (int)getpid());
        r->errors[1] = open(r->path, O_CREAT | O_TRUNC | O_RDWR, 0600);
        if (r->errors[1] < 0) return -1;
    } else if (pipe(r->errors) != 0) {
        return -1;
    }
    if (pipe(r->notes) != 0) return -1;
    for (int k = 0; k < 2; k++) {
        if (r->errors[k] >= 0) fcntl(r->errors[k], F_SETFD, FD_CLOEXEC);
        fcntl(r->notes[k], F_SETFD, FD_CLOEXEC);
    }
    if (r->master >= 0) {
        fcntl(r->master, F_SETFD, FD_CLOEXEC);
        fcntl(r->slave, F_SETFD, FD_CLOEXEC);
    }
    char count[24];
    snprintf(count, sizeof count, "%ld", length);
    const char *self = self_path();
    char *const arguments[] = {(char *)self, "child", (char *)mode, count, NULL};
    posix_spawn_file_actions_t actions;
    posix_spawn_file_actions_init(&actions);
    if (r->slave >= 0) posix_spawn_file_actions_adddup2(&actions, r->slave, 0);
    posix_spawn_file_actions_adddup2(&actions, r->errors[1], 2);
    posix_spawn_file_actions_adddup2(&actions, r->notes[1], 4);
    /* The child's standard output is the null device: a report of a task may write to it. */
    posix_spawn_file_actions_addopen(&actions, 1, "/dev/null", O_WRONLY, 0);
    r->away_until = now_ms() + AWAY_MS;
    int rc = posix_spawn(&r->child, self, &actions, NULL, arguments, environ);
    posix_spawn_file_actions_destroy(&actions);
    close(r->errors[1]);
    r->errors[1] = -1;
    close(r->notes[1]);
    r->notes[1] = -1;
    return rc == 0 ? 0 : -1;
}

/* Waits for the child to end, reading as the scenario's reader does, and kills it at the limit. */
static void wait_end(struct run *r) {
    long deadline = now_ms() + LIMIT_MS;
    long next_piece = 0;
    while (!r->failed && !r->ended) {
        int status;
        pid_t done = waitpid(r->child, &status, WNOHANG);
        if (done == r->child) {
            r->ended = 1;
            r->status = status;
            break;
        }
        if (r->reader == PROMPT) read_some(r, PIECE);
        if (r->reader == AWAY && now_ms() >= r->away_until) read_some(r, PIECE);
        if (r->reader == SLOW && now_ms() >= next_piece) {
            read_some(r, PIECE);
            next_piece = now_ms() + PIECE_PAUSE_MS;
        }
        if (now_ms() > deadline) {
            probe_signal_child(r->child, SIGKILL);
            waitpid(r->child, &status, 0);
            r->ended = 1;
            fail(r, "the child did not end within the limit", LIMIT_MS, 0);
            return;
        }
        pause_ms(5);
    }
}

/* What the child's standard error holds once it has ended: the rest of the pipe, or the file. */
static void read_rest(struct run *r) {
    if (r->reader == FILE_) {
        FILE *f = fopen(r->path, "r");
        char chunk[4096];
        size_t n;
        while (f && (n = fread(chunk, 1, sizeof chunk, f)) > 0) keep(r, chunk, (long)n);
        if (f) fclose(f);
        unlink(r->path);
        return;
    }
    for (;;) {
        long before = r->got_len;
        read_some(r, 1 << 20);
        if (r->got_len == before) break;
    }
}

static int ended_by(struct run *r, int sig) { return r->ended && WIFSIGNALED(r->status) && WTERMSIG(r->status) == sig; }

static void expect_abort(struct run *r) {
    if (!r->failed && !ended_by(r, SIGABRT))
        fail(r, "the child did not end by abort", r->status, 0);
}

/* Whether the terminal behind `fd` is cooked, as a program that never made it raw leaves it. */
static int cooked(int fd) {
    struct termios t;
    if (tcgetattr(fd, &t) != 0) return 0;
    return (t.c_lflag & ICANON) && (t.c_lflag & ECHO);
}

static void expect_cooked(struct run *r) {
    if (!r->failed && !cooked(r->slave)) fail(r, "the terminal is raw", 0, 0);
}

/* Waits, without a bound but the limit, until the terminal is cooked while nobody reads. */
static void wait_cooked(struct run *r) {
    long deadline = now_ms() + LIMIT_MS;
    while (!r->failed && !cooked(r->slave)) {
        if (now_ms() > deadline) fail(r, "the terminal stayed raw", LIMIT_MS, 0);
        pause_ms(5);
    }
}

/* Waits for the child's note, which comes after its begin returns. */
static void wait_note(struct run *r) {
    struct pollfd p = {.fd = r->notes[0], .events = POLLIN};
    char c = 0;
    if (poll(&p, 1, LIMIT_MS) <= 0 || read(r->notes[0], &c, 1) != 1) fail(r, "no note from the child", 0, 0);
}

static void expect_whole(struct run *r, long length) {
    if (r->failed) return;
    if (r->got_len != length) { fail(r, "the text is not whole", r->got_len, length); return; }
    for (long i = 0; i < length; i++)
        if (r->got[i] != (char)('a' + i % 26)) { fail(r, "the text is not as written", i, 0); return; }
}

/* The text of a panic that follows `length` bytes of other output: the pattern, then the message. */
#define MESSAGE "the panic's message, one line of about ninety bytes, written to standard error as std does\n"

static void expect_whole_after(struct run *r, long length) {
    long total = length + (long)strlen(MESSAGE);
    if (r->failed) return;
    if (r->got_len != total) { fail(r, "the text is not whole", r->got_len, total); return; }
    for (long i = 0; i < length; i++)
        if (r->got[i] != (char)('a' + i % 26)) { fail(r, "the text is not as written", i, 0); return; }
    if (memcmp(r->got + length, MESSAGE, strlen(MESSAGE)) != 0) fail(r, "the message is not there", length, 0);
}

static void expect_contains(struct run *r, const char *text) {
    if (!r->failed && !memmem(r->got, (size_t)r->got_len, text, strlen(text)))
        fail(r, "the text is not in standard error", r->got_len, 0);
}

/* The tries on the output lock the labelled threads said, by label: `counts[1]` for label 1. */
static void read_tries(struct run *r, long counts[8]) {
    char c;
    memset(counts, 0, 8 * sizeof counts[0]);
    while (read(r->notes[0], &c, 1) == 1)
        if (c > 'A' && c < 'A' + 8) counts[c - 'A']++;
}

static long finish(struct run *r) {
    if (r->ended == 0 && r->child > 0) {
        probe_signal_child(r->child, SIGKILL);
        waitpid(r->child, NULL, 0);
    }
    free(r->got);
    for (int k = 0; k < 2; k++) {
        if (r->errors[k] >= 0) close(r->errors[k]);
        if (r->notes[k] >= 0) close(r->notes[k]);
    }
    if (r->master >= 0) close(r->master);
    if (r->slave >= 0) close(r->slave);
    return !r->failed;
}

/* Edges of the pipe's growth, where a wait for room that `poll` decides lost the message: a pipe begins at
 * 16 KB and grows to 64 KB when a write needs it, and the output before the panic fills it to
 * these lengths. */
static const long REPORT_EDGES[] = {14500, 15877, 16315, 16800, 62700, 65079, 65500};
static const long SINK_EDGES[] = {15877, 65079};

/* The panic after each of `edges` bytes of other output is whole, though the reader is away. */
static long reader_away(const char *name, const char *mode, const long *edges, int count) {
    long held = 1;
    for (int i = 0; i < count; i++) {
        struct run r;
        if (start(&r, name, mode, edges[i], 0, AWAY) != 0) return 0;
        wait_end(&r); read_rest(&r); expect_abort(&r); expect_whole_after(&r, edges[i]);
        if (r.failed) fprintf(stderr, "  at %ld bytes\n", edges[i]);
        held &= finish(&r);
    }
    return held;
}

/* Runs the scenario `name`; 1 when each step held. */
long probe_scenario(const char *name) {
    struct run r;
    long capacity = pipe_capacity();
    long length = capacity + EXCESS_PIECES * PIECE;
    long counts[8];
    if (capacity <= 0 || length > BIG_MAX) return 0;
#define BEGIN(mode, terminal, reader) if (start(&r, name, mode, length, terminal, reader) != 0) return 0
    if (!strcmp(name, "raw terminal, begin before a blocked write: cooked at once, the whole text after, ended by abort")) {
        BEGIN("raw_begins", 1, UNREAD);
        /* The child's note comes after its begin returns, and its next act is a write that blocks:
         * at the note the terminal is cooked while nothing has read. The reader then reads all. */
        wait_note(&r);
        expect_cooked(&r);
        r.reader = PROMPT;
        wait_end(&r); read_rest(&r); expect_abort(&r); expect_whole(&r, length);
    } else if (!strcmp(name, "raw terminal, report of a task, standard error unread: cooked, the message there after, ended by abort")) {
        BEGIN("raw_report_blocked", 1, UNREAD);
        wait_note(&r);
        wait_cooked(&r);
        r.reader = PROMPT;
        wait_end(&r); read_rest(&r); expect_abort(&r); expect_contains(&r, "the report of a task");
    } else if (!strcmp(name, "report, slow reader: whole text and ended by abort")) {
        BEGIN("direct_report", 0, SLOW);
        wait_end(&r); read_rest(&r); expect_abort(&r); expect_whole(&r, length);
    } else if (!strcmp(name, "sink alone, slow reader: whole text and ended by abort")) {
        BEGIN("direct_sink", 0, SLOW);
        wait_end(&r); read_rest(&r); expect_abort(&r); expect_whole(&r, length);
    } else if (!strcmp(name, "report, standard error a file: whole text and ended by abort")) {
        BEGIN("direct_report", 0, FILE_);
        wait_end(&r); read_rest(&r); expect_abort(&r); expect_whole(&r, length);
    } else if (!strcmp(name, "report, the reader away at the pipe's edges: whole text each time")) {
        return reader_away(name, "after_output_report", REPORT_EDGES, (int)(sizeof REPORT_EDGES / sizeof REPORT_EDGES[0]));
    } else if (!strcmp(name, "sink alone, the reader away at the pipe's edges: whole text each time")) {
        return reader_away(name, "after_output_sink", SINK_EDGES, (int)(sizeof SINK_EDGES / sizeof SINK_EDGES[0]));
    } else if (!strcmp(name, "the sink after a begin claims the output lock no second time")) {
        BEGIN("begin_then_sink", 0, PROMPT);
        wait_end(&r); read_rest(&r); expect_abort(&r); expect_contains(&r, "the first panic");
        read_tries(&r, counts);
        if (!r.failed && counts[1] != 1) fail(&r, "the thread's tries on the lock are not one", counts[1], 1);
    } else if (!strcmp(name, "the mark is the thread's: a second thread's panic claims the lock for itself")) {
        BEGIN("second_thread", 0, PROMPT);
        wait_end(&r); read_rest(&r); expect_abort(&r); expect_contains(&r, "the second panic");
        read_tries(&r, counts);
        if (!r.failed && counts[1] != 1) fail(&r, "the first thread's tries on the lock are not one", counts[1], 1);
        if (!r.failed && counts[2] < 1) fail(&r, "the second thread never tried the lock", counts[2], 1);
    } else if (!strcmp(name, "raw terminal, begin while another thread holds the output: cooked at the first try on the lock") ||
               !strcmp(name, "raw terminal, sink alone while another thread holds the output: cooked at the first try on the lock")) {
        /* A holder never lets go, so the claim waits out its bound. The first try on the lock is the
         * child's first note, and the terminal is cooked by then only if it was put back ahead of the
         * claim: a terminal put back after the wait stays raw through it. */
        BEGIN(name[14] == 'b' ? "raw_claim_waits_begin" : "raw_claim_waits_sink", 1, PROMPT);
        wait_note(&r);
        expect_cooked(&r);
        wait_end(&r); read_rest(&r); expect_abort(&r);
    } else if (!strcmp(name, "panic in the report: its own text alone and ended by abort")) {
        BEGIN("inside_report", 0, PROMPT);
        wait_end(&r); read_rest(&r); expect_abort(&r);
        if (!r.failed && (r.got_len != (long)strlen("the second panic\n") || memcmp(r.got, "the second panic\n", (size_t)r.got_len) != 0))
            fail(&r, "standard error is not the second panic's text alone", r.got_len, 0);
    } else if (!strcmp(name, "two panics at once: ended by abort")) {
        /* Either thread's abort ends the process, so which text is left is not said. */
        BEGIN("two_panics", 0, PROMPT);
        wait_end(&r); read_rest(&r); expect_abort(&r);
    } else if (!strcmp(name, "stack overflow alone: ended by its fault and the line there")) {
        BEGIN("overflow_alone", 0, PROMPT);
        wait_end(&r); read_rest(&r);
        if (!r.failed && !ended_by(&r, SIGSEGV) && !ended_by(&r, SIGBUS))
            fail(&r, "the child ended by neither SIGSEGV nor SIGBUS", r.status, 0);
        expect_contains(&r, "stack overflow");
    } else {
        return 0;
    }
    return finish(&r);
}
