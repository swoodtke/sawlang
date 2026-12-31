/* The C half of signal_terminal_stop_here.saw: the parent of a program that stops itself, which
 * plays the shell. The parent makes a session of its own with a pseudo-terminal, runs this program
 * again in a group of its own in it (a group that is not orphaned, so a stop is not discarded),
 * sends it `SIGTSTP` once it says it is ready, sees it stop, lets it go on and reads how it ends.
 * Only system calls that are safe after `fork` stand between `fork` and `execve`. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include "probe_signal.h"
#include <stdlib.h>
#include <sys/ioctl.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __APPLE__
#include <util.h>
#else
#include <pty.h>
#endif

extern char **environ;

#define READY_FD 4
#define WAIT_MS 15000
#define NO_TERMINAL 96
#define NOT_STOPPED 95
#define NOT_STOPPED_BY_TSTP 94
#define NOT_READY 93
#define ENDED_BY_SIGNAL 92
/* How long the leader may live: longer than the program's own alarm. */
#define LEADER_SECONDS 60

void probe_alarm(long seconds) { alarm((unsigned)seconds); }

/* The program says that its watches stand. */
void probe_ready(void) { (void)!write(READY_FD, "r", 1); }

/* The parent's side: runs `self` with `mode` and answers the program's exit status when it stopped
 * by SIGTSTP once and ended by itself after SIGCONT, else one of the codes above. */
long probe_parent(const char *self, const char *mode) {
    int master, slave, ready[2];
    if (openpty(&master, &slave, NULL, NULL, NULL) != 0 || pipe(ready) != 0) return NO_TERMINAL;
    pid_t leader = fork();
    if (leader < 0) return NO_TERMINAL;
    if (leader == 0) {
        // own group: this leader waits for its one program and ends, and its alarm ends it if it does not
        setsid();
        alarm(LEADER_SECONDS);
        ioctl(slave, TIOCSCTTY, 0);
        dup2(slave, 0);
        dup2(ready[1], READY_FD);
        pid_t program = fork();
        /* Never on to a `kill` with -1, which is every process of this user. */
        if (program < 0) _exit(NO_TERMINAL);
        if (program == 0) {
            // own group: the program sets an alarm as it starts, and its leader lets it go on after its stop
            setpgid(0, 0);
            char *const arguments[] = {(char *)self, (char *)mode, NULL};
            execve(self, arguments, environ);
            _exit(127);
        }
        /* The leader is the shell: it hears when the program is ready, stops it as Ctrl-Z does and
         * lets it go on. */
        struct pollfd wait = {.fd = ready[0], .events = POLLIN};
        char byte;
        if (poll(&wait, 1, WAIT_MS) <= 0 || read(ready[0], &byte, 1) != 1) {
            probe_signal_child(program, SIGKILL);
            waitpid(program, NULL, 0);
            _exit(NOT_READY);
        }
        probe_signal_child(program, SIGTSTP);
        int status = 0;
        waitpid(program, &status, WUNTRACED);
        if (!WIFSTOPPED(status)) {
            waitpid(program, NULL, 0);
            _exit(NOT_STOPPED);
        }
        if (WSTOPSIG(status) != SIGTSTP) {
            probe_signal_child(program, SIGKILL);
            waitpid(program, NULL, 0);
            _exit(NOT_STOPPED_BY_TSTP);
        }
        probe_signal_child(program, SIGCONT);
        waitpid(program, &status, 0);
        _exit(WIFEXITED(status) ? WEXITSTATUS(status) : ENDED_BY_SIGNAL);
    }
    close(slave);
    close(ready[0]);
    close(ready[1]);
    int status = 0;
    waitpid(leader, &status, 0);
    close(master);
    return WIFEXITED(status) ? WEXITSTATUS(status) : NO_TERMINAL;
}
