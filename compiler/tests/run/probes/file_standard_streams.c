// Stand-ins for read(2) and lseek(2) of standard input, which make a call last
// as long as the environment says, so that the probe can put another thread
// inside it: SAW_PROBE_SLOW_READ_MS lets a read sleep after it has read, and
// SAW_PROBE_SLOW_LSEEK_MS lets an lseek sleep before it moves. Without either
// they call the system's own.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdlib.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

static void rest(const char *name) {
    const char *value = getenv(name);
    long ms = value == NULL ? 0 : atol(value);
    if (ms > 0) {
        struct timespec span = { ms / 1000, (ms % 1000) * 1000000L };
        nanosleep(&span, NULL);
    }
}

ssize_t read(int fd, void *buf, size_t count) {
    static ssize_t (*system_read)(int, void *, size_t);
    if (system_read == NULL) {
        system_read = (ssize_t (*)(int, void *, size_t))dlsym(RTLD_NEXT, "read");
    }
    ssize_t n = system_read(fd, buf, count);
    if (fd == 0) {
        rest("SAW_PROBE_SLOW_READ_MS");
    }
    return n;
}

off_t lseek(int fd, off_t offset, int whence) {
    static off_t (*system_lseek)(int, off_t, int);
    if (system_lseek == NULL) {
        system_lseek = (off_t (*)(int, off_t, int))dlsym(RTLD_NEXT, "lseek");
    }
    if (fd == 0) {
        rest("SAW_PROBE_SLOW_LSEEK_MS");
    }
    return system_lseek(fd, offset, whence);
}

// A process that shares standard input's file and rewinds it, as a child does
// when it seeks: the probe's stand-in for one.
void saw_probe_rewind_standard_input(void) {
    lseek(0, 0, SEEK_SET);
}
