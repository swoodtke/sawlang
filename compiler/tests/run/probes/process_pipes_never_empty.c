/* The C side of process_pipes_that_never_wait.saw: a pipe that has bytes, and
   room, whenever it is asked, a process with no descriptor left, and how many
   instructions this process has retired. The
   runtime's calls bind to these definitions ahead of the C library's. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdatomic.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>
#ifdef __APPLE__
#include <libproc.h>
#else
#include <linux/perf_event.h>
#include <sys/syscall.h>
#endif

#define FEW_DESCRIPTORS 256

static atomic_int endless;

/* While `piece` is not 0, every read of a child's output has bytes, at most
   that many, and every write but the program's own printing takes one byte. */
void probe_endless(long piece) { atomic_store(&endless, (int)piece); }

/* Whether this call is one to answer: a pipe, and not what the reactor uses. */
static int is_endless(int fd) {
    struct stat st;
    return fd > STDERR_FILENO && atomic_load(&endless) && fstat(fd, &st) == 0 && S_ISFIFO(st.st_mode);
}

ssize_t read(int fd, void *bytes, size_t count) {
    if (is_endless(fd)) {
        size_t piece = (size_t)atomic_load(&endless);
        if (count > piece) count = piece;
        memset(bytes, 'x', count);
        return (ssize_t)count;
    }
    ssize_t (*real)(int, void *, size_t) = (ssize_t(*)(int, void *, size_t))dlsym(RTLD_NEXT, "read");
    return real(fd, bytes, count);
}

ssize_t write(int fd, const void *bytes, size_t count) {
    if (count > 1 && is_endless(fd)) return 1;
    ssize_t (*real)(int, const void *, size_t) = (ssize_t(*)(int, const void *, size_t))dlsym(RTLD_NEXT, "write");
    return real(fd, bytes, count);
}

/* The instructions this process has retired so far, or -1 where the system does
   not say. */
long probe_instructions(void) {
#ifdef __APPLE__
    struct rusage_info_v4 info;
    if (proc_pid_rusage(getpid(), RUSAGE_INFO_V4, (rusage_info_t *)&info) != 0) return -1;
    return info.ri_instructions == 0 ? -1 : (long)info.ri_instructions;
#else
    static int counter = -2;
    if (counter == -2) {
        struct perf_event_attr wanted;
        memset(&wanted, 0, sizeof wanted);
        wanted.type = PERF_TYPE_HARDWARE;
        wanted.size = sizeof wanted;
        wanted.config = PERF_COUNT_HW_INSTRUCTIONS;
        wanted.exclude_kernel = 1;
        counter = (int)syscall(SYS_perf_event_open, &wanted, 0, -1, -1, 0);
    }
    long long count = 0;
    ssize_t (*real)(int, void *, size_t) = (ssize_t(*)(int, void *, size_t))dlsym(RTLD_NEXT, "read");
    if (counter < 0 || real(counter, &count, sizeof count) != sizeof count || count == 0) return -1;
    return (long)count;
#endif
}

static struct rlimit usual;
static int taken[FEW_DESCRIPTORS];
static int taken_count;

/* Lowers how many descriptors this process may have, and opens every one. */
void probe_take_all_descriptors(void) {
    getrlimit(RLIMIT_NOFILE, &usual);
    struct rlimit few = usual;
    few.rlim_cur = FEW_DESCRIPTORS;
    setrlimit(RLIMIT_NOFILE, &few);
    int fd;
    while (taken_count < FEW_DESCRIPTORS && (fd = dup(STDOUT_FILENO)) >= 0) taken[taken_count++] = fd;
}

void probe_give_them_back(void) {
    while (taken_count > 0) close(taken[--taken_count]);
    setrlimit(RLIMIT_NOFILE, &usual);
}
