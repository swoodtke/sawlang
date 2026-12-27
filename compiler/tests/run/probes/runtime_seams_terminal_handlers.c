/* The C half of runtime_seams_terminal_handlers.saw: a pseudo-terminal the probe makes for itself,
 * the program's own handlers, a count of the signals that are not at their default, a snapshot of
 * the open descriptors, and a stand-in for `tcsetattr` that answers a failure once when asked. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <termios.h>
#include <unistd.h>
#ifdef __APPLE__
#include <util.h>
#else
#include <pty.h>
#endif

static long pending_failure;

/* The next `tcsetattr` answers -1 with this error number and changes nothing. */
void probe_tcsetattr_fail(long code) { pending_failure = code; }

int tcsetattr(int fd, int actions, const struct termios *attributes) {
    static int (*real)(int, int, const struct termios *);
    if (!real) real = (int (*)(int, int, const struct termios *))dlsym(RTLD_NEXT, "tcsetattr");
    if (pending_failure) {
        errno = (int)pending_failure;
        pending_failure = 0;
        return -1;
    }
    return real(fd, actions, attributes);
}

static int master_fd = -1;

/* The slave end of a new pseudo-terminal, which is no controlling terminal of this process. */
long probe_pty_open(void) {
    int slave;
    if (master_fd >= 0) close(master_fd);
    return openpty(&master_fd, &slave, NULL, NULL, NULL) == 0 ? slave : -1;
}
void probe_pty_hang_up(void) { close(master_fd); master_fd = -1; }

long probe_term_is_raw(long fd) {
    struct termios t;
    return tcgetattr((int)fd, &t) == 0 && !(t.c_lflag & (ECHO | ICANON));
}

/* The program's own handler, and what its disposition is. */
static void theirs(int signal_number) { (void)signal_number; }
void probe_install_handler(long number) { signal((int)number, theirs); }
void probe_ignore(long number) { signal((int)number, SIG_IGN); }
void probe_default(long number) { signal((int)number, SIG_DFL); }
long probe_is_theirs(long number) {
    struct sigaction now;
    return sigaction((int)number, NULL, &now) == 0 && now.sa_handler == theirs && !(now.sa_flags & SA_SIGINFO);
}
long probe_is_ignored(long number) {
    struct sigaction now;
    return sigaction((int)number, NULL, &now) == 0 && now.sa_handler == SIG_IGN;
}

/* How many signals have a disposition that is not the default. */
long probe_non_default(void) {
    long count = 0;
    for (int s = 1; s < NSIG; s++) {
        struct sigaction now;
        if (sigaction(s, NULL, &now) != 0) continue;
        if (now.sa_handler != SIG_DFL || (now.sa_flags & SA_SIGINFO)) count++;
    }
    return count;
}

/* The open descriptors below 256 at one moment, and whether they are the same later; how many
 * are new, and whether the one that is new is close-on-exec. */
static unsigned char kept[256];
void probe_fds_keep(void) {
    for (int fd = 0; fd < 256; fd++) kept[fd] = fcntl(fd, F_GETFD) >= 0;
}
long probe_fds_new(void) {
    long n = 0;
    for (int fd = 0; fd < 256; fd++) if (!kept[fd] && fcntl(fd, F_GETFD) >= 0) n++;
    return n;
}
long probe_fds_new_close_on_exec(void) {
    for (int fd = 0; fd < 256; fd++) {
        int flags = fcntl(fd, F_GETFD);
        if (!kept[fd] && flags >= 0) return (flags & FD_CLOEXEC) != 0;
    }
    return 0;
}

/* A child made by `fork` that ends with `exit`, so the exit handlers run in it. */
void probe_fork_child_exits(void) {
    pid_t child = fork();
    if (child == 0) exit(0);
    waitpid(child, NULL, 0);
}
