/* The C half of process_signal_send.saw. It makes the processes and groups the test signals,
 * and stands between std and the system's `kill` and `killpg`: it counts each call, lets one
 * through only to a process or a group this program made or was told of, and can answer a
 * refusal in place of the system, so that a number nobody here started is never sent anything. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

/* A child that only waits to be signalled ends by itself after this long, so that a test that
 * stops early, or whose runner is stopped, leaves none behind. A signal that ends it earlier
 * does so as it would anywhere, and one it catches does not shorten the wait. */
#define IDLE_SECONDS 120
static void idle(void) {
    for (time_t end = time(NULL) + IDLE_SECONDS; time(NULL) < end;) sleep(1);
    _exit(0);
}

#define MADE_MAX 128
static pid_t made[MADE_MAX];
static int made_count;
static long calls, strays;
static long pending_error;

static int is_mine(pid_t pid) {
    for (int k = 0; k < made_count; k++) if (made[k] == pid) return 1;
    return 0;
}

static int (*real_kill)(pid_t, int);
static int (*real_killpg)(int, int);

/* The next call of `kill` or `killpg` answers -1 with this errno, and goes nowhere. */
void probe_fail_next(long code) { pending_error = code; }
long probe_calls(void) { return calls; }
long probe_strays(void) { return strays; }

/* A process this program did not make but may be signalled, as a child std started. */
void probe_allow(long pid) { if (made_count < MADE_MAX) made[made_count++] = (pid_t)pid; }

int kill(pid_t pid, int number) {
    if (!real_kill) real_kill = dlsym(RTLD_NEXT, "kill");
    calls++;
    if (pending_error) { errno = (int)pending_error; pending_error = 0; return -1; }
    /* Signal 0 sends nothing, so it is the one call let through to a process nobody made here. */
    if (number != 0 || pid < 1) {
        if (pid < 1 || !is_mine(pid)) { strays++; errno = EPERM; return -1; }
    }
    return real_kill(pid, number);
}

int killpg(int group, int number) {
    if (!real_killpg) real_killpg = dlsym(RTLD_NEXT, "killpg");
    calls++;
    if (pending_error) { errno = (int)pending_error; pending_error = 0; return -1; }
    if (group < 1 || !is_mine((pid_t)group)) { strays++; errno = EPERM; return -1; }
    return real_killpg(group, number);
}

/* A child that waits to be signalled, or exits at once when `exits` is nonzero. Returns its pid. */
long probe_make_child(long exits) {
    pid_t pid = fork();
    if (pid == 0) {
        if (exits) _exit(7);
        idle();
    }
    made[made_count++] = pid;
    return pid;
}

/* A group of two that wait: a leader, whose pid is the group's number, and a member. */
static pid_t member_pid;
long probe_make_group(void) {
    pid_t leader = fork();
    if (leader == 0) {
        setpgid(0, 0); // own group: the leader's wait is bounded by idle, and the test signals it
        idle();
    }
    setpgid(leader, leader); // own group: the same leader, set from the parent's side as well
    made[made_count++] = leader;
    pid_t member = fork();
    if (member == 0) {
        setpgid(0, leader); // own group: it joins the leader's, whose idle ends it too
        idle();
    }
    setpgid(member, leader); // own group: the same member, set from the parent's side as well
    made[made_count++] = member;
    member_pid = member;
    return leader;
}

long probe_member(void) { return member_pid; }

/* Waits until the child has ended without reaping it, so that it is a zombie. */
void probe_wait_zombie(long pid) {
    siginfo_t info;
    waitid(P_PID, (id_t)pid, &info, WEXITED | WNOWAIT);
}

/* Reaps the child: its exit status, or 256 plus the signal that ended it. */
long probe_reap(long pid) {
    int status;
    if (waitpid((pid_t)pid, &status, 0) < 0) return -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : 256 + WTERMSIG(status);
}

/* A child that catches every signal it can and reports each one's number on a pipe, one byte
 * each, so that the test reads what reached it. */
static int report_ends[2];
static void report(int number) {
    unsigned char byte = (unsigned char)number;
    ssize_t ignored = write(report_ends[1], &byte, 1);
    (void)ignored;
}

long probe_make_reporter(void) {
    if (pipe(report_ends) != 0) return -1;
    pid_t pid = fork();
    if (pid == 0) {
        struct sigaction action;
        memset(&action, 0, sizeof action);
        action.sa_handler = report;
        sigemptyset(&action.sa_mask);
        for (int number = 1; number < NSIG; number++) {
            if (number != SIGKILL && number != SIGSTOP) sigaction(number, &action, NULL);
        }
        report(0);
        idle();
    }
    /* Not until the child has its handlers: a signal sent before would end it. */
    unsigned char ready;
    ssize_t got;
    do { got = read(report_ends[0], &ready, 1); } while (got < 0 && errno == EINTR);
    made[made_count++] = pid;
    return got == 1 ? pid : -1;
}

/* The number of the next signal the reporter caught, waiting for it; -1 when the pipe fails. */
long probe_reported(void) {
    unsigned char byte;
    ssize_t got;
    do { got = read(report_ends[0], &byte, 1); } while (got < 0 && errno == EINTR);
    return got == 1 ? (long)byte : -1;
}

/* Waits until the child is stopped, and answers 1 when it is, 0 for any other change. */
long probe_wait_stopped(long pid) {
    int status;
    if (waitpid((pid_t)pid, &status, WUNTRACED) < 0) return 0;
    return WIFSTOPPED(status) ? 1 : 0;
}

/* Waits until the stopped child has continued, and answers 1 when it has. */
long probe_wait_continued(long pid) {
    int status;
    if (waitpid((pid_t)pid, &status, WCONTINUED) < 0) return 0;
    return WIFCONTINUED(status) ? 1 : 0;
}
