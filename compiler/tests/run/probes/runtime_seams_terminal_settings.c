/* The C half of runtime_seams_terminal_settings.saw: the pseudo-terminal the probe makes for itself (it
 * never opens a terminal that is not its own) and the twin, which asks the system, and never the seam,
 * what a terminal is set to. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <string.h>
#include <termios.h>
#include <unistd.h>
#ifdef __APPLE__
#include <util.h>
#else
#include <pty.h>
#endif

static int master_fd = -1, slave_fd = -1;

/* A pseudo-terminal that this process holds both ends of; returns the slave end, which is no
 * controlling terminal of this process. */
long probe_pty_open(void) {
    if (master_fd >= 0) { close(master_fd); close(slave_fd); }
    if (openpty(&master_fd, &slave_fd, NULL, NULL, NULL) != 0) return -1;
    return slave_fd;
}

long probe_pipe(void) {
    int ends[2];
    return pipe(ends) == 0 ? ends[0] : -1;
}

/* A descriptor that was open and is closed. */
long probe_closed(void) {
    int fd = open("/dev/null", O_RDONLY);
    close(fd);
    return fd;
}

long probe_null(void) { return open("/dev/null", O_RDONLY); }

/* How many bytes the host's `struct termios` has, which is what the seam writes. */
long probe_termios_size(void) { return (long)sizeof(struct termios); }

/* The settings of `fd` kept in `slot`. */
static struct termios kept[2];
void probe_term_snapshot(long fd, long slot) { tcgetattr((int)fd, &kept[slot]); }

/* Which fields of `fd` differ from `slot`, one bit each: the four flag words are bits 0 to 3, the two
 * speeds 4 and 5 and each special key `8 + its index`; -1 when the system will not say. A bit is
 * what the twin read, field by field, since the bytes of a `termios` between its fields are not set by
 * anything. `PENDIN` is the kernel's own mark that a change of line editing left input to retype, which
 * comes and goes with a change and is no part of what a program sets. */
long probe_term_diff(long fd, long slot) {
    struct termios now;
    if (tcgetattr((int)fd, &now) != 0) return -1;
    const struct termios *was = &kept[slot];
    long mask = 0;
    if (now.c_iflag != was->c_iflag) mask |= 1L << 0;
    if (now.c_oflag != was->c_oflag) mask |= 1L << 1;
    if (now.c_cflag != was->c_cflag) mask |= 1L << 2;
    if ((now.c_lflag & ~(tcflag_t)PENDIN) != (was->c_lflag & ~(tcflag_t)PENDIN)) mask |= 1L << 3;
    if (cfgetispeed(&now) != cfgetispeed(was)) mask |= 1L << 4;
    if (cfgetospeed(&now) != cfgetospeed(was)) mask |= 1L << 5;
    for (int k = 0; k < NCCS; k++)
        if (now.c_cc[k] != was->c_cc[k]) mask |= 1L << (8 + k);
    return mask;
}

/* Changes `fd` so that it differs in the echo, the line editing and the interrupt key, and so that a
 * settings call that does nothing is seen. */
void probe_term_perturb(long fd) {
    struct termios t;
    if (tcgetattr((int)fd, &t) != 0) return;
    t.c_lflag &= ~(tcflag_t)(ECHO | ICANON);
    t.c_cc[VINTR] = 7;
    tcsetattr((int)fd, TCSANOW, &t);
}

/* Whether `fd` is raw as `Terminal.raw` makes it: no echo, no line editing, a key at a time. */
long probe_term_is_raw(long fd) {
    struct termios t;
    if (tcgetattr((int)fd, &t) != 0) return 0;
    return !(t.c_lflag & (ECHO | ICANON)) && t.c_cc[VMIN] == 1 && t.c_cc[VTIME] == 0;
}

long probe_close(long fd) { return close((int)fd); }
