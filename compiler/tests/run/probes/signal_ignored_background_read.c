/* The C half of signal_ignored_background_read.saw. A pseudo-terminal of the probe's own, a leader
 * of its session that makes it the controlling terminal, and a program in a group of its own,
 * which is in the background there: this program run again with `child` or `plain`. The leader
 * reports in its exit status how the program ended, and ends a program that stopped. Only system
 * calls that are safe after `fork` stand between `fork` and `execve`. */
#define _GNU_SOURCE
#include <errno.h>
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

#define STOPPED 98
#define KILLED 97
#define NO_TERMINAL 96
/* How long the leader may live: longer than the program's own alarm. */
#define LEADER_SECONDS 60

/* How long a program may live; one that reads for ever is ended by this. */
void probe_alarm(long seconds) { alarm((unsigned)seconds); }

/* One read of the terminal on standard input: 0 for a byte or the end, else the error number. */
long probe_read_once(void) {
    char byte;
    return read(0, &byte, 1) >= 0 ? 0 : errno;
}

long probe_eio(void) { return EIO; }

/* Runs `self` again with `mode` as a program in the background of a terminal of its own; returns the
 * leader's report: the program's exit status, `STOPPED` for one that stopped (it is killed), or
 * `KILLED` for one that a signal ended. */
long probe_background(const char *self, const char *mode) {
    int master, slave;
    if (openpty(&master, &slave, NULL, NULL, NULL) != 0) return NO_TERMINAL;
    pid_t leader = fork();
    if (leader < 0) return NO_TERMINAL;
    if (leader == 0) {
        // own group: this leader waits for its one program and ends, and its alarm ends it if it does not
        setsid();
        alarm(LEADER_SECONDS);
        ioctl(slave, TIOCSCTTY, 0);
        dup2(slave, 0);
        pid_t program = fork();
        /* Never on to a `kill` with -1, which is every process of this user. */
        if (program < 0) _exit(NO_TERMINAL);
        if (program == 0) {
            // own group: the program sets an alarm as it starts, and its leader ends it when it stops
            setpgid(0, 0);
            char *const arguments[] = {(char *)self, (char *)mode, NULL};
            execve(self, arguments, environ);
            _exit(127);
        }
        int status = 0;
        waitpid(program, &status, WUNTRACED);
        if (WIFSTOPPED(status)) {
            probe_signal_child(program, SIGKILL);
            waitpid(program, NULL, 0);
            _exit(STOPPED);
        }
        _exit(WIFEXITED(status) ? WEXITSTATUS(status) : KILLED);
    }
    close(slave);
    int status = 0;
    waitpid(leader, &status, 0);
    close(master);
    return WIFEXITED(status) ? WEXITSTATUS(status) : NO_TERMINAL;
}
