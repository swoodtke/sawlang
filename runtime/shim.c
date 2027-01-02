/* The Saw runtime C shim (design 113b).
 *
 * The `__saw_rt_*` runtime ABI (runtime/ABI.md) is authored in Saw, built by
 * `sawc runtime`, except the bodies below. Each is here because of a
 * specific Saw FFI gap, named by its DF number; a body moves to Saw when its
 * gap closes. Keep this file as small as the gaps require.
 *
 * This is the hosted (macOS/Linux) shim, compiled with clang by
 * `sawc runtime`.
 *
 * `_GNU_SOURCE` must precede the first include: glibc returns EAI_NODATA but
 * only declares it under `__USE_GNU`, and without the macro that code falls
 * through `__saw_gai_tag` to `Other` instead of `NotFound`.
 */
#define _GNU_SOURCE

#include <stddef.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <netinet/tcp.h>

/* ---- DF-113a: no extern C global ---------------------------------------
 * Saw cannot name `stdout`. The output lock is stdio's own recursive lock on
 * it (`flockfile`), so a line is whole against every other Saw write and
 * against C code that prints through stdio. Each write flushes what stdio
 * holds for `stdout` first, then writes fd 1 itself, so a program's own
 * `printf` output stays ahead of the line and the status is exact.
 *
 * No path here can panic, and every one gives the lock back before it
 * returns its status: the caller raises a failure only after that (rt/ABI.md,
 * "The output lock").
 */
#include <limits.h>
#include <poll.h>
#include <stdatomic.h>
#include <sys/uio.h>
#include <time.h>

long __saw_rt_last_syserror(void);
long __saw_rt_last_raw_code(void);

/* ---- THE REFUSAL FUNNEL -------------------------------------------------
 * A function that answers `-tag` stamps the raw code (rt/ABI.md). A tag the
 * runtime makes itself has no system number, so its code is 0: the classifier
 * reads errno 0 and stamps it, which keeps the number of an earlier error from
 * showing as this one's. A refusal that a system call gave stamps through the
 * classifier or `__saw_classify_code` instead.
 *
 * ENTRY POINTS:
 *   saw_refuse          the negated answer
 *   saw_refused         the positive status a seam hands back through `status_out`
 *   __saw_refuse        the same for the Saw side of the runtime (runtime/common) */
static long saw_refused(long tag) {
    int saved = errno;
    errno = 0;
    (void)__saw_rt_last_syserror();
    errno = saved;
    return tag;
}

static long saw_refuse(long tag) {
    return -saw_refused(tag);
}

long __saw_refuse(long tag) {
    return saw_refuse(tag);
}

/* Puts a raw terminal back; safe in a signal handler (the terminal's block). */
static void saw_terminal_restore(void);

/* How long a claim waits for the output lock, in milliseconds. */
#define SAW_OUTPUT_CLAIM_WAIT_MS 1000

/* The threads that claimed the output lock for a sequence or a panic and
 * have not given it back. While one exists, a plain write waits before it
 * takes the lock, so the holder's next line cannot win the lock back from
 * the claimer the moment it is released. A claim is per thread and nests;
 * `saw_output_got` keeps, one bit per level, whether that level holds the
 * lock or gave up waiting for it. */
static atomic_long saw_output_claims;
static _Thread_local long saw_output_depth;
static _Thread_local unsigned long saw_output_got;

static const struct timespec saw_output_tick = { 0, 1000000 };

/* Takes the output lock, waiting at most SAW_OUTPUT_CLAIM_WAIT_MS: a holder
 * blocked writing to a standard output nobody drains never gives it up, and
 * a panic held back with it would never be seen. Past the bound the level
 * proceeds without the lock. A thread that already holds it takes it again
 * at the first try. */
static void saw_output_claim(void) {
    if (saw_output_depth == 0)
        atomic_fetch_add(&saw_output_claims, 1);
    saw_output_depth++;
    unsigned long got = 0;
    for (int waited = 0; waited < SAW_OUTPUT_CLAIM_WAIT_MS; waited++) {
        if (ftrylockfile(stdout) == 0) {
            got = 1;
            break;
        }
        nanosleep(&saw_output_tick, NULL);
    }
    saw_output_got = (saw_output_got << 1) | got;
}

static void saw_output_unclaim(void) {
    if (saw_output_depth == 0)
        return;
    if (saw_output_got & 1)
        funlockfile(stdout);
    saw_output_got >>= 1;
    saw_output_depth--;
    if (saw_output_depth == 0)
        atomic_fetch_sub(&saw_output_claims, 1);
}

/* One part of a line, as `print`'s lowering lays it out (rt/ABI.md). */
typedef struct {
    const char *ptr;
    long len;
} saw_part;

/* How many parts one `writev` carries, the line break included. */
#define SAW_IOV_BATCH 64

/* Waits until `fd` accepts bytes again. An inherited descriptor in
 * non-blocking mode answers EAGAIN, which is not a failure of the write. */
static long saw_wait_writable(int fd) {
    struct pollfd out = { .fd = fd, .events = POLLOUT, .revents = 0 };
    for (;;) {
        int ready = poll(&out, 1, -1);
        if (ready > 0)
            return 0;
        if (ready < 0 && errno != EINTR)
            return -__saw_rt_last_syserror();
    }
}

/* Writes all of `iov[0..n)` to fd 1, resuming a partial write. */
static long saw_writev_all(struct iovec *iov, int n) {
    while (n > 0) {
        ssize_t wrote = writev(1, iov, n);
        if (wrote < 0) {
            if (errno == EINTR)
                continue;
            if (errno == EAGAIN || errno == EWOULDBLOCK) {
                long status = saw_wait_writable(1);
                if (status != 0)
                    return status;
                continue;
            }
            return -__saw_rt_last_syserror();
        }
        size_t left = (size_t)wrote;
        while (n > 0 && left >= iov->iov_len) {
            left -= iov->iov_len;
            iov++;
            n--;
        }
        if (n > 0) {
            iov->iov_base = (char *)iov->iov_base + left;
            iov->iov_len -= left;
        }
    }
    return 0;
}

/* Writes `count` parts, then a line break when `newline` is set, under the
 * output lock. Returns 0, or the negated tag of the first failure. */
static long saw_write_parts(const saw_part *parts, long count, int newline) {
    static const char line_break = '\n';
    struct iovec iov[SAW_IOV_BATCH];
    long status = 0;
    long k = 0;
    if (saw_output_depth == 0)
        while (atomic_load(&saw_output_claims) > 0)
            nanosleep(&saw_output_tick, NULL);
    flockfile(stdout);
    if (fflush(stdout) != 0)
        status = -__saw_rt_last_syserror();
    while (status == 0) {
        int n = 0;
        while (k < count && n < SAW_IOV_BATCH - 1) {
            iov[n].iov_base = (void *)parts[k].ptr;
            iov[n].iov_len = (size_t)parts[k].len;
            n++;
            k++;
        }
        int last = k == count;
        if (last && newline) {
            iov[n].iov_base = (void *)&line_break;
            iov[n].iov_len = 1;
            n++;
        }
        status = saw_writev_all(iov, n);
        if (last)
            break;
    }
    funlockfile(stdout);
    return status;
}

long __saw_rt_write_line(const saw_part *parts, long count) {
    return saw_write_parts(parts, count, 1);
}

long __saw_rt_write(const char *ptr, size_t len) {
    saw_part part = { ptr, (long)len };
    return saw_write_parts(&part, 1, 0);
}

void __saw_rt_output_lock(void) {
    saw_output_claim();
}

void __saw_rt_output_unlock(void) {
    saw_output_unclaim();
}

/* Takes the output lock if that needs no wait. It counts as a claim while it is
 * held, so `saw_output_unclaim` balances it as it does `saw_output_claim`, but
 * it never waits and never slips past another thread's claim. */
long __saw_rt_output_try_lock(void) {
    if (saw_output_depth == 0 && atomic_load(&saw_output_claims) > 0)
        return 0;
    if (ftrylockfile(stdout) != 0)
        return 0;
    if (saw_output_depth == 0)
        atomic_fetch_add(&saw_output_claims, 1);
    saw_output_depth++;
    saw_output_got = (saw_output_got << 1) | 1;
    return 1;
}

/* Whether a terminal is behind `fd`; a number no descriptor can have is not one. */
long __saw_rt_descriptor_is_terminal(long fd) {
    if (fd < 0 || fd > INT_MAX)
        return 0;
    int kept_errno = errno;
    long answer = isatty((int)fd) == 1;
    errno = kept_errno;
    return answer;
}

/* Whether the calling thread has begun a panic, through `__saw_rt_panic_begins`
 * or the sink. The mark is the thread's: another thread's panic claims the lock
 * for itself. */
static _Thread_local int saw_panicking;

/* Standard error, unbuffered: `write(2)` on fd 2, so nothing a panic says
 * waits in a stdio buffer that `abort` discards. Best-effort and void: a
 * write that fails on the way to an abort has no one left to report to. It
 * waits when the descriptor is non-blocking and full, so a long line is not
 * cut at the pipe's capacity. It stays in C beside the sink because the sink
 * calls it.
 */
void __saw_rt_write_error(const char *ptr, size_t len) {
    while (len > 0) {
        ssize_t n = write(2, ptr, len);
        if (n < 0 && errno == EINTR)
            continue;
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
            if (saw_wait_writable(2) != 0)
                return;
            continue;
        }
        if (n <= 0)
            return;
        ptr += n;
        len -= (size_t)n;
    }
}

/* Marks the calling thread as one that panics and claims the output lock,
 * never to give it back, so the report does not land inside another thread's
 * line when a runner merges the two streams. The claim's wait is bounded
 * (`saw_output_claim`). A thread that has begun claims nothing a second time. */
static void saw_panic_begin(void) {
    if (saw_panicking)
        return;
    saw_panicking = 1;
    saw_output_claim();
}

/* The report of a program that runs tasks is about to be written (rt/ABI.md,
 * "__saw_rt_panic_begins"). A raw terminal is put back first, so a wait for the
 * claim or a write that blocks cannot keep it raw. The text is kept by nobody
 * here. */
void __saw_rt_panic_begins(const char *msg, size_t len) {
    (void)msg;
    (void)len;
    saw_terminal_restore();
    saw_panic_begin();
}

/* The panic sink: begin the panic unless the report did, write the message to
 * standard error, then abort. */
__attribute__((noreturn))
void __saw_rt_panic(const char *msg, size_t len) {
    saw_terminal_restore();
    saw_panic_begin();
    __saw_rt_write_error(msg, len);
    abort();
}

/* ---- DF-113a: no C macro -----------------------------------------------
 * `open(2)` flag bits differ per host, so `__saw_rt_fs_open` takes a portable
 * mode and this translates it. Modes 3 (create, failing when the file exists)
 * and 4 (read and write, creating, emptying nothing) have no std spelling yet;
 * keep the others in step with `OpenMode`
 * in std/file.saw. Every mode is close-on-exec (SL-910). */
#include <fcntl.h>

/* No mode makes a terminal the process's own (`O_NOCTTY`): a session leader
 * without one would take the terminal it opens by name, and `new_session(on:)`
 * is how a program asks for one (SL-1564). */
long __saw_open_flags(long mode) {
    switch (mode) {
    case 0: return O_RDONLY | O_NOCTTY | O_CLOEXEC;
    case 1: return O_WRONLY | O_CREAT | O_TRUNC | O_NOCTTY | O_CLOEXEC;
    case 2: return O_WRONLY | O_CREAT | O_APPEND | O_NOCTTY | O_CLOEXEC;
    case 3: return O_WRONLY | O_CREAT | O_EXCL | O_NOCTTY | O_CLOEXEC;
    case 4: return O_RDWR | O_CREAT | O_NOCTTY | O_CLOEXEC;
    default: return -1;
    }
}

/* ---- DF-113a: no C macro, no per-host struct layout (design 184) --------
 * The getaddrinfo walk is Saw (runtime/common/os_ops.saw); these projections
 * are header facts it cannot see. `struct addrinfo` orders `ai_addr` and
 * `ai_canonname` differently on glibc and macOS, and the `EAI_*` codes differ
 * in value and sign between hosts.
 */
#include <netdb.h>
#include <netinet/in.h>
#include <sys/socket.h>

/* The next entry in the list, or NULL at its end. */
const void *__saw_ai_next(const void *entry) {
    return (const void *)((const struct addrinfo *)entry)->ai_next;
}

/* Writes the entry's IPv4 address (network byte order) to `out` and returns 1
 * if it is AF_INET, else returns 0. A status rather than a sentinel, because
 * 0.0.0.0 is a valid address. */
long __saw_ai_ipv4(const void *entry, unsigned int *out) {
    const struct addrinfo *ai = (const struct addrinfo *)entry;
    if (ai->ai_family != AF_INET || ai->ai_addr == NULL) return 0;
    *out = ((const struct sockaddr_in *)(const void *)ai->ai_addr)->sin_addr.s_addr;
    return 1;
}

/* A getaddrinfo(3) failure code as a portable SysError tag (rt/ABI.md), or 0
 * for EAI_SYSTEM, whose cause the caller reads from errno via
 * `__saw_rt_last_syserror()`. */
long __saw_gai_tag(long code) {
    if (code < INT_MIN || code > INT_MAX) return 16;         /* Other */
    int rc = (int)code;
    if (rc == EAI_SYSTEM) return 0;                          /* ask errno */
    if (rc == EAI_NONAME) return 10;                         /* NotFound */
#ifdef EAI_NODATA
    if (rc == EAI_NODATA) return 10;                         /* NotFound */
#endif
    if (rc == EAI_AGAIN) return 1;                           /* WouldBlock */
    if (rc == EAI_MEMORY) return 15;                         /* Exhausted */
    if (rc == EAI_FAMILY || rc == EAI_SOCKTYPE
        || rc == EAI_SERVICE || rc == EAI_BADFLAGS) return 14;  /* Invalid */
    return 16;                                               /* Other */
}

/* ---- DF-113a: no extern C global ---------------------------------------
 * The environment a spawn hands its child when it sets no override, and the
 * one an override merges into (rt/common/proc.saw). macOS spells the variable
 * `_NSGetEnviron()`. */
#ifdef __APPLE__
#include <crt_externs.h>
#define SAW_ENVIRON (*_NSGetEnviron())
#else
extern char **environ;
#define SAW_ENVIRON environ
#endif

char **__saw_environ_get(void) {
    return SAW_ENVIRON;
}

/* ---- The portable tag of an error a call returns -----------------------
 * The pthread functions return their error number instead of setting errno,
 * and the one classifier, `__saw_rt_last_syserror` (net_os.saw), reads errno.
 * Handing it the number through errno keeps one errno-to-tag table and stamps
 * the raw code `__saw_rt_last_raw_code` answers. Returns the positive tag. */

long __saw_classify_code(long code) {
    errno = (code < INT_MIN || code > INT_MAX) ? EINVAL : (int)code;
    return __saw_rt_last_syserror();
}

/* ---- THE DESCRIPTOR-MAKING FUNNEL ---------------------------------------
 * Every descriptor the runtime makes is close-on-exec, so a child keeps only
 * what a spawn hands it, and a program that asks `File.inherited` for a number
 * never takes one the runtime holds. Linux makes each one so in the call that makes it (`pipe2`,
 * `accept4`, `SOCK_CLOEXEC`). macOS has none of those, so it makes the
 * descriptor and marks it in two calls, under one mutex that
 * `__saw_rt_descriptor_inherit` takes too: nothing that asks sees the number
 * between the two. The mutex is held for the making and the mark and for nothing
 * else: no allocation, no other lock, no call that waits.
 * ENTRY POINTS:
 *     __saw_pipe_cloexec
 *     __saw_socket_cloexec
 *     __saw_socketpair_cloexec
 *     __saw_accept_cloexec
 *     __saw_kqueue_cloexec
 * The launch's report pipe (`saw_launch_forked`) goes through the first. A launch
 * in place holds the mutex longer, from the making of the duplicates that macOS's
 * `POSIX_SPAWN_SETEXEC` needs, which are not close-on-exec, until it has failed
 * (`saw_replace_spawn`), so it is the one holder that runs an exec under the
 * mutex. A spawn
 * also closes every descriptor its child is not given (`__saw_launch`), which is
 * the guarantee these are the defense in depth for. What the C library opens for
 * itself (`getaddrinfo`, a directory stream) is outside this funnel (SL-1475). */

static pthread_mutex_t saw_descriptor_mutex = PTHREAD_MUTEX_INITIALIZER;

static void saw_descriptor_hold(void) {
    pthread_mutex_lock(&saw_descriptor_mutex);
}

static void saw_descriptor_release(void) {
    pthread_mutex_unlock(&saw_descriptor_mutex);
}

/* Marks `fd` close-on-exec: 0, or the errno of the call that failed. */
static int saw_mark(int fd) {
    int flags = fcntl(fd, F_GETFD, 0);
    if (flags < 0) return errno;
    if (fcntl(fd, F_SETFD, flags | FD_CLOEXEC) < 0) return errno;
    return 0;
}

/* A `pipe` with both ends close-on-exec: 0, or the errno of the call that failed,
 * with no descriptor left open. */
static int saw_pipe_made(int *fds) {
#ifdef __linux__
    return pipe2(fds, O_CLOEXEC) != 0 ? errno : 0;
#else
    saw_descriptor_hold();
    int failed = 0;
    if (pipe(fds) != 0) {
        failed = errno;
    } else {
        failed = saw_mark(fds[0]);
        if (failed == 0) failed = saw_mark(fds[1]);
        if (failed != 0) {
            close(fds[0]);
            close(fds[1]);
        }
    }
    saw_descriptor_release();
    return failed;
#endif
}

/* The two calls the pinned seed's own runtime makes and marks with, which no
 * runtime of this tree calls: the seed links this file. */
long __saw_mark_cloexec(long fd) {
    int failed = saw_mark((int)fd);
    if (failed == 0) return 0;
    errno = failed;
    return -__saw_rt_last_syserror();
}

long __saw_socket_cloexec_type(void) {
#ifdef SOCK_CLOEXEC
    return SOCK_CLOEXEC;
#else
    return 0;
#endif
}

/* `pipe` with both ends close-on-exec: 0, or the negated tag with no
 * descriptor left open. */
long __saw_pipe_cloexec(int *fds) {
    int failed = saw_pipe_made(fds);
    if (failed == 0) return 0;
    errno = failed;
    return -__saw_rt_last_syserror();
}

/* `socket` whose descriptor is close-on-exec: the descriptor, or the negated tag
 * with nothing left open. */
long __saw_socket_cloexec(long domain, long type, long protocol) {
#ifdef __linux__
    int fd = socket((int)domain, (int)type | SOCK_CLOEXEC, (int)protocol);
    return fd < 0 ? -__saw_rt_last_syserror() : fd;
#else
    saw_descriptor_hold();
    int failed = 0;
    int fd = socket((int)domain, (int)type, (int)protocol);
    if (fd < 0) {
        failed = errno;
    } else {
        failed = saw_mark(fd);
        if (failed != 0) close(fd);
    }
    saw_descriptor_release();
    if (failed == 0) return fd;
    errno = failed;
    return -__saw_rt_last_syserror();
#endif
}

/* `socketpair` whose two descriptors are close-on-exec: 0, or the negated tag
 * with nothing left open. */
long __saw_socketpair_cloexec(long domain, long type, long protocol, int *fds) {
#ifdef __linux__
    if (socketpair((int)domain, (int)type | SOCK_CLOEXEC, (int)protocol, fds) != 0) return -__saw_rt_last_syserror();
    return 0;
#else
    saw_descriptor_hold();
    int failed = 0;
    if (socketpair((int)domain, (int)type, (int)protocol, fds) != 0) {
        failed = errno;
    } else {
        failed = saw_mark(fds[0]);
        if (failed == 0) failed = saw_mark(fds[1]);
        if (failed != 0) {
            close(fds[0]);
            close(fds[1]);
        }
    }
    saw_descriptor_release();
    if (failed == 0) return 0;
    errno = failed;
    return -__saw_rt_last_syserror();
#endif
}

/* `accept` whose connection is close-on-exec: the descriptor, or -1 with errno
 * set by whichever call failed.
 *
 * On macOS the call is made with the mutex held, so it must not wait: the
 * listener has to be non-blocking, which every one the runtime makes is
 * (`make_nonblocking` in `__saw_rt_tcp_listen_with`). A listener that is not is
 * answered as a wrong descriptor is (EBADF) before anything is held. */
long __saw_accept_cloexec(long fd, void *addr, void *len) {
#ifdef __linux__
    return accept4((int)fd, (struct sockaddr *)addr, (socklen_t *)len, SOCK_CLOEXEC);
#else
    int status = fcntl((int)fd, F_GETFL, 0);
    if (status < 0) return -1;
    if ((status & O_NONBLOCK) == 0) {
        errno = EBADF;
        return -1;
    }
    saw_descriptor_hold();
    int failed = 0;
    int c = accept((int)fd, (struct sockaddr *)addr, (socklen_t *)len);
    if (c < 0) {
        failed = errno;
    } else {
        failed = saw_mark(c);
        if (failed != 0) close(c);
    }
    saw_descriptor_release();
    if (failed == 0) return c;
    errno = failed;
    return -1;
#endif
}

#ifdef __APPLE__
#include <sys/event.h>

/* `kqueue` whose descriptor is close-on-exec: the descriptor, or the negated tag
 * with nothing left open. Linux's epoll and inotify descriptors are made so by
 * their own flags (`host_linux/`). */
long __saw_kqueue_cloexec(void) {
    saw_descriptor_hold();
    int failed = 0;
    int kq = kqueue();
    if (kq < 0) {
        failed = errno;
    } else {
        failed = saw_mark(kq);
        if (failed != 0) close(kq);
    }
    saw_descriptor_release();
    if (failed == 0) return kq;
    errno = failed;
    return -__saw_rt_last_syserror();
}
#endif

/* The PATH a spawn searches when the child's environment sets none: the
 * host's `_PATH_DEFPATH`, the one execvp uses. */
#include <paths.h>

const char *__saw_default_path(void) {
    return _PATH_DEFPATH;
}

/* ---- Opaque C types and per-host C macros ------------------------------
 * The launch of a child, for rt/common/proc.saw, which plans it: posix_spawn's
 * attributes and file actions are opaque types whose size is the C library's,
 * and `waitid` fills a `siginfo_t` whose layout is per host (DF-113a). */
#include <signal.h>
#include <spawn.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/wait.h>

/* What stands at a standard stream that is given nothing of its own. */
#define SAW_STREAM_INHERITED (-1)
#define SAW_STREAM_FOLLOWS_STDOUT (-3)

/* One launch, as rt/common/proc.saw's `Launch` lays it out. No descriptor in
 * `stream` or `passed` has the number of any descriptor the child is given, so
 * no `dup2` here can overwrite one still to be read. */
typedef struct {
    char *const *argv;
    char *const *env;
    long directory;     /* a descriptor, or -1 to stay in this process's */
    long stream[3];     /* a descriptor, or a SAW_STREAM_* value */
    const long *passed; /* (descriptor, number) pairs */
    long passed_count;
    long leads_group;
    long leads_session;
} saw_launch;

static int saw_launch_passes(const saw_launch *l, long number) {
    for (long i = 0; i < l->passed_count; i++) {
        if (l->passed[2 * i + 1] == number) return 1;
    }
    return 0;
}

/* Whether descriptor `fd` is open and would outlive an exec. */
static int saw_outlives_exec(int fd) {
    int flags = fcntl(fd, F_GETFD, 0);
    return flags >= 0 && (flags & FD_CLOEXEC) == 0;
}

/* Fills `actions`: the directory first, so a relative program is looked up
 * from it; then the standard streams, the passed descriptors, and the close of
 * everything else. 0, or an error number. */
static int saw_launch_actions(const saw_launch *l, posix_spawn_file_actions_t *actions) {
    int rc = 0;
    /* macOS 26 renames this one and deprecates the name every earlier macOS
     * has. */
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    if (l->directory >= 0) rc = posix_spawn_file_actions_addfchdir_np(actions, (int)l->directory);
#pragma clang diagnostic pop
    for (int i = 0; i < 3 && rc == 0; i++) {
        long from = l->stream[i];
        if (from >= 0) {
            rc = posix_spawn_file_actions_adddup2(actions, (int)from, i);
        } else if (from == SAW_STREAM_FOLLOWS_STDOUT && (l->stream[1] >= 0 || saw_outlives_exec(1))) {
            rc = posix_spawn_file_actions_adddup2(actions, 1, i);
#ifdef __APPLE__
        } else if (saw_outlives_exec(i)) {
            /* POSIX_SPAWN_CLOEXEC_DEFAULT closes the standard three as well,
             * and naming one that is not open here fails the launch. */
            rc = posix_spawn_file_actions_addinherit_np(actions, i);
#endif
        }
    }
    long highest = 2;
    long limit = l->passed_count > 0 ? sysconf(_SC_OPEN_MAX) : -1;
    for (long i = 0; i < l->passed_count && rc == 0; i++) {
        long number = l->passed[2 * i + 1];
        /* What the child's `dup2` would answer, before Linux's loop below makes
         * an action for each number under this one. */
        if (limit >= 0 && number >= limit) return EBADF;
        rc = posix_spawn_file_actions_adddup2(actions, (int)l->passed[2 * i], (int)number);
        if (number > highest) highest = number;
    }
#ifndef __APPLE__
    for (long fd = 3; fd < highest && rc == 0; fd++) {
        if (!saw_launch_passes(l, fd)) rc = posix_spawn_file_actions_addclose(actions, (int)fd);
    }
    if (rc == 0) rc = posix_spawn_file_actions_addclosefrom_np(actions, (int)highest + 1);
#endif
    return rc;
}

/* Closes every descriptor from `low` to `high`; async-signal-safe, for the
 * child between `fork` and `execve`. */
static void saw_close_between(long low, long high, long table) {
#ifdef __APPLE__
    for (long fd = low; fd <= high && fd < table; fd++) close((int)fd);
#else
    (void)table;
    if (close_range((unsigned)low, (unsigned)high, 0) != 0) {
        for (long fd = low; fd <= high && fd < 1048576; fd++) close((int)fd);
    }
#endif
}

#ifdef __APPLE__
#include <libproc.h>
#include <sys/proc_info.h>
#endif

/* One more than the highest descriptor the child may have to close, which the
 * child cannot look up (`proc_pidinfo` is not safe after a `fork`). macOS's
 * table can hold some hundred thousand numbers under a raised limit, and
 * closing each costs tens of milliseconds a launch, so the list of open
 * descriptors is read here, before the `fork`, and the bound is the highest
 * of them and a margin for those another thread opens meanwhile. Linux closes a
 * whole range in one call. */
static long saw_close_limit(void) {
    long table = getdtablesize();
#ifdef __APPLE__
    enum { MARGIN = 1024 };
    int size = proc_pidinfo(getpid(), PROC_PIDLISTFDS, 0, NULL, 0);
    if (size <= 0) return table;
    size += 16 * (int)sizeof(struct proc_fdinfo);
    struct proc_fdinfo *open = malloc((size_t)size);
    if (open == NULL) return table;
    int got = proc_pidinfo(getpid(), PROC_PIDLISTFDS, 0, open, size);
    if (got <= 0) {
        free(open);
        return table;
    }
    long highest = 2;
    for (int i = 0; i < got / (int)sizeof(struct proc_fdinfo); i++) {
        if (open[i].proc_fd > highest) highest = open[i].proc_fd;
    }
    free(open);
    if (highest + 1 + MARGIN < table) table = highest + 1 + MARGIN;
#endif
    return table;
}

/* Closes everything above the standard three but the descriptors the child is
 * given and `keep`. */
static void saw_close_but(const saw_launch *l, long keep, long table) {
    long low = 3;
    for (;;) {
        long next = -1;
        for (long i = 0; i < l->passed_count; i++) {
            long number = l->passed[2 * i + 1];
            if (number >= low && (next < 0 || number < next)) next = number;
        }
        if (keep >= low && (next < 0 || keep < next)) next = keep;
        saw_close_between(low, next < 0 ? INT_MAX : next - 1, table);
        if (next < 0) return;
        low = next + 1;
    }
}

/* The child between `vfork` and `execve`: only async-signal-safe calls, since it shares this
 * process's memory and the parent's thread waits for it. A failure goes to `report` as an
 * error number. Never inlined and never returning, so that nothing of the caller's frame is
 * the child's to change. */
__attribute__((noinline, noreturn))
static void saw_forked_child(const saw_launch *l, const char *path, long join, long ignored, long terminal, int report,
                             long table) {
    struct sigaction disposition;
    memset(&disposition, 0, sizeof disposition);
    sigemptyset(&disposition.sa_mask);
    for (int number = 1; number < NSIG; number++) {
        if (number == SIGKILL || number == SIGSTOP) continue;
        disposition.sa_handler = (number < 63 && ((ignored >> number) & 1) != 0) ? SIG_IGN : SIG_DFL;
        sigaction(number, &disposition, NULL);
    }
    int failed = 0;
    if (l->leads_session) {
        if (setsid() < 0) failed = errno;
    } else if (l->leads_group) {
        if (setpgid(0, 0) != 0) failed = errno;
    } else if (join > 0) {
        if (setpgid(0, (pid_t)join) != 0) failed = errno;
    }
    /* The front is taken while every signal is still blocked: a process of a background group that
     * does not block `SIGTTOU` is stopped by `tcsetpgrp`, and the child is in the background until
     * this call. The signals stay blocked until the descriptors are closed (below): a Ctrl-Z that
     * stopped the child sooner would leave it holding every descriptor of its parent, among them the
     * report pipe of another thread's launch, which waits for that pipe to close. */
    if (failed == 0 && terminal >= 0) {
        /* A new session takes the terminal as its own, and is in front of it by that; a group of this
         * process's session is put in front of the terminal this session already has. */
        if (l->leads_session ? ioctl((int)terminal, TIOCSCTTY, 0) != 0 : tcsetpgrp((int)terminal, getpgrp()) != 0) failed = errno;
    }
    if (failed == 0 && l->directory >= 0 && fchdir((int)l->directory) != 0) failed = errno;
    for (int i = 0; i < 3 && failed == 0; i++) {
        long from = l->stream[i];
        if (from >= 0) {
            if (dup2((int)from, i) < 0) failed = errno;
        } else if (from == SAW_STREAM_FOLLOWS_STDOUT && (l->stream[1] >= 0 || saw_outlives_exec(1))) {
            if (dup2(1, i) < 0) failed = errno;
        }
    }
    for (long i = 0; i < l->passed_count && failed == 0; i++) {
        if (dup2((int)l->passed[2 * i], (int)l->passed[2 * i + 1]) < 0) failed = errno;
    }
    if (failed == 0) {
        saw_close_but(l, report, table);
        sigset_t none;
        sigemptyset(&none);
        sigprocmask(SIG_SETMASK, &none, NULL);
        execve(path, l->argv, l->env);
        failed = errno;
    }
    int code = failed;
    /* A launch that answered at a stop has closed the pipe's read end, and the write would end this child
     * by `SIGPIPE`: it ends with 127, as a shell's child does. */
    disposition.sa_handler = SIG_IGN;
    sigaction(SIGPIPE, &disposition, NULL);
    ssize_t written = write(report, &code, sizeof code);
    (void)written;
    _exit(127);
}

/* Puts the foreground group of `terminal` back to `previous` after a launch that failed once its child had
 * taken the front. */
static void saw_put_front_back(int terminal, pid_t previous) {
    if (tcgetpgrp(terminal) == previous) return;
    /* This process is in the background by now, and the call stops it unless `SIGTTOU` is blocked. */
    sigset_t ttou, before;
    sigemptyset(&ttou);
    sigaddset(&ttou, SIGTTOU);
    pthread_sigmask(SIG_BLOCK, &ttou, &before);
    (void)tcsetpgrp(terminal, previous);
    pthread_sigmask(SIG_SETMASK, &before, NULL);
}

/* How long the launch of a child in front waits for its report before it looks at the child, in
 * milliseconds. */
#define SAW_STOP_REST_MS 10

#ifdef __APPLE__
#include <mach/mach_init.h>
#include <mach/mach_port.h>
#include <mach/mach_traps.h>
#include <mach/task.h>
#include <mach/task_info.h>
#endif

/* Whether the child `pid`, which the system reports as stopped, is not suspended yet. macOS
 * reports a stop a moment before it suspends the child, and a SIGCONT sent in between is spent on
 * nothing: the child is suspended after it, and one whose only thread is in its SIGCONT handler
 * is let go on by no further one. A child that the signal met in the middle of its `execve` is
 * reported as stopped too and is never suspended: it runs on, and its stop is none. The name port
 * asked for here only informs. A child that this process may not ask about is taken at the
 * system's word. */
static int saw_stop_unfinished(long pid) {
#ifdef __APPLE__
    mach_port_t task = MACH_PORT_NULL;
    if (task_name_for_pid(mach_task_self(), (int)pid, &task) != KERN_SUCCESS) return 0;
    struct mach_task_basic_info now;
    mach_msg_type_number_t room = MACH_TASK_BASIC_INFO_COUNT;
    kern_return_t asked = task_info(task, MACH_TASK_BASIC_INFO, (task_info_t)&now, &room);
    mach_port_deallocate(mach_task_self(), task);
    return asked == KERN_SUCCESS && now.suspend_count == 0;
#else
    (void)pid;
    return 0;
#endif
}

/* Waits until the child `pid` has reported through `pipe_end`, which is closed on `execve`: 1 when
 * it reported a failure (in `*code`), 0 when the program began, or when the child is stopped, which
 * is a start that succeeded, or ended by a signal. With `watch_stop` the child is looked at between
 * rests by `waitid`, which leaves a stop for whoever waits for the child (`WNOWAIT`). */
static int saw_report_or_stop(int pipe_end, pid_t pid, int watch_stop, int *code) {
    for (;;) {
        if (watch_stop) {
            struct pollfd wait = {.fd = pipe_end, .events = POLLIN};
            int ready = poll(&wait, 1, SAW_STOP_REST_MS);
            if (ready == 0) {
                siginfo_t info;
                memset(&info, 0, sizeof info);
                if (waitid(P_PID, (id_t)pid, &info, WSTOPPED | WNOHANG | WNOWAIT) == 0 && info.si_pid == pid &&
                    info.si_code == CLD_STOPPED && !saw_stop_unfinished(pid)) {
                    return 0;
                }
                continue;
            }
            if (ready < 0) continue;
        }
        ssize_t got = read(pipe_end, code, sizeof *code);
        if (got < 0 && errno == EINTR) continue;
        return got == (ssize_t)sizeof *code;
    }
}

/* `saw_launch_in` for a child that ignores signals, which no `posix_spawn` can
 * start: an ignored disposition is inherited and no attribute sets one, so the
 * child sets its own between `vfork` and `execve`, and this process's
 * dispositions, watches and mask stay as they are. `vfork`, as `posix_spawn`
 * has it, copies neither the page tables nor, later, the pages another thread
 * writes, which makes a `fork` of a process with many threads slow beside
 * launches from other threads, and the calling thread waits until the child has
 * its program. Every signal is blocked here from before the `vfork` until it
 * returns, so that no handler of this process runs in the child. The child's
 * failure comes back through a close-on-exec pipe, which also works where
 * `vfork` shares no memory (Rosetta), as a failed spawn answers it.
 *
 * With `terminal` (a descriptor of this process, or -1) the child makes its group the foreground
 * group of that terminal itself before it runs the program, so there is no moment in which it
 * runs and is not in front. A launch that fails after it did so puts the front back to what
 * stood here before the launch. Such a child is made by `fork`: a Ctrl-Z typed after it took the
 * front stops it before its program, and a thread that `vfork` holds would wait for a stop that
 * nobody continues. The launch answers its pid once the child is stopped (`saw_report_or_stop`),
 * and the stop is left for whoever waits for the child. A child that leads a session (`terminal` too)
 * takes that terminal as its controlling terminal instead, which puts its group in front, and a
 * Ctrl-Z typed after that is held by the same care. */
static long saw_launch_forked(const saw_launch *l, const char *path, long join, long ignored, long terminal) {
    pid_t previous = -1;
    /* A child that leads a session has no front to put back: the terminal was no session's. */
    int puts_back = terminal >= 0 && !l->leads_session;
    if (puts_back) {
        previous = tcgetpgrp((int)terminal);
        if (previous < 0) return -(long)errno;
    }
    long highest = 2;
    for (long i = 0; i < l->passed_count; i++) {
        if (l->passed[2 * i + 1] > highest) highest = l->passed[2 * i + 1];
    }
    long table = saw_close_limit();
    int ends[2];
    int refused = saw_pipe_made(ends);
    if (refused != 0) return -(long)refused;
    /* Above every number the child is given, so that no `dup2` there replaces it. */
    int report = fcntl(ends[1], F_DUPFD_CLOEXEC, (int)highest + 1);
    int saved = errno;
    close(ends[1]);
    if (report < 0) {
        close(ends[0]);
        return -(long)(saved == EINVAL ? EMFILE : saved);
    }
    sigset_t all, before;
    sigfillset(&all);
    pthread_sigmask(SIG_BLOCK, &all, &before);
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    pid_t pid = terminal >= 0 ? fork() : vfork();
#pragma clang diagnostic pop
    if (pid == 0) saw_forked_child(l, path, join, ignored, terminal, report, table);
    saved = errno;
    pthread_sigmask(SIG_SETMASK, &before, NULL);
    close(report);
    if (pid < 0) {
        close(ends[0]);
        return -(long)saved;
    }
    int code = 0;
    int failed = saw_report_or_stop(ends[0], pid, terminal >= 0, &code);
    close(ends[0]);
    if (failed) {
        while (waitpid(pid, NULL, 0) < 0 && errno == EINTR) {}
        if (puts_back) saw_put_front_back((int)terminal, previous);
        return -(long)code;
    }
    return (long)pid;
}

/* A file that is not there or may not be executed is answered before any
 * launch, with the error the exec would give, so that a PATH search makes no
 * child for each entry it passes by, and so that these are reported where the
 * C library cannot report a failed exec: an x86_64 Linux program under
 * Rosetta, whose `vfork` shares no memory. Any other refusal of the check is
 * left to the exec. 0, or the negated error number to answer. The two launches
 * (`saw_launch_in`, `__saw_launch_in_place`) share it, so that a PATH search
 * passes the same entries in both. */
static long saw_launch_look(const saw_launch *l, const char *path) {
    int from = l->directory >= 0 ? (int)l->directory : AT_FDCWD;
    struct stat st;
    int refused = 0;
    if (fstatat(from, path, &st, 0) != 0) refused = errno;
    else if (S_ISDIR(st.st_mode)) refused = EACCES;
    else if (faccessat(from, path, X_OK, AT_EACCESS) != 0) refused = errno;
    if (refused == ENOENT || refused == ENOTDIR || refused == ELOOP || refused == ENAMETOOLONG || refused == EACCES) {
        return -(long)refused;
    }
    return 0;
}

/* Starts the program at `path`, exactly that file and no shell: its pid, or
 * the negated error number. The child has every signal at its default and none
 * blocked, whatever this process ignores, blocks or watches.
 *
 * The file is looked at first (`saw_launch_look`).
 *
 * `join` is 0, or the id of a group the child starts in, and `ignored` is 0, or
 * the signals the child ignores (`saw_launch_forked`); `terminal` is -1, or a
 * descriptor whose terminal the child takes the front of, which only that launch
 * can do. None of the three is part of `saw_launch`: the seed's runtime
 * (compiler/seed) lays that struct out and calls `__saw_launch`, and both are
 * compiled with this file. */
static long saw_launch_in(const saw_launch *l, const char *path, long join, long ignored, long terminal) {
    long refused = saw_launch_look(l, path);
    if (refused != 0) return refused;
    if (ignored != 0 || terminal >= 0) return saw_launch_forked(l, path, join, ignored, terminal);

    posix_spawn_file_actions_t actions;
    posix_spawnattr_t attributes;
    int rc = posix_spawn_file_actions_init(&actions);
    if (rc != 0) return -rc;
    rc = posix_spawnattr_init(&attributes);
    if (rc != 0) {
        posix_spawn_file_actions_destroy(&actions);
        return -rc;
    }
    sigset_t all, none;
    sigfillset(&all);
    sigemptyset(&none);
    short flags = POSIX_SPAWN_SETSIGDEF | POSIX_SPAWN_SETSIGMASK;
#ifdef __APPLE__
    flags |= POSIX_SPAWN_CLOEXEC_DEFAULT;
#endif
    /* A group of 0 is a new one led by the child. */
    pid_t group = 0;
    if (l->leads_session) flags |= POSIX_SPAWN_SETSID;
    else if (l->leads_group) flags |= POSIX_SPAWN_SETPGROUP;
    else if (join > 0) {
        flags |= POSIX_SPAWN_SETPGROUP;
        group = (pid_t)join;
    }
    pid_t pid = -1;
    rc = saw_launch_actions(l, &actions);
    if (rc == 0) rc = posix_spawnattr_setsigdefault(&attributes, &all);
    if (rc == 0) rc = posix_spawnattr_setsigmask(&attributes, &none);
    if (rc == 0) rc = posix_spawnattr_setpgroup(&attributes, group);
    if (rc == 0) rc = posix_spawnattr_setflags(&attributes, flags);
    if (rc == 0) rc = posix_spawn(&pid, path, &actions, &attributes, l->argv, l->env);
    posix_spawnattr_destroy(&attributes);
    posix_spawn_file_actions_destroy(&actions);
    return rc == 0 ? (long)pid : -(long)rc;
}

long __saw_launch(const saw_launch *l, const char *path) {
    return saw_launch_in(l, path, 0, 0, -1);
}

/* The same, starting the child in the process group `group`. */
long __saw_launch_joining(const saw_launch *l, const char *path, long group) {
    return saw_launch_in(l, path, group, 0, -1);
}

/* The same, with the host's signals whose bits `ignored` sets ignored by the child. */
long __saw_launch_ignoring(const saw_launch *l, const char *path, long group, long ignored) {
    return saw_launch_in(l, path, group, ignored, -1);
}

/* The same, and the child is in the foreground of the terminal `terminal` is open on before
 * it runs the program (`saw_launch_forked`); `group` is the group it joins, or 0 for its own. */
long __saw_launch_fronting(const saw_launch *l, const char *path, long group, long ignored, long terminal) {
    return saw_launch_in(l, path, group, ignored, terminal);
}

/* Whether `ignored` names only signals a child can ignore: bit n for the host's
 * signal n, none for 0, a number the host lacks, `SIGKILL` or `SIGSTOP`. */
long __saw_ignored_valid(long ignored) {
    if (ignored < 0 || (ignored & 1) != 0) return 0;
    for (int number = 1; number < 63; number++) {
        if (((ignored >> number) & 1) == 0) continue;
        if (number >= NSIG || number == SIGKILL || number == SIGSTOP) return 0;
    }
    return 1;
}

/* What a failed launch of `path` with error `code` says to the PATH search, by
 * execvp's rules (macOS libc's, which glibc's agree with on every file that
 * exists): 0 stops there and reports `code`; 1 tries the next entry; 2 tries
 * the next entry and reports `code` if no later one runs, which is how a
 * permission refusal waits for the rest of PATH; 3, no child could be made,
 * whatever the program. A failure on a file that is not there, whatever its
 * error (a restricted directory answers EPERM), only moves the search on. */
long __saw_launch_next(const saw_launch *l, const char *path, long code) {
    switch (code) {
    case EAGAIN:
    case ENOMEM:
    case EBADF:
    case EMFILE:
    case ENFILE:
        return 3;
    case ENOENT:
    case ENOTDIR:
    case ELOOP:
    case ENAMETOOLONG:
        return 1;
    case E2BIG:
        return 0;
    default:
        if (faccessat(l->directory >= 0 ? (int)l->directory : AT_FDCWD, path, F_OK, 0) != 0) return 1;
        return code == EACCES ? 2 : 0;
    }
}

/* A close-on-exec descriptor for the directory `path`, good for looking files
 * up from it and for entering it, which needs no permission to list it; or the
 * negated error number `chdir` would give. */
long __saw_directory_open(const char *path) {
#ifdef __APPLE__
    int fd = open(path, O_SEARCH | O_DIRECTORY | O_CLOEXEC);
#else
    int fd = open(path, O_PATH | O_DIRECTORY | O_CLOEXEC);
#endif
    if (fd < 0) return -errno;
    if (faccessat(fd, ".", X_OK, AT_EACCESS) != 0) {
        int saved = errno;
        close(fd);
        return -saved;
    }
    return fd;
}

/* A close-on-exec duplicate of `fd` at `lowest` or above, or the negated
 * tag. */
long __saw_descriptor_above(long fd, long lowest) {
    int copy = fcntl((int)fd, F_DUPFD_CLOEXEC, (int)lowest);
    return copy < 0 ? -__saw_rt_last_syserror() : copy;
}

/* The null device, close-on-exec, for a child to read (`write` 0) or write:
 * the descriptor, or the negated tag. */
long __saw_null_device(long write) {
    int fd = open(_PATH_DEVNULL, (write ? O_WRONLY : O_RDONLY) | O_CLOEXEC);
    return fd < 0 ? -__saw_rt_last_syserror() : fd;
}

/* Makes this process one whose ended children wait to be reaped, as every
 * pid a caller holds needs: a program started with SIGCHLD ignored has them
 * reaped by the system, which frees their pids. */
void __saw_keep_ended_children(void) {
    struct sigaction now;
    if (sigaction(SIGCHLD, NULL, &now) != 0) return;
    int ignored = (now.sa_flags & SA_SIGINFO) == 0 && now.sa_handler == SIG_IGN;
    if (!ignored && (now.sa_flags & SA_NOCLDWAIT) == 0) return;
    if (ignored) now.sa_handler = SIG_DFL;
    now.sa_flags &= ~SA_NOCLDWAIT;
    (void)sigaction(SIGCHLD, &now, NULL);
}

/* How the child `pid` ended, leaving it to be reaped: rt/ABI.md. macOS reports
 * a stopped child too, which `waitid` was not asked for and which has not
 * ended. */
long __saw_rt_proc_exit_status(long pid) {
    if (pid < 1 || pid > INT_MAX) return -__saw_classify_code(EINVAL);
    siginfo_t info;
    for (;;) {
        memset(&info, 0, sizeof info);
        if (waitid(P_PID, (id_t)pid, &info, WEXITED | WNOWAIT | WNOHANG) == 0) break;
        if (errno != EINTR) return -__saw_rt_last_syserror();
    }
    if (info.si_pid != 0) {
        if (info.si_code == CLD_EXITED) return info.si_status & 255;
        if (info.si_code == CLD_KILLED || info.si_code == CLD_DUMPED) return 256 + info.si_status;
    }
    return -__saw_classify_code(EAGAIN);
}

/* The stops that `__saw_rt_proc_change` took before the system had finished them, each the child's
 * pid above its signal, 0 for a free place. The system reports a taken stop no more, so it is said
 * from here once the child is suspended. An entry goes as soon as anything else is said of its
 * child, so one that outlives its child says nothing of a later child with the same pid: a stop of
 * that one is reported by the system first. */
#define SAW_OWED_STOPS 64
static uint64_t saw_owed_stops[SAW_OWED_STOPS];

/* Held over each `__saw_rt_proc_change`, whose questions never wait. Of two threads that ask about
 * one child, the second would otherwise drop the stop that the first has just kept: it looked before
 * that stop was taken, and says what it looked at after. */
static pthread_mutex_t saw_change_mutex = PTHREAD_MUTEX_INITIALIZER;

/* Keeps the stop of `pid` by `number` to be said later: 0 when there is no place. */
static int saw_owe_stop(long pid, int number) {
    for (int i = 0; i < SAW_OWED_STOPS; i++) {
        if (saw_owed_stops[i] != 0) continue;
        saw_owed_stops[i] = (uint64_t)pid << 32 | (uint64_t)number;
        return 1;
    }
    return 0;
}

/* Takes the kept stop of `pid`: its signal, or 0 for none. With
 * `finished` a stop that the system has not finished yet stays. */
static int saw_take_owed_stop(long pid, int finished) {
    for (int i = 0; i < SAW_OWED_STOPS; i++) {
        uint64_t owed = saw_owed_stops[i];
        if (owed >> 32 != (uint64_t)pid) continue;
        if (finished && saw_stop_unfinished(pid)) return 0;
        saw_owed_stops[i] = 0;
        return (int)(owed & 0xffffffff);
    }
    return 0;
}

/* What happened to the child `pid` that has not been said: rt/ABI.md. The end is
 * asked first, without taking it, so that a stop nobody heard of never hides
 * it. A stop or a continue is looked at before it is taken, so that a stop the system
 * has not finished is left for the next call, and the third call takes it, which is
 * what says it once. What it takes can still be another stop than the one looked at, and
 * macOS answers a question about a continue alone with a stop when the child stops again
 * meanwhile, so a taken stop is asked about too, and kept when it is not finished
 * (`saw_owed_stops`). Linux answers ECHILD to a question about stops alone once the
 * child has ended, and the end is then asked again. */
static long saw_change_of(long pid) {
    siginfo_t info;
    for (;;) {
        memset(&info, 0, sizeof info);
        if (waitid(P_PID, (id_t)pid, &info, WEXITED | WNOWAIT | WNOHANG) != 0) {
            if (errno == EINTR) continue;
            return -__saw_rt_last_syserror();
        }
        if (info.si_pid != 0) {
            (void)saw_take_owed_stop(pid, 0);
            if (info.si_code == CLD_EXITED) return info.si_status & 255;
            if (info.si_code == CLD_KILLED || info.si_code == CLD_DUMPED) return 256 + info.si_status;
        }
        memset(&info, 0, sizeof info);
        if (waitid(P_PID, (id_t)pid, &info, WSTOPPED | WCONTINUED | WNOWAIT | WNOHANG) != 0) {
            if (errno == EINTR || errno == ECHILD) continue;
            return -__saw_rt_last_syserror();
        }
        if (info.si_pid == 0) {
            int owed = saw_take_owed_stop(pid, 1);
            return owed != 0 ? 512 + owed : -__saw_classify_code(EAGAIN);
        }
        if (info.si_code == CLD_STOPPED && saw_stop_unfinished(pid)) return -__saw_classify_code(EAGAIN);
        /* Only the kind that was looked at: a child that went on and stopped again meanwhile has
         * a stop that nobody asked about. */
        int kind = info.si_code == CLD_CONTINUED ? WCONTINUED : WSTOPPED;
        memset(&info, 0, sizeof info);
        if (waitid(P_PID, (id_t)pid, &info, kind | WNOHANG) != 0) {
            if (errno == EINTR || errno == ECHILD) continue;
            return -__saw_rt_last_syserror();
        }
        if (info.si_pid == 0) return -__saw_classify_code(EAGAIN);
        (void)saw_take_owed_stop(pid, 0);
        if (info.si_code == CLD_CONTINUED) return 1024;
        if (info.si_code == CLD_STOPPED) {
            /* With no place left the stop is said at the system's word, rather than never. */
            if (saw_stop_unfinished(pid) && saw_owe_stop(pid, info.si_status)) return -__saw_classify_code(EAGAIN);
            return 512 + info.si_status;
        }
    }
}

long __saw_rt_proc_change(long pid) {
    if (pid < 1 || pid > INT_MAX) return -__saw_classify_code(EINVAL);
    pthread_mutex_lock(&saw_change_mutex);
    long answer = saw_change_of(pid);
    pthread_mutex_unlock(&saw_change_mutex);
    return answer;
}

#ifdef __APPLE__
#include <libproc.h>
#include <sys/proc.h>
#include <sys/sysctl.h>
#else
#include <dirent.h>
#endif

/* The one walk of a group's members, which both `__saw_rt_proc_group_running`
 * and `__saw_rt_proc_group_memory` make: `visit` is called with `context` for each
 * member that has not ended, and sets `*leader_runs` when the leader is one. The
 * answer is 0, or the negated tag of a listing that could not be made. */
typedef void (*saw_member_visit)(pid_t pid, void *context);

static long saw_visit_members(long group, saw_member_visit visit, void *context, int *leader_runs) {
#ifdef __APPLE__
    int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_PGRP, (int)group};
    struct kinfo_proc *members = NULL;
    size_t size = 0;
    for (;;) {
        size = 0;
        if (sysctl(mib, 4, NULL, &size, NULL, 0) != 0) {
            int saved = errno;
            free(members);
            return -__saw_classify_code(saved);
        }
        /* Room for the members that join before the second call. */
        size += 8 * sizeof(struct kinfo_proc);
        free(members);
        members = malloc(size);
        if (members == NULL) return -__saw_classify_code(ENOMEM);
        if (sysctl(mib, 4, members, &size, NULL, 0) == 0) break;
        if (errno != ENOMEM) {
            int saved = errno;
            free(members);
            return -__saw_classify_code(saved);
        }
    }
    for (size_t i = 0; i < size / sizeof(struct kinfo_proc); i++) {
        if (members[i].kp_proc.p_stat == SZOMB) continue;
        pid_t pid = members[i].kp_proc.p_pid;
        if (pid == (pid_t)group) *leader_runs = 1;
        visit(pid, context);
    }
    free(members);
#else
    DIR *proc = opendir("/proc");
    if (proc == NULL) return -__saw_rt_last_syserror();
    struct dirent *entry;
    for (;;) {
        errno = 0;
        entry = readdir(proc);
        if (entry == NULL) {
            int saved = errno;
            if (saved != 0) {
                closedir(proc);
                return -__saw_classify_code(saved);
            }
            break;
        }
        if (entry->d_name[0] < '1' || entry->d_name[0] > '9') continue;
        pid_t pid = (pid_t)strtol(entry->d_name, NULL, 10);
        /* Only a member's `stat` is opened: with no descriptor to spare, a look
         * at every process would find nobody. */
        if (getpgid(pid) != (pid_t)group) continue;
        char path[64];
        snprintf(path, sizeof path, "/proc/%.20s/stat", entry->d_name);
        int fd = open(path, O_RDONLY | O_NOCTTY | O_CLOEXEC);
        if (fd < 0) {
            int saved = errno;
            /* A process that ended since the listing is no member; no other
             * failure says so. */
            if (saved == ENOENT || saved == ESRCH) continue;
            closedir(proc);
            return -__saw_classify_code(saved);
        }
        char text[512];
        ssize_t n = read(fd, text, sizeof text - 1);
        int saved = errno;
        close(fd);
        if (n < 0) {
            if (saved == ENOENT || saved == ESRCH) continue;
            closedir(proc);
            return -__saw_classify_code(saved);
        }
        text[n] = 0;
        /* `pid (name) state parent group ...`: the name may hold spaces and
         * parentheses, and only numbers follow the state after its last one. The
         * 17th of them is `num_threads`. */
        char *name_end = strrchr(text, ')');
        if (name_end == NULL || name_end[1] != ' ' || name_end[2] == 0) continue;
        char state = name_end[2];
        long fields[17] = {0};
        char *at = name_end + 3;
        for (int i = 0; i < 17; i++) {
            char *after;
            fields[i] = strtol(at, &after, 10);
            if (after == at) break;
            at = after;
        }
        /* A zombie whose other threads run is a process that runs: its main thread
         * has ended by `pthread_exit` and /proc says Z for all. */
        int ended = state == 'X' || state == 'x' || (state == 'Z' && fields[16] <= 1);
        if (ended) continue;
        if (pid == (pid_t)group) *leader_runs = 1;
        visit(pid, context);
    }
    closedir(proc);
#endif
    return 0;
}

/* The members of `group` and the child that has its id, which runs wherever it
 * has moved to, each visited once: 0, or the negated tag of a look that could not
 * be made. The child itself is asked by `waitid`, as its end is. */
static long saw_visit_group(long group, saw_member_visit visit, void *context) {
    if (group < 1 || group > INT_MAX) return -__saw_classify_code(EINVAL);
    int leader_runs = 0;
    long listed = saw_visit_members(group, visit, context, &leader_runs);
    if (listed < 0) return listed;
    if (!leader_runs) {
        long end = __saw_rt_proc_exit_status(group);
        if (end == -__saw_classify_code(EAGAIN)) {
            visit((pid_t)group, context);
        } else if (end < 0) {
            return end;
        }
    }
    return 0;
}

/* What a look finds: whether this process may signal a running member. */
typedef struct {
    int reachable;
    int others;
} saw_look;

static void saw_look_at(pid_t pid, void *context) {
    saw_look *look = (saw_look *)context;
    errno = 0;
    if (kill(pid, 0) != 0 && errno == EPERM) {
        look->others = 1;
    } else {
        look->reachable = 1;
    }
}

/* What a look at the group `group`, and the child that has its id, finds
 * (rt/ABI.md): 0 when nobody runs, 1 when somebody runs whom a signal of this
 * process reaches or who is on its way out, 2 when all who run are another
 * user's, or the negated tag of a look that could not be made. A member that has
 * ended and is not reaped yet is listed as a zombie and does not run.
 *
 * Each running member is asked with `kill(member, 0)`: 0 reaches it, ESRCH says it
 * is on its way out (as does 0, for a process whose exit is slow, which both hosts
 * still reach), and EPERM that it is another user's. `killpg` cannot tell, since
 * macOS answers it EPERM for a group of nothing but ended members, for one that
 * is exiting and for another user's alike. The child itself is asked by `waitid`,
 * as its end is, since it runs wherever it has moved to. */
long __saw_rt_proc_group_running(long group) {
    saw_look look = {0, 0};
    long failed = saw_visit_group(group, saw_look_at, &look);
    if (failed < 0) return failed;
    return look.reachable ? 1 : look.others ? 2 : 0;
}

/* The bytes of memory process `pid` holds, or 0 for one that has ended, that is
 * another user's, or that the system will not say. macOS reports the physical
 * footprint, which counts memory that is compressed or swapped; Linux adds the
 * resident set and the swap from the process's `status`, with no per-mapping
 * walk, so a page two members share counts for each. */
#ifdef __APPLE__
static long saw_process_memory(pid_t pid) {
    struct rusage_info_v2 info;
    if (proc_pid_rusage(pid, RUSAGE_INFO_V2, (rusage_info_t *)&info) != 0) return 0;
    return (long)info.ri_phys_footprint;
}
#else
/* The kilobytes the line `key` of a `status` text gives, as bytes, or 0. */
static long saw_status_bytes(const char *text, const char *key) {
    const char *at = strstr(text, key);
    if (at == NULL) return 0;
    return strtol(at + strlen(key), NULL, 10) * 1024;
}

static long saw_process_memory(pid_t pid) {
    char path[64];
    snprintf(path, sizeof path, "/proc/%ld/status", (long)pid);
    int fd = open(path, O_RDONLY | O_NOCTTY | O_CLOEXEC);
    if (fd < 0) return 0;
    char text[8192];
    ssize_t n = read(fd, text, sizeof text - 1);
    close(fd);
    if (n <= 0) return 0;
    text[n] = 0;
    return saw_status_bytes(text, "\nVmRSS:") + saw_status_bytes(text, "\nVmSwap:");
}
#endif

static void saw_add_memory(pid_t pid, void *context) {
    *(long *)context += saw_process_memory(pid);
}

long __saw_rt_proc_group_memory(long group) {
    long total = 0;
    long failed = saw_visit_group(group, saw_add_memory, &total);
    return failed < 0 ? failed : total;
}

/* ---- The message of a stack overflow -----------------------------------
 * What it says and when is rt/ABI.md, "A stack overflow". It is C because the
 * kernel calls the handler with a `ucontext_t`, whose layout is per host.
 *
 * A fault on a stack with no room left cannot be handled on that stack, so
 * the main thread, and each thread the runtime starts, has an alternate one.
 * The handler compares the faulting address with the bounds of the thread's
 * own stack, read when the thread starts because a handler may not ask for
 * them. Every other fault goes on to the default disposition with nothing
 * said.
 *
 * All of it stands down unless `__saw_rt_main_start` ran and found SIGSEGV or
 * SIGBUS at its default disposition: a sanitizer or a C library that handles
 * them keeps doing so (SL-313). */
#include <signal.h>
#include <stdint.h>
#include <sys/ucontext.h>
#ifdef __APPLE__
#include <dlfcn.h>
#include <mach-o/getsect.h>
#include <mach-o/loader.h>
#else
#include <link.h>
#include <sys/auxv.h>
#endif

/* The least alternate stack the runtime asks for, and what the handler's own
 * frames get beyond the least the kernel accepts. */
#define SAW_ALTERNATE_LEAST ((size_t)16384)
#define SAW_ALTERNATE_HANDLER ((size_t)8192)
/* The main thread's alternate stack is static, so its size is fixed here: past
 * what a kernel with wide vector registers asks for. */
#define SAW_ALTERNATE_MAIN ((size_t)65536)
/* More than the trampoline's frame takes beside its alternate stack. */
#define SAW_TRAMPOLINE_FRAME ((size_t)1024)
/* A file name's limit on every host is below this, so a line is never cut. */
#define SAW_OVERFLOW_LINE 512

/* One thread's stack. An overflow faults within `guard` bytes below `low`,
 * since every frame touches each page it takes. */
typedef struct {
    uintptr_t low;
    size_t guard;
    size_t size;
    int is_main;
} saw_stack;

/* The calling thread's `saw_stack`, NULL on a thread the runtime did not
 * start. A pthread key rather than `_Thread_local`, whose first use on a
 * thread allocates on macOS; reading a key takes no lock and allocates
 * nothing on either host, so the handler may. */
static pthread_key_t saw_stack_key;
/* Written once, before the program starts a thread. */
static int saw_stack_armed;
static size_t saw_stack_page;
static size_t saw_alternate_size;

/* The program's own image: its name, the address its offsets count from, and
 * its code's range. */
static const char *saw_image_name;
static uintptr_t saw_image_base;
static uintptr_t saw_image_low;
static uintptr_t saw_image_high;

typedef struct {
    char text[SAW_OVERFLOW_LINE];
    size_t len;
} saw_line;

static void saw_line_text(saw_line *line, const char *text) {
    while (*text != 0 && line->len < sizeof line->text)
        line->text[line->len++] = *text++;
}

static void saw_line_number(saw_line *line, uintptr_t value, unsigned base) {
    char digits[24];
    size_t at = sizeof digits - 1;
    digits[at] = 0;
    do {
        digits[--at] = "0123456789abcdef"[value % base];
        value /= base;
    } while (value != 0);
    saw_line_text(line, digits + at);
}

static uintptr_t saw_fault_pc(const void *context) {
    const ucontext_t *u = context;
#if defined(__APPLE__) && defined(__arm64__)
    return (uintptr_t)__darwin_arm_thread_state64_get_pc(u->uc_mcontext->__ss);
#elif defined(__linux__) && defined(__x86_64__)
    return (uintptr_t)u->uc_mcontext.gregs[REG_RIP];
#elif defined(__linux__) && defined(__aarch64__)
    return (uintptr_t)u->uc_mcontext.pc;
#else
#error "no way to read the faulting instruction's address on this target"
#endif
}

/* Writes the one line, with one `write`: the dying thread may hold any lock,
 * the output lock and the allocator's among them. */
static void saw_overflow_report(const saw_stack *stack, uintptr_t pc) {
    saw_line line;
    line.len = 0;
    saw_line_text(&line, "fatal: stack overflow on ");
    saw_line_text(&line, stack->is_main ? "the main thread (" : "a spawned thread (");
    saw_line_number(&line, stack->size / 1024, 10);
    saw_line_text(&line, " KiB stack), at ");
    if (pc >= saw_image_low && pc < saw_image_high) {
        saw_line_text(&line, saw_image_name);
        saw_line_text(&line, "+0x");
        saw_line_number(&line, pc - saw_image_base, 16);
    } else {
        saw_line_text(&line, "0x");
        saw_line_number(&line, pc, 16);
    }
    saw_line_text(&line, "\n");
    /* A write to a pipe nobody reads would leave a SIGPIPE pending, which could
     * end the process in place of the fault. */
    signal(SIGPIPE, SIG_IGN);
    (void)!write(2, line.text, line.len);
}

/* Reports an overflow of the calling thread's stack, then hands the fault on:
 * with the default disposition back, the instruction faults again when this
 * returns, and the process ends as it would have with no handler. A signal
 * somebody sent does not fault again, so it is raised again. Linux marks one
 * with a code of zero or less. macOS does not mark it, and gives it the
 * address of the thread's last page fault, so there every signal is raised
 * again; the crash report still names the fault, its address and its frame. */
static void saw_fault_handler(int sig, siginfo_t *info, void *context) {
#ifdef __APPLE__
    int is_fault = 1;
    int raised_again = 1;
#else
    int is_fault = info->si_code > 0;
    int raised_again = !is_fault;
#endif
    /* The process ends by this signal whatever comes next, so a raw terminal
     * goes back now. */
    saw_terminal_restore();
    const saw_stack *stack = pthread_getspecific(saw_stack_key);
    uintptr_t at = (uintptr_t)info->si_addr;
    if (is_fault && stack != NULL && at < stack->low && stack->low - at <= stack->guard)
        saw_overflow_report(stack, saw_fault_pc(context));
    struct sigaction standard;
    memset(&standard, 0, sizeof standard);
    standard.sa_handler = SIG_DFL;
    /* Another thread may be overflowing at this moment: without the flag, its
     * signal would be delivered on the stack it has run out of. */
    standard.sa_flags = SA_ONSTACK;
    sigaction(sig, &standard, NULL);
    if (raised_again)
        raise(sig);
}

/* Whether `sig` still has its default disposition. */
static int saw_fault_unclaimed(int sig) {
    struct sigaction now;
    return sigaction(sig, NULL, &now) == 0 && now.sa_handler == SIG_DFL;
}

static int saw_fault_claim(int sig) {
    struct sigaction mine;
    memset(&mine, 0, sizeof mine);
    mine.sa_sigaction = saw_fault_handler;
    sigfillset(&mine.sa_mask);
    mine.sa_flags = SA_SIGINFO | SA_ONSTACK;
    return sigaction(sig, &mine, NULL) == 0;
}

/* Fills in the calling thread's bounds; 0 when the system does not give them,
 * and then the thread's overflow says nothing. */
static int saw_stack_bounds(saw_stack *stack) {
#ifdef __APPLE__
    pthread_t self = pthread_self();
    stack->size = pthread_get_stacksize_np(self);
    stack->low = (uintptr_t)pthread_get_stackaddr_np(self) - stack->size;
    return 1;
#else
    pthread_attr_t attr;
    void *low = NULL;
    if (pthread_getattr_np(pthread_self(), &attr) != 0)
        return 0;
    int rc = pthread_attr_getstack(&attr, &low, &stack->size);
    pthread_attr_destroy(&attr);
    stack->low = (uintptr_t)low;
    return rc == 0;
#endif
}

#ifdef __APPLE__
static int saw_image_read(void) {
    Dl_info found;
    unsigned long size = 0;
    if (dladdr((const void *)&saw_image_name, &found) == 0)
        return 0;
    const uint8_t *text = getsegmentdata((const struct mach_header_64 *)found.dli_fbase, "__TEXT", &size);
    if (text == NULL)
        return 0;
    saw_image_name = getprogname();
    saw_image_base = (uintptr_t)found.dli_fbase;
    saw_image_low = (uintptr_t)text;
    saw_image_high = (uintptr_t)text + size;
    return 1;
}
#else
/* The first object `dl_iterate_phdr` lists is the program. */
static int saw_image_first(struct dl_phdr_info *object, size_t size, void *unused) {
    (void)size;
    (void)unused;
    saw_image_base = object->dlpi_addr;
    for (int i = 0; i < object->dlpi_phnum; i++) {
        const ElfW(Phdr) *part = &object->dlpi_phdr[i];
        if (part->p_type != PT_LOAD || (part->p_flags & PF_X) == 0)
            continue;
        uintptr_t low = saw_image_base + part->p_vaddr;
        if (saw_image_high == 0 || low < saw_image_low)
            saw_image_low = low;
        if (low + part->p_memsz > saw_image_high)
            saw_image_high = low + part->p_memsz;
    }
    return 1;
}

static int saw_image_read(void) {
    saw_image_name = program_invocation_short_name;
    return dl_iterate_phdr(saw_image_first, NULL) == 1;
}
#endif

/* The size of an alternate stack: the least macOS accepts, and on Linux the
 * larger of `SAW_ALTERNATE_LEAST` and what the kernel's signal frame needs
 * beside the handler's own. */
static size_t saw_alternate_bytes(void) {
#ifdef __APPLE__
    return MINSIGSTKSZ;
#else
    size_t size = SAW_ALTERNATE_LEAST;
#ifdef AT_MINSIGSTKSZ
    size_t frame = getauxval(AT_MINSIGSTKSZ);
    if (frame + SAW_ALTERNATE_HANDLER > size)
        size = frame + SAW_ALTERNATE_HANDLER;
#endif
    return size;
#endif
}

/* The seam the hosted C entry calls before `main`'s program, on the main
 * thread and before any other exists. A step that fails leaves the default
 * dispositions, so an overflow ends the process with no message. */
void __saw_rt_main_start(void) {
    static char alternate[SAW_ALTERNATE_MAIN] __attribute__((aligned(16)));
    static saw_stack stack;
    int segv = saw_fault_unclaimed(SIGSEGV);
    int bus = saw_fault_unclaimed(SIGBUS);
    if (!segv && !bus)
        return;
    saw_stack_page = (size_t)getpagesize();
    saw_alternate_size = saw_alternate_bytes();
    if (saw_alternate_size > sizeof alternate || !saw_image_read())
        return;
    if (pthread_key_create(&saw_stack_key, NULL) != 0)
        return;
    /* A library's constructor may have given this thread an alternate stack,
     * which serves the handler too. */
    stack_t mine = { .ss_sp = alternate, .ss_size = saw_alternate_size, .ss_flags = 0 };
    stack_t before;
    if (sigaltstack(NULL, &before) != 0)
        return;
    if ((before.ss_flags & SS_DISABLE) && sigaltstack(&mine, NULL) != 0)
        return;
    if (saw_stack_bounds(&stack)) {
        stack.guard = saw_stack_page;
        stack.is_main = 1;
        pthread_setspecific(saw_stack_key, &stack);
    }
    if (segv)
        segv = saw_fault_claim(SIGSEGV);
    if (bus)
        bus = saw_fault_claim(SIGBUS);
    saw_stack_armed = segv || bus;
}

/* What `saw_thread_main` is handed: the thread's entry, and what the
 * creating thread asked of the system for it. */
typedef struct {
    void *(*entry)(void *);
    void *env;
    size_t guard;
    size_t enlarged;
} saw_thread_start;

/* THE TRAMPOLINE of every thread the runtime starts once the main thread is
 * armed. The alternate stack is in this frame, at the far end of the stack
 * from the guard, so it needs no allocation. It is taken back before the
 * frame goes: the code that ends the thread runs where the buffer was. What
 * was set before is put back rather than disabled, since a sanitizer frees
 * the one it finds. */
static void *saw_thread_main(void *passed) {
    saw_thread_start start = *(saw_thread_start *)passed;
    free(passed);
    char alternate[saw_alternate_size] __attribute__((aligned(16)));
    stack_t mine = { .ss_sp = alternate, .ss_size = saw_alternate_size, .ss_flags = 0 };
    stack_t before;
    saw_stack stack;
    int armed = sigaltstack(&mine, &before) == 0;
    if (armed && saw_stack_bounds(&stack)) {
        stack.guard = start.guard;
        stack.size -= start.enlarged;
        stack.is_main = 0;
        pthread_setspecific(saw_stack_key, &stack);
    }
    void *result = start.entry(start.env);
    if (armed) {
        pthread_setspecific(saw_stack_key, NULL);
        /* macOS checks the size even when the flags disable the stack. */
        if (before.ss_flags & SS_DISABLE)
            before.ss_size = saw_alternate_size;
        sigaltstack(&before, NULL);
    }
    return result;
}

/* `pthread_create` through the trampoline, on a stack larger than the
 * platform's default by what the trampoline's frame takes, in whole pages, so
 * the thread's own code has the room it would have without one. Returns the
 * error number. */
static int saw_thread_create(pthread_t *thread, void *(*entry)(void *), void *env) {
    saw_thread_start *start = malloc(sizeof *start);
    if (start == NULL)
        return ENOMEM;
    start->entry = entry;
    start->env = env;
    size_t frame = saw_alternate_size + SAW_TRAMPOLINE_FRAME;
    start->enlarged = (frame + saw_stack_page - 1) / saw_stack_page * saw_stack_page;
    pthread_attr_t attr;
    size_t size = 0;
    int rc = pthread_attr_init(&attr);
    if (rc == 0) {
        rc = pthread_attr_getstacksize(&attr, &size);
        if (rc == 0)
            rc = pthread_attr_getguardsize(&attr, &start->guard);
        if (rc == 0)
            rc = pthread_attr_setstacksize(&attr, size + start->enlarged);
        if (rc == 0)
            rc = pthread_create(thread, &attr, saw_thread_main, start);
        pthread_attr_destroy(&attr);
    }
    if (rc != 0)
        free(start);
    return rc;
}

/* `Exhausted` in the portable tag table (rt/ABI.md). */
#define SAW_TAG_EXHAUSTED 15L

/* ---- DF-113b: no C function-pointer type -------------------------------
 * `entry` is a raw `void *(*)(void *)` start routine, which Saw cannot
 * forward. Stores the `pthread_t` as a word through `handle_out`, where spawn
 * codegen keeps it for `__saw_rt_thread_join`, and returns 0 or the negated
 * tag. `pthread_create`'s EAGAIN is a thread limit, which a retry does not
 * fix, so it is `Exhausted` rather than the classifier's `WouldBlock`; the raw
 * code stays stamped (SL-768). */
long __saw_rt_thread_spawn(void *(*entry)(void *), void *env, long *handle_out) {
    pthread_t t;
    int rc = saw_stack_armed ? saw_thread_create(&t, entry, env) : pthread_create(&t, NULL, entry, env);
    if (rc != 0) {
        long tag = __saw_classify_code(rc);
        return rc == EAGAIN ? -SAW_TAG_EXHAUSTED : -tag;
    }
    *handle_out = (long)t;
    return 0;
}

/* ---- DF-113b, plus no atomics over raw memory (design 242) --------------
 * `Thread<T>.detach()`. Detaches the OS thread, then settles which side frees
 * the control block. The word at `+2 words` holds the block's size while both
 * sides are live; exchanging 0 into it returns a negative `-size` if the
 * thread already exited, and then the caller owns the block, so this returns
 * 1. Otherwise the thread's exit sees the 0 and frees it, and this returns 0.
 * It never frees the block: the caller knows the result type, whose value has
 * to be destroyed before the block goes (SL-765). The layout is frozen in
 * rt/ABI.md. `pthread_detach` cannot fail here: the handle's own fate flag
 * lets a thread be detached once, and never after a join. */
long __saw_rt_thread_detach(void *ctrl) {
    unsigned char *cb = (unsigned char *)ctrl;
    pthread_t t;
    memcpy(&t, cb, sizeof(pthread_t));
    pthread_detach(t);
    long *state = (long *)(void *)(cb + 2 * sizeof(void *));
    long prev = __atomic_exchange_n(state, (long)0, __ATOMIC_ACQ_REL);
    return prev < 0 ? 1 : 0;
}

/* ---- File status and the file seams -------------------------------------
 * `struct stat` differs between macOS and Linux and between Linux's
 * architectures, the file-type bits and the `AT_*`, `UTIME_*` and `*_OK`
 * values are macros, and `struct timespec` is passed by address. What std
 * reads of a file goes out in a record of the ABI's own, one `Int64` a word
 * (rt/ABI.md, "The file status record"). In C because Saw sees neither the
 * layouts nor the macros (DF-113a).
 *
 * Every call that may answer EINTR is retried here, and none of these seams
 * waits or keeps a lock across a call but `__saw_rt_fs_creation_mask`. */
#include <stdint.h>
#include <dirent.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/time.h>
#ifdef __linux__
#include <sys/sysmacros.h>
#endif

#define SAW_TAG_INVALID 14L

#define SAW_STATUS_WORDS 19L

/* Reads a seam's `directory` and the name it goes with, before the host is
 * asked: -1 is a path as any program gives it, looked up from the working
 * directory; any other number is the descriptor of an open directory, and the
 * path is then one component of it. An empty name, `.`, `..` (which only
 * `__saw_rt_fs_directory_open` takes, alone) or a name with a `/` is `-Invalid`,
 * since a link inside a longer name leads out of the directory. Every seam that
 * takes a `directory` asks this first. */
static long saw_at(long directory, const char *path, int allow_parent, int *descriptor) {
    if (directory == -1) {
        *descriptor = AT_FDCWD;
        return 0;
    }
    if (directory < 0 || directory > INT_MAX) return saw_refuse(SAW_TAG_INVALID);
    if (path[0] == 0 || strchr(path, '/') != NULL || strcmp(path, ".") == 0
        || (!allow_parent && strcmp(path, "..") == 0))
        return saw_refuse(SAW_TAG_INVALID);
    *descriptor = (int)directory;
    return 0;
}

#define SAW_RETRY(rc, call) do { (rc) = (call); } while ((rc) < 0 && errno == EINTR)

typedef struct {
    mode_t mode;                 /* with its type bits */
    int64_t size, links, owner, group, allocated;
    uint64_t device, inode;
    int64_t major, minor;
    int64_t seconds[4], nanoseconds[4];   /* accessed, modified, changed, created */
    int has_created;
} saw_plain;

static int64_t saw_status_kind(mode_t mode) {
    if (S_ISREG(mode)) return 0;
    if (S_ISDIR(mode)) return 1;
    if (S_ISLNK(mode)) return 2;
    if (S_ISFIFO(mode)) return 4;
    if (S_ISSOCK(mode)) return 5;
    if (S_ISCHR(mode)) return 6;
    if (S_ISBLK(mode)) return 7;
    return 3;
}

static void saw_plain_from_stat(const struct stat *st, saw_plain *p) {
    p->mode = st->st_mode;
    p->size = (int64_t)st->st_size;
    p->links = (int64_t)st->st_nlink;
    p->owner = (int64_t)st->st_uid;
    p->group = (int64_t)st->st_gid;
    p->allocated = (int64_t)st->st_blocks * 512;
#ifdef __APPLE__
    p->device = (uint64_t)(uint32_t)st->st_dev;
#else
    p->device = (uint64_t)st->st_dev;
#endif
    p->inode = (uint64_t)st->st_ino;
    int device_node = S_ISCHR(st->st_mode) || S_ISBLK(st->st_mode);
    p->major = device_node ? (int64_t)major(st->st_rdev) : 0;
    p->minor = device_node ? (int64_t)minor(st->st_rdev) : 0;
#ifdef __APPLE__
    const struct timespec *t[4] = { &st->st_atimespec, &st->st_mtimespec, &st->st_ctimespec,
                                    &st->st_birthtimespec };
    p->has_created = 1;
#else
    const struct timespec *t[4] = { &st->st_atim, &st->st_mtim, &st->st_ctim, NULL };
    p->has_created = 0;
#endif
    for (int k = 0; k < 4; k++) {
        p->seconds[k] = t[k] ? (int64_t)t[k]->tv_sec : 0;
        p->nanoseconds[k] = t[k] ? (int64_t)t[k]->tv_nsec : -1;
    }
}

#ifdef __linux__
/* statx names a file's creation time where the kernel and the file system keep
 * one; the answer's mask says whether it did. A kernel without the call (or a
 * sandbox that filters it, which answers EPERM) leaves the caller to stat(2). */
static int saw_plain_from_statx(int dirfd, const char *path, int flags, saw_plain *p) {
    struct statx sx;
    int rc;
    SAW_RETRY(rc, (int)statx(dirfd, path, flags | AT_STATX_SYNC_AS_STAT,
                             STATX_BASIC_STATS | STATX_BTIME, &sx));
    if (rc != 0) return rc;
    p->mode = (mode_t)sx.stx_mode;
    p->size = (int64_t)sx.stx_size;
    p->links = (int64_t)sx.stx_nlink;
    p->owner = (int64_t)sx.stx_uid;
    p->group = (int64_t)sx.stx_gid;
    p->allocated = (int64_t)sx.stx_blocks * 512;
    p->device = (uint64_t)makedev(sx.stx_dev_major, sx.stx_dev_minor);
    p->inode = (uint64_t)sx.stx_ino;
    int device_node = S_ISCHR(p->mode) || S_ISBLK(p->mode);
    p->major = device_node ? (int64_t)sx.stx_rdev_major : 0;
    p->minor = device_node ? (int64_t)sx.stx_rdev_minor : 0;
    const struct statx_timestamp *t[4] = { &sx.stx_atime, &sx.stx_mtime, &sx.stx_ctime, &sx.stx_btime };
    p->has_created = (sx.stx_mask & STATX_BTIME) != 0;
    for (int k = 0; k < 4; k++) {
        int kept = k < 3 || p->has_created;
        p->seconds[k] = kept ? (int64_t)t[k]->tv_sec : 0;
        p->nanoseconds[k] = kept ? (int64_t)t[k]->tv_nsec : -1;
    }
    return 0;
}
#endif

/* Copies the first `count` words of `p`'s record to `out` and answers how many
 * there are of them; `out` is written only here, so an error leaves it alone. */
static long saw_status_deliver(const saw_plain *p, int64_t *out, long count) {
    int64_t words[SAW_STATUS_WORDS] = {
        saw_status_kind(p->mode), p->size, (int64_t)(p->mode & 07777), p->links, p->owner, p->group,
        (int64_t)p->device, (int64_t)p->inode, p->allocated, p->major, p->minor,
        p->seconds[0], p->nanoseconds[0], p->seconds[1], p->nanoseconds[1],
        p->seconds[2], p->nanoseconds[2], p->seconds[3], p->nanoseconds[3],
    };
    long given = count < SAW_STATUS_WORDS ? count : SAW_STATUS_WORDS;
    for (long k = 0; k < given; k++) out[k] = words[k];
    return given;
}

long __saw_rt_fs_status(long directory, const char *path, long follow, int64_t *out, long count) {
    int at;
    long refused = saw_at(directory, path, 0, &at);
    if (refused != 0 || count < 0) return refused != 0 ? refused : saw_refuse(SAW_TAG_INVALID);
    saw_plain p;
    int rc;
#ifdef __linux__
    errno = 0;
    rc = saw_plain_from_statx(at, path, follow ? 0 : AT_SYMLINK_NOFOLLOW, &p);
    if (rc != 0 && errno != ENOSYS && errno != EPERM) return -__saw_rt_last_syserror();
    if (rc != 0) {
#endif
        struct stat st;
        SAW_RETRY(rc, fstatat(at, path, &st, follow ? 0 : AT_SYMLINK_NOFOLLOW));
        if (rc != 0) return -__saw_rt_last_syserror();
        saw_plain_from_stat(&st, &p);
#ifdef __linux__
    }
#endif
    return saw_status_deliver(&p, out, count);
}

long __saw_rt_descriptor_status(long fd, int64_t *out, long count) {
    if (count < 0 || fd < 0 || fd > INT_MAX) return saw_refuse(SAW_TAG_INVALID);
    saw_plain p;
    int rc;
#ifdef __linux__
    errno = 0;
    rc = saw_plain_from_statx((int)fd, "", AT_EMPTY_PATH, &p);
    if (rc != 0 && errno != ENOSYS && errno != EPERM) return -__saw_rt_last_syserror();
    if (rc != 0) {
#endif
        struct stat st;
        SAW_RETRY(rc, fstat((int)fd, &st));
        if (rc != 0) return -__saw_rt_last_syserror();
        saw_plain_from_stat(&st, &p);
#ifdef __linux__
    }
#endif
    return saw_status_deliver(&p, out, count);
}

/* May this process, by its effective user, use `path` as `wanted` says: the
 * portable bits 1 execute, 2 write, 4 read, added up, and 0 for whether it is
 * there. */
long __saw_rt_fs_access(long directory, const char *path, long wanted, long follow) {
    int at;
    long refused = saw_at(directory, path, 0, &at);
    if (refused != 0) return refused;
    if (wanted < 0 || wanted > 7) return saw_refuse(SAW_TAG_INVALID);
    int mode = wanted == 0 ? F_OK : ((wanted & 1) ? X_OK : 0) | ((wanted & 2) ? W_OK : 0) | ((wanted & 4) ? R_OK : 0);
    int rc;
    SAW_RETRY(rc, faccessat(at, path, mode, AT_EACCESS | (follow ? 0 : AT_SYMLINK_NOFOLLOW)));
    return rc == 0 ? 0 : -__saw_rt_last_syserror();
}

long __saw_rt_fs_set_mode(long directory, const char *path, long mode, long follow) {
    int at;
    long refused = saw_at(directory, path, 0, &at);
    if (refused != 0) return refused;
    if (mode < 0 || mode > 07777) return saw_refuse(SAW_TAG_INVALID);
    int rc;
    SAW_RETRY(rc, fchmodat(at, path, (mode_t)mode, follow ? 0 : AT_SYMLINK_NOFOLLOW));
    return rc == 0 ? 0 : -__saw_rt_last_syserror();
}

/* `times` holds, for the access time and then the modification time, what to
 * do (0 keep, 1 now, 2 as given), seconds and nanoseconds. */
long __saw_rt_fs_set_times(long directory, const char *path, long follow, const int64_t *times) {
    int at;
    long refused = saw_at(directory, path, 0, &at);
    if (refused != 0) return refused;
    struct timespec spec[2];
    for (int k = 0; k < 2; k++) {
        int64_t what = times[3 * k], seconds = times[3 * k + 1], nanoseconds = times[3 * k + 2];
        if (what == 0) {
            spec[k].tv_sec = 0;
            spec[k].tv_nsec = UTIME_OMIT;
        } else if (what == 1) {
            spec[k].tv_sec = 0;
            spec[k].tv_nsec = UTIME_NOW;
        } else if (what == 2) {
            if (nanoseconds < 0 || nanoseconds > 999999999) return saw_refuse(SAW_TAG_INVALID);
            spec[k].tv_sec = (time_t)seconds;
            if ((int64_t)spec[k].tv_sec != seconds) return saw_refuse(SAW_TAG_INVALID);
            spec[k].tv_nsec = (long)nanoseconds;
        } else {
            return saw_refuse(SAW_TAG_INVALID);
        }
    }
    int rc;
    SAW_RETRY(rc, utimensat(at, path, spec, follow ? 0 : AT_SYMLINK_NOFOLLOW));
    return rc == 0 ? 0 : -__saw_rt_last_syserror();
}

/* -1 keeps an owner or a group. The id with every bit set is the call's own
 * "keep", so a number that narrows to it is refused, never passed on. */
long __saw_rt_fs_set_owner(long directory, const char *path, long owner, long group, long follow) {
    int at;
    long refused = saw_at(directory, path, 0, &at);
    if (refused != 0) return refused;
    if (owner < -1 || owner > 4294967294L || group < -1 || group > 4294967294L)
        return saw_refuse(SAW_TAG_INVALID);
    int rc;
    SAW_RETRY(rc, fchownat(at, path, (uid_t)owner, (gid_t)group, follow ? 0 : AT_SYMLINK_NOFOLLOW));
    return rc == 0 ? 0 : -__saw_rt_last_syserror();
}

long __saw_rt_fs_link(long existing_directory, const char *existing, long new_directory, const char *name,
                      long follow) {
    int from, to;
    long refused = saw_at(existing_directory, existing, 0, &from);
    if (refused == 0) refused = saw_at(new_directory, name, 0, &to);
    if (refused != 0) return refused;
    int rc;
    SAW_RETRY(rc, linkat(from, existing, to, name, follow ? AT_SYMLINK_FOLLOW : 0));
    return rc == 0 ? 0 : -__saw_rt_last_syserror();
}

long __saw_rt_fs_symlink(const char *text, long directory, const char *path) {
    int at;
    long refused = saw_at(directory, path, 0, &at);
    if (refused != 0) return refused;
    int rc;
    SAW_RETRY(rc, symlinkat(text, at, path));
    return rc == 0 ? 0 : -__saw_rt_last_syserror();
}

/* The text of the link, however long: readlinkat cuts what does not fit and
 * says nothing, so a result that fills the buffer is read again into one twice
 * the size. The status is the positive tag, as `__saw_rt_fs_opendir`'s is. */
char *__saw_rt_fs_readlink(long directory, const char *path, long *status_out) {
    int at;
    long refused = saw_at(directory, path, 0, &at);
    if (refused != 0) {
        status_out[0] = -refused;
        return NULL;
    }
    size_t size = 256;
    for (;;) {
        char *buffer = malloc(size);
        if (buffer == NULL) {
            status_out[0] = __saw_classify_code(ENOMEM);
            return NULL;
        }
        ssize_t length = readlinkat(at, path, buffer, size - 1);
        if (length < 0) {
            int interrupted = errno == EINTR;
            long tag = interrupted ? 0 : __saw_rt_last_syserror();
            free(buffer);
            if (interrupted) continue;
            status_out[0] = tag;
            return NULL;
        }
        if ((size_t)length < size - 1) {
            buffer[length] = 0;
            status_out[0] = 0;
            return buffer;
        }
        free(buffer);
        size *= 2;
    }
}

/* umask(2) can only be read by setting it. The mask is 0777 while it is asked
 * for, so a file another thread makes meanwhile gets too few permissions and
 * never too many, and the lock keeps two askers (or an asker and a setter) from
 * seeing each other's 0777. The one call that holds a lock across a system
 * call. A child started while the mask is 0777 inherits it. */
static pthread_mutex_t saw_creation_mask_lock = PTHREAD_MUTEX_INITIALIZER;

long __saw_rt_fs_creation_mask(long mask) {
    if (mask < -1 || mask > 0777) return saw_refuse(SAW_TAG_INVALID);
    pthread_mutex_lock(&saw_creation_mask_lock);
    mode_t before = umask(mask < 0 ? 0777 : (mode_t)mask);
    if (mask < 0) umask(before);
    pthread_mutex_unlock(&saw_creation_mask_lock);
    return (long)before;
}

/* ---- Extended attributes ------------------------------------------------
 * A name with some bytes that a system keeps beside a file. A NULL `path` asks
 * about the open file `fd`; otherwise `fd` is -1, and the two together are
 * `-Invalid` (a name in a held directory is not asked yet). `follow` picks the
 * link itself or what it leads to, for a path alone. Three codes are read in
 * these seams alone, so the shared errno table stays as it is: ENOATTR and
 * ENODATA (the attribute is not there: `NotFound` plus SAW_ATTRIBUTE_MISSING,
 * to tell it from a file that is not), ERANGE (a value the system will not
 * take: `Invalid`) and E2BIG (a value over what it holds: `FileTooLarge`). */
#include <sys/xattr.h>

#define SAW_TAG_NOT_FOUND_ATTRIBUTE 10L
#define SAW_TAG_FILE_TOO_LARGE 32L
/* Added to `NotFound` when it is the attribute that is missing. */
#define SAW_ATTRIBUTE_MISSING 256L

#ifdef __APPLE__
#define SAW_NO_ATTRIBUTE ENOATTR
#define SAW_LONGEST_ATTRIBUTE_NAME XATTR_MAXNAMELEN
static ssize_t saw_xattr_get(int fd, const char *path, const char *name, void *value, size_t size, long follow) {
    return path ? getxattr(path, name, value, size, 0, follow ? 0 : XATTR_NOFOLLOW)
                : fgetxattr(fd, name, value, size, 0, 0);
}
static int saw_xattr_put(int fd, const char *path, const char *name, const void *value, size_t size, long follow) {
    return path ? setxattr(path, name, value, size, 0, follow ? 0 : XATTR_NOFOLLOW)
                : fsetxattr(fd, name, value, size, 0, 0);
}
static ssize_t saw_xattr_list(int fd, const char *path, char *names, size_t size, long follow) {
    return path ? listxattr(path, names, size, follow ? 0 : XATTR_NOFOLLOW) : flistxattr(fd, names, size, 0);
}
static int saw_xattr_take(int fd, const char *path, const char *name, long follow) {
    return path ? removexattr(path, name, follow ? 0 : XATTR_NOFOLLOW) : fremovexattr(fd, name, 0);
}
/* The one attribute that a write goes over and does not replace, and that a
 * read may give in part. */
static int saw_xattr_is_fork(const char *name) {
    return strcmp(name, XATTR_RESOURCEFORK_NAME) == 0;
}
#else
#define SAW_NO_ATTRIBUTE ENODATA
#define SAW_LONGEST_ATTRIBUTE_NAME 255
static ssize_t saw_xattr_get(int fd, const char *path, const char *name, void *value, size_t size, long follow) {
    return !path ? fgetxattr(fd, name, value, size)
                 : follow ? getxattr(path, name, value, size) : lgetxattr(path, name, value, size);
}
static int saw_xattr_put(int fd, const char *path, const char *name, const void *value, size_t size, long follow) {
    return !path ? fsetxattr(fd, name, value, size, 0)
                 : follow ? setxattr(path, name, value, size, 0) : lsetxattr(path, name, value, size, 0);
}
static ssize_t saw_xattr_list(int fd, const char *path, char *names, size_t size, long follow) {
    return !path ? flistxattr(fd, names, size)
                 : follow ? listxattr(path, names, size) : llistxattr(path, names, size);
}
static int saw_xattr_take(int fd, const char *path, const char *name, long follow) {
    return !path ? fremovexattr(fd, name) : follow ? removexattr(path, name) : lremovexattr(path, name);
}
static int saw_xattr_is_fork(const char *name) {
    (void)name;
    return 0;
}
#endif

/* The negated answer of the call that just failed: the raw code is stamped by
 * the classifier, then the three codes it has no word for are told apart. */
static long saw_xattr_failure(void) {
    int code = errno;
    long tag = __saw_rt_last_syserror();
    if (code == SAW_NO_ATTRIBUTE) return -(SAW_ATTRIBUTE_MISSING + SAW_TAG_NOT_FOUND_ATTRIBUTE);
    if (code == ERANGE) return -SAW_TAG_INVALID;
    if (code == E2BIG) return -SAW_TAG_FILE_TOO_LARGE;
    return -tag;
}

/* The descriptor `fd` is for, or -Invalid for the two together, a descriptor
 * outside the range of one and a name the system cannot hold. */
static long saw_xattr_target(long fd, const char *path, const char *name, int *descriptor) {
    if (path != NULL ? fd != -1 : (fd < 0 || fd > INT_MAX)) return saw_refuse(SAW_TAG_INVALID);
    if (name != NULL) {
        size_t length = strlen(name);
        if (length == 0 || length > SAW_LONGEST_ATTRIBUTE_NAME) return saw_refuse(SAW_TAG_INVALID);
    }
    *descriptor = (int)fd;
    return 0;
}

/* The value's size. Its bytes are in `buffer` when that is at most `count`; a
 * larger answer asks the caller for more room. A value that changes between
 * the two calls is asked for again, so what is handed back is one value, but for
 * a resource fork, which macOS itself does not write in one step. */
long __saw_rt_fs_attribute_read(long fd, const char *path, const char *name, long follow, char *buffer, long count) {
    int at;
    long refused = saw_xattr_target(fd, path, name, &at);
    if (refused != 0) return refused;
    if (count < 0) return saw_refuse(SAW_TAG_INVALID);
    for (;;) {
        ssize_t got = -1;
        if (count > 0) SAW_RETRY(got, saw_xattr_get(at, path, name, buffer, (size_t)count, follow));
        /* A resource fork that fills the buffer may be longer: macOS cuts it without a word. */
        if (got >= 0 && !(saw_xattr_is_fork(name) && got == count)) return got;
        if (count > 0 && got < 0 && errno != ERANGE) return saw_xattr_failure();
        ssize_t size;
        SAW_RETRY(size, saw_xattr_get(at, path, name, NULL, 0, follow));
        if (size < 0) return saw_xattr_failure();
        if (size > count || size == 0 || got == size) return size;
    }
}

/* The whole value. A resource fork on macOS is written over and not replaced,
 * so a longer one is removed first and a write that then fails leaves none. */
long __saw_rt_fs_attribute_write(long fd, const char *path, const char *name, long follow, const char *bytes, long count) {
    int at;
    long refused = saw_xattr_target(fd, path, name, &at);
    if (refused != 0) return refused;
    if (count < 0) return saw_refuse(SAW_TAG_INVALID);
    if (saw_xattr_is_fork(name)) {
        ssize_t size;
        SAW_RETRY(size, saw_xattr_get(at, path, name, NULL, 0, follow));
        int rc;
        if (size > count) {
            SAW_RETRY(rc, saw_xattr_take(at, path, name, follow));
            if (rc != 0) return saw_xattr_failure();
        }
    }
    int rc;
    SAW_RETRY(rc, saw_xattr_put(at, path, name, count > 0 ? bytes : "", (size_t)count, follow));
    return rc == 0 ? 0 : saw_xattr_failure();
}

long __saw_rt_fs_attribute_remove(long fd, const char *path, const char *name, long follow) {
    int at;
    long refused = saw_xattr_target(fd, path, name, &at);
    if (refused != 0) return refused;
    int rc;
    SAW_RETRY(rc, saw_xattr_take(at, path, name, follow));
    return rc == 0 ? 0 : saw_xattr_failure();
}

/* Every name, each ended by a NUL and the last by two, as `__saw_rt_env_all`
 * has them, for the caller to give back through `__saw_rt_release_text`; a
 * name is never two NULs, so the end is plain. The list is asked again with
 * twice the room while the system says it does not fit. NULL has the POSITIVE
 * tag in `status_out`. */
char *__saw_rt_fs_attribute_names(long fd, const char *path, long follow, long *status_out) {
    int at;
    long refused = saw_xattr_target(fd, path, NULL, &at);
    if (refused != 0) {
        status_out[0] = -refused;
        return NULL;
    }
    size_t room = 256;
    for (;;) {
        char *names = malloc(room + 2);
        if (names == NULL) {
            status_out[0] = __saw_classify_code(ENOMEM);
            return NULL;
        }
        ssize_t got;
        SAW_RETRY(got, saw_xattr_list(at, path, names, room, follow));
        if (got >= 0) {
            names[got] = 0;
            names[got + 1] = 0;
            status_out[0] = 0;
            return names;
        }
        int too_small = errno == ERANGE;
        long failed = too_small ? 0 : saw_xattr_failure();
        free(names);
        if (!too_small) {
            status_out[0] = -failed;
            return NULL;
        }
        room *= 2;
    }
}

/* ---- The directory seams ------------------------------------------------
 * A directory held open names what is inside it by one component, so a link
 * somebody swaps in cannot lead a walk out of it. `-1` for a directory is a
 * path as any program gives it. */

/* The descriptor of the directory `path` names, `..` too (alone). A link in the
 * last place is followed or, with `follow` 0, refused: `O_DIRECTORY` makes it
 * `NotDirectory` on both hosts. */
long __saw_rt_fs_directory_open(long directory, const char *path, long follow) {
    int at;
    long refused = saw_at(directory, path, 1, &at);
    if (refused != 0) return refused;
    int fd;
    SAW_RETRY(fd, openat(at, path, O_RDONLY | O_DIRECTORY | O_CLOEXEC | (follow ? 0 : O_NOFOLLOW)));
    return fd >= 0 ? fd : -__saw_rt_last_syserror();
}

/* A stream over the directory `fd` holds, from its beginning. It reads through
 * an open file of its own, so two streams keep two positions and `fd` stays
 * the caller's. Opening "." needs the search permission a directory that may
 * be read and not searched lacks, and that is `PermissionDenied`. */
void *__saw_rt_fs_directory_entries(long fd, long *status_out) {
    if (fd < 0 || fd > INT_MAX) {
        status_out[0] = saw_refused(SAW_TAG_INVALID);
        return NULL;
    }
    int own;
    SAW_RETRY(own, openat((int)fd, ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC));
    if (own < 0) {
        status_out[0] = __saw_rt_last_syserror();
        return NULL;
    }
    DIR *stream = fdopendir(own);
    if (stream == NULL) {
        status_out[0] = __saw_rt_last_syserror();
        close(own);
        return NULL;
    }
    status_out[0] = 0;
    return stream;
}

/* The kind of an entry `__saw_rt_fs_readdir` gave, as word 0 of the status
 * record has it, or -1 where the file system does not say. Asks no disk. */
long __saw_rt_fs_dirent_kind(const void *entry) {
    switch (((const struct dirent *)entry)->d_type) {
    case DT_REG: return 0;
    case DT_DIR: return 1;
    case DT_LNK: return 2;
    case DT_FIFO: return 4;
    case DT_SOCK: return 5;
    case DT_CHR: return 6;
    case DT_BLK: return 7;
    case DT_UNKNOWN: return -1;
    default: return 3;
    }
}

/* `__saw_rt_fs_open` with its modes. With `follow` 0 a link in the last place
 * is `-Invalid` (what O_NOFOLLOW calls ELOOP, and for an exclusive creation
 * what EEXIST calls it), and nothing is made or emptied. */
long __saw_rt_fs_open_at(long directory, const char *path, long mode, long permission, long follow) {
    int at;
    long refused = saw_at(directory, path, 0, &at);
    if (refused != 0) return refused;
    long flags = __saw_open_flags(mode);
    if (flags < 0 || permission < 0 || permission > 0777) return saw_refuse(SAW_TAG_INVALID);
    if (!follow) flags |= O_NOFOLLOW;
    int fd;
    SAW_RETRY(fd, openat(at, path, (int)flags, (mode_t)permission));
    if (fd >= 0) return fd;
    int code = errno;
    long tag = __saw_rt_last_syserror();
    if (!follow && (code == ELOOP || code == EEXIST)) {
        struct stat st;
        if (fstatat(at, path, &st, AT_SYMLINK_NOFOLLOW) == 0 && S_ISLNK(st.st_mode)) return -SAW_TAG_INVALID;
    }
    return -tag;
}

/* `what` 0 removes a name that is no directory, a link itself included, and 1
 * an empty directory. */
long __saw_rt_fs_remove_at(long directory, const char *path, long what) {
    int at;
    long refused = saw_at(directory, path, 0, &at);
    if (refused != 0) return refused;
    if (what != 0 && what != 1) return saw_refuse(SAW_TAG_INVALID);
    int rc;
    SAW_RETRY(rc, unlinkat(at, path, what ? AT_REMOVEDIR : 0));
    return rc == 0 ? 0 : -__saw_rt_last_syserror();
}

long __saw_rt_fs_mkdir_at(long directory, const char *path, long mode) {
    int at;
    long refused = saw_at(directory, path, 0, &at);
    if (refused != 0) return refused;
    if (mode < 0 || mode > 0777) return saw_refuse(SAW_TAG_INVALID);
    int rc;
    SAW_RETRY(rc, mkdirat(at, path, (mode_t)mode));
    return rc == 0 ? 0 : -__saw_rt_last_syserror();
}

/* A link is renamed itself. */
long __saw_rt_fs_rename_at(long from_directory, const char *from, long to_directory, const char *to) {
    int source, target;
    long refused = saw_at(from_directory, from, 0, &source);
    if (refused == 0) refused = saw_at(to_directory, to, 0, &target);
    if (refused != 0) return refused;
    int rc;
    SAW_RETRY(rc, renameat(source, from, target, to));
    return rc == 0 ? 0 : -__saw_rt_last_syserror();
}

/* ---- The next entry of a directory --------------------------------------
 * `readdir` answers NULL for the end and for a failure alike and tells them
 * apart only by an errno it leaves alone at the end, so errno is cleared
 * first, and errno's spelling differs by host. `status_out` gets `0` for an
 * entry or the end and the positive tag for a failure. The entry is the
 * libc's own and belongs to the stream: valid until the next call on it or
 * its `closedir`, read only by `__saw_rt_fs_dirent_name` (DF-113a). */
#include <dirent.h>

void *__saw_rt_fs_readdir(void *dir, long *status_out) {
    errno = 0;
    struct dirent *entry = readdir((DIR *)dir);
    if (entry == NULL && errno != 0) {
        status_out[0] = __saw_rt_last_syserror();
        return NULL;
    }
    status_out[0] = 0;
    return entry;
}

/* ---- Named FIFOs -------------------------------------------------------
 * Whether `fd` is a FIFO that has a name in a file system, as against a pipe,
 * where the host's poll and kqueue report its bytes and its room but not that
 * the other end has gone. macOS is such a host; on Linux a FIFO is a pipe in
 * every way, so the answer is always 0. A pipe is in no file system, which is
 * what tells the two apart. In C because `struct stat`'s layout and the
 * file-type bits are per host (DF-113a). */
#ifdef __APPLE__
#include <sys/mount.h>
#endif

long __saw_fifo_end_unseen(long fd) {
#ifdef __APPLE__
    struct stat st;
    struct statfs fs;
    return fstat((int)fd, &st) == 0 && S_ISFIFO(st.st_mode) && fstatfs((int)fd, &fs) == 0;
#else
    (void)fd;
    return 0;
#endif
}

/* ---- A terminal's second open file --------------------------------------
 * Opens the terminal `fd` has open again, for writing and nonblocking: an open
 * file of its own, so the flag is on nobody else's. -1 when it cannot, as with
 * no /proc, with no permission on the device, or once the terminal has hung up,
 * and when what opened is not the same terminal. Never makes it the session's
 * controlling terminal. The master side of a pseudo-terminal is refused before
 * the open, which would make a new pair that no comparison tells from the
 * first: both are the device `/dev/ptmx`, and `isatty` says yes to each. Only a
 * master has the pair's number to give. In C because the `O_*` flags and the
 * request are macros numbered per host and `struct stat` is laid out per
 * architecture (DF-113a). */
#ifdef __linux__
#include <sys/ioctl.h>

long __saw_open_terminal_again(long fd) {
    char path[40];
    struct stat first, second;
    unsigned int pair;
    if (ioctl((int)fd, TIOCGPTN, &pair) == 0) return -1;
    snprintf(path, sizeof path, "/proc/self/fd/%ld", fd);
    int again = open(path, O_WRONLY | O_NONBLOCK | O_NOCTTY | O_CLOEXEC);
    if (again < 0) return -1;
    if (fstat((int)fd, &first) == 0 && fstat(again, &second) == 0 && S_ISCHR(second.st_mode)
        && first.st_rdev == second.st_rdev)
        return again;
    close(again);
    return -1;
}
#endif

/* ---- The processor count ------------------------------------------------
 * The processors online, or the negated tag; a count below one is no answer.
 * In C because `_SC_NPROCESSORS_ONLN` is a macro numbered per host (DF-113a). */
long __saw_rt_core_count(void) {
    errno = 0;
    long count = sysconf(_SC_NPROCESSORS_ONLN);
    return count > 0 ? count : -__saw_rt_last_syserror();
}

/* ---- DF-113c: variadic fcntl -------------------------------------------
 * `fcntl` is variadic, and a fixed-arity declaration of a variadic function
 * is wrong on some ABIs: on Apple arm64 the F_SETFL argument would go in a
 * register the callee reads from the stack. It is called from C here; Saw
 * can now declare variadic externs (`open` in rt/common/os_ops.saw), so this
 * reason no longer holds. Returns 0, or the negated tag of whichever of the
 * two calls failed. */
long __saw_rt_set_nonblocking(long fd) {
    int flags = fcntl((int)fd, F_GETFL, 0);
    if (flags < 0) return -__saw_rt_last_syserror();
    if (fcntl((int)fd, F_SETFL, flags | O_NONBLOCK) < 0) return -__saw_rt_last_syserror();
    return 0;
}

/* The way back, for a descriptor another program is to have. Both flags are the
 * open file's, so that program would have them. */
long __saw_rt_set_blocking(long fd) {
    int flags = fcntl((int)fd, F_GETFL, 0);
    if (flags < 0) return -__saw_rt_last_syserror();
    if (fcntl((int)fd, F_SETFL, flags & ~O_NONBLOCK) < 0) return -__saw_rt_last_syserror();
#ifdef SO_NOSIGPIPE
    /* What `__saw_socket_suppress_sigpipe` set; a pipe's end refuses it. */
    int zero = 0;
    (void)setsockopt((int)fd, SOL_SOCKET, SO_NOSIGPIPE, &zero, sizeof(zero));
#endif
    return 0;
}

/* ---- A descriptor this process was started with ------------------------
 * `execve` closes every close-on-exec descriptor, and the runtime makes each
 * one it opens close-on-exec, so a descriptor without the flag was handed down
 * and has not been taken. Taking one sets the flag, which is what makes a
 * second take refuse it and keeps a child this process starts from being given
 * it too. The test and the set are one step under the mutex that the making of
 * a descriptor takes (the funnel above), so a number that is made and not yet
 * marked is never found. A descriptor that C code of the program opened without
 * the flag cannot be told from an inherited one. The answer is what the open
 * file is open for: 1 reading, 2 writing, 3 both, which a system that does not
 * say is taken to be (SL-1475). */
#define SAW_TAG_INVALID_DESCRIPTOR 22L

/* What the open file behind `fd` is open for: 1 reading, 2 writing, 3 both, or the
 * negated tag. */
long __saw_descriptor_access(long fd) {
    int status = fcntl((int)fd, F_GETFL, 0);
    if (status < 0) return -__saw_rt_last_syserror();
    int access = status & O_ACCMODE;
    return access == O_RDONLY ? 1 : access == O_WRONLY ? 2 : 3;
}

long __saw_rt_descriptor_inherit(long fd) {
    if (fd < 3 || fd != (long)(int)fd) return saw_refuse(SAW_TAG_INVALID);
    saw_descriptor_hold();
    int flags = fcntl((int)fd, F_GETFD, 0);
    long answer = 0;
    if (flags < 0) {
        answer = -__saw_rt_last_syserror();
    } else if ((flags & FD_CLOEXEC) != 0) {
        answer = saw_refuse(SAW_TAG_INVALID_DESCRIPTOR);
    } else if (fcntl((int)fd, F_SETFD, flags | FD_CLOEXEC) < 0) {
        answer = -__saw_rt_last_syserror();
    } else {
        answer = __saw_descriptor_access(fd);
        if (answer < 0) answer = 3;
    }
    saw_descriptor_release();
    return answer;
}

/* ---- A pipe's write without SIGPIPE ------------------------------------
 * A write to a pipe nobody reads raises SIGPIPE beside its EPIPE, and the
 * default action ends the process. The disposition is the program's own, so
 * nothing here touches it. macOS sends the signal to the process, where another
 * thread may take it, and can be told for one open file not to send it
 * (`__saw_pipe_raises_no_signal`). A child that was given the end shares that flag
 * and expects the signal, so a pipe `File.pipe` makes has it from this process's
 * first write on and not before. Linux has no such
 * flag for a pipe and sends the signal to the writing thread, which therefore
 * blocks it for the write and takes back the one the write raised. One that was
 * pending before is somebody else's and stays. For the thread it is one with the
 * write's, so it is raised again once taken. For the process it is another, which
 * is taken only when the thread has none, and so is still there. In C because
 * `sigset_t` and the `F_*` names are per host (DF-113a). */
long __saw_pipe_raises_no_signal(long fd) {
#ifdef __APPLE__
    return fcntl((int)fd, F_SETNOSIGPIPE, 1) < 0 ? -__saw_rt_last_syserror() : 0;
#else
    (void)fd;
    return 0;
#endif
}

long __saw_rt_pipe_write(long fd, const char *bytes, long count) {
#ifdef __APPLE__
    /* A descriptor that refuses the flag refuses the write too, which reports it. */
    (void)__saw_pipe_raises_no_signal(fd);
    ssize_t n = write((int)fd, bytes, (size_t)count);
    return n < 0 ? -__saw_rt_last_syserror() : (long)n;
#else
    sigset_t pipe_signal, before, pending;
    sigemptyset(&pipe_signal);
    sigaddset(&pipe_signal, SIGPIPE);
    pthread_sigmask(SIG_BLOCK, &pipe_signal, &before);
    sigpending(&pending);
    int already = sigismember(&pending, SIGPIPE);
    ssize_t n = write((int)fd, bytes, (size_t)count);
    int code = errno;
    long answer = n < 0 ? -__saw_rt_last_syserror() : (long)n;
    if (n < 0 && code == EPIPE) {
        const struct timespec at_once = {0, 0};
        while (sigtimedwait(&pipe_signal, NULL, &at_once) < 0 && errno == EINTR) {}
        if (already && sigpending(&pending) == 0 && !sigismember(&pending, SIGPIPE))
            pthread_kill(pthread_self(), SIGPIPE);
    }
    pthread_sigmask(SIG_SETMASK, &before, NULL);
    errno = code;
    return answer;
#endif
}

/* ---- DF-113a: no C macro (design 272) ----------------------------------
 * A portable socket-option tag to this host's (level, name). Tags are the
 * table in rt/ABI.md: 1 NoDelay, 2 KeepAlive, 3 ReuseAddress. -1 means the
 * host has no such option, which `__saw_rt_socket_set_option` refuses rather
 * than ignoring.
 */
long __saw_sockopt_level(long option) {
    switch (option) {
        case 1: return IPPROTO_TCP;
        case 2: return SOL_SOCKET;
        case 3: return SOL_SOCKET;
        default: return -1;
    }
}

long __saw_sockopt_name(long option) {
    switch (option) {
        case 1: return TCP_NODELAY;
        case 2: return SO_KEEPALIVE;
        case 3: return SO_REUSEADDR;
        default: return -1;
    }
}

/* A write to a socket whose peer has gone should report EPIPE rather than
 * raise SIGPIPE. Linux gets this per send (MSG_NOSIGNAL); macOS sends with
 * flags 0 after an attempted per-socket SO_NOSIGPIPE setup. Both functions
 * exist on both hosts so rt/common/os_ops.saw calls them unconditionally.
 *
 * Per socket, not a process-wide SIG_IGN: an ignored disposition is inherited
 * across execve and would reach every child the program spawns.
 *
 * The setsockopt result is ignored: this is best-effort hardening applied to
 * every socket the runtime creates. If a kernel refused it, that socket would
 * still work but could raise SIGPIPE on a dead peer.
 */
void __saw_socket_suppress_sigpipe(long fd) {
#ifdef SO_NOSIGPIPE
    int one = 1;
    (void)setsockopt((int)fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one));
#else
    (void)fd;
#endif
}

long __saw_socket_send_flags(void) {
#ifdef MSG_NOSIGNAL
    return MSG_NOSIGNAL;
#else
    return 0;
#endif
}

/* The socket's pending error, `SO_ERROR`: the error number (0 when none), or
 * -1 with `getsockopt`'s own errno left for the caller to classify. Reading it
 * clears it. Outside the option tag table, because it is read, never set, and
 * `__saw_rt_socket_set_option`'s tags are settable options. */
long __saw_socket_pending_error(long fd) {
    int code = 0;
    socklen_t len = sizeof(code);
    if (getsockopt((int)fd, SOL_SOCKET, SO_ERROR, &code, &len) != 0) return -1;
    return code;
}

/* ---- Signals as reactor-readable events (design 272) --------------------
 *
 * std.signal's `next()` parks on the reactor like a socket read. Delivery is
 * a self-pipe: the handler writes a record to a pipe whose read end is an
 * ordinary reactor fd. This needs no new ABI seam, is one mechanism on both
 * hosts, and, unlike signalfd, does not require the signal to be blocked in
 * every thread, including threads that existed before the watch began.
 *
 * The handler is async-signal-safe: one atomic load, one `write(2)`, no locks.
 * A write to a full pipe is dropped. Normally that loses nothing: one pending
 * current record already means "fired", and non-realtime signals coalesce
 * anyway. Every (re-)watch drains the pipe (bounded, but past the default
 * pipe capacity); after that, the only stale writers are handlers that took
 * their snapshot before the watch began, at most one record per thread (a
 * handler blocks its own signal while it runs). Nothing enforces that the
 * thread count stays below the pipe's record capacity. If enough threads
 * were paused in that window to fill the pipe with stale records, a current
 * record could be dropped and the drain would report nothing. That case is
 * not handled.
 *
 * Three rules hold for the block as a whole. Design 272 records the races
 * each one closes.
 *
 * RULE 1: watch and unwatch are serialized under `__saw_sig_m`. The handler
 * never takes a lock; it can interrupt a thread that holds this one.
 *
 * RULE 2: nothing a handler can reach is ever reclaimed. A signal's pipe is
 * created at its first watch and lives for the process; `unwatch` closes
 * nothing. A handler that already loaded the write fd therefore can never
 * write into an unrelated file that reused the fd number. The cost is at most
 * two fds per watchable signal.
 *
 * RULE 3: each delivery is tagged with the watch it belongs to, taken from
 * ONE atomic load. `__saw_sig_state[signo]` packs a 63-bit monotonic
 * generation (bits 63..1) with the watched flag (bit 0), so the handler cannot
 * pair one watch's flag with another's generation, and the tag cannot recur
 * in practice. The handler stamps the full 8-byte tag (an atomic pipe write,
 * far under PIPE_BUF); the drain validates it against the current generation.
 * Validation must happen on the reader side: a handler that checked and then
 * wrote would have a window between the two.
 *
 * The write fd is read separately from the state word. That is sound because
 * it is published once, under the mutex, before any handler for that signal
 * can run, and never changes (RULE 2).
 */
#include <signal.h>

#ifndef NSIG
#define NSIG 65
#endif

static pthread_mutex_t __saw_sig_m = PTHREAD_MUTEX_INITIALIZER;

/* Generation in bits 63..1, watched in bit 0 (RULE 3). Written only under
 * `__saw_sig_m` with release; read with acquire. `sig_atomic_t` is not wide
 * enough for the counter. */
typedef unsigned long long saw_sig_word;
static saw_sig_word __saw_sig_state[NSIG];

/* The handler's load must be lock-free (RULE 1). */
_Static_assert(sizeof(saw_sig_word) == 8,
               "the signal state word carries a 63-bit generation plus a flag");
_Static_assert(__atomic_always_lock_free(sizeof(saw_sig_word), 0),
               "the signal state word must be lock-free: a signal handler loads it");

#define SAW_SIG_WATCHED 1ULL
#define SAW_SIG_GEN(w)  ((w) >> 1)
#define SAW_SIG_WORD(gen, watched) (((saw_sig_word)(gen) << 1) | (watched))

/* Published once per signal and never changed or closed (RULE 2). */
static volatile sig_atomic_t __saw_sig_wr[NSIG];
/* Touched only under `__saw_sig_m`. */
static int __saw_sig_rd[NSIG];
static struct sigaction __saw_sig_old[NSIG];
static int __saw_sig_init = 0;
/* Under `__saw_sig_m`: how many `__saw_rt_signal_ignore` holds a signal has. A signal has one
 * holder at a time, a watch or the holds of an ignore, so both keep the disposition they replaced
 * in `__saw_sig_old` and share the raw terminal's rule for it. */
static unsigned long saw_sig_ignores[NSIG];

/* tools/signal_hook_shim.py rewrites the SAW_SIGNAL_TEST_HOOK marker in the
 * handler into a test hook, so the race pins can pause a real handler there.
 * It fails loudly if the marker stops matching. */

static void __saw_sig_handler(int signo) {
    /* Preserve errno for the code this handler interrupted. */
    int saved = errno;
    if (signo > 0 && signo < NSIG) {
        /* The one load (RULE 3): the watched flag and the tag come from the
         * same snapshot. */
        saw_sig_word snap = __atomic_load_n(&__saw_sig_state[signo], __ATOMIC_ACQUIRE);
        if (snap & SAW_SIG_WATCHED) {
            int fd = (int)__saw_sig_wr[signo];
            if (fd >= 0) {
                saw_sig_word tag = SAW_SIG_GEN(snap);
                /* SAW_SIGNAL_TEST_HOOK */
                (void)!write(fd, &tag, sizeof(tag));
            }
        }
    }
    errno = saved;
}

/* Discard what is currently in signal `s`'s pipe. Caller holds the lock.
 * Bounded rather than looping to EAGAIN; a concurrent handler's stale write
 * is the generation tag's job, not this drain's. */
static void __saw_sig_discard(int s) {
    int fd = __saw_sig_rd[s];
    if (fd < 0) return;
    char buf[256];
    for (int i = 0; i < 512; i++) {
        ssize_t n = read(fd, buf, sizeof(buf));
        if (n <= 0) break;
    }
}

/* The portable tags the signal seams answer (rt/ABI.md, "Errors"). */
#define SAW_TAG_WOULD_BLOCK 1L
#define SAW_TAG_EXISTS 12L

/* ---- A raw terminal and its certain return -------------------------------
 *
 * From a `__saw_rt_terminal_set_raw` of 1 or 2 until its 0, the runtime puts
 * the terminal back before the process ends by `exit` (so `__saw_rt_exit` and
 * a return from `main`), `__saw_rt_panic`, the stack-overflow handler, or a
 * signal that would end it and that can be caught. Everything that may run in
 * a signal handler is below, and a handler calls only `saw_terminal_restore`
 * and the system calls `sigaction` and `raise`, plus `tcsetattr`,
 * `pthread_sigmask`, `getpid` and `sigemptyset`/`sigaddset`, all of which
 * POSIX lists as async-signal-safe.
 *
 * THE SIGNAL RULE, under `__saw_sig_m`, the mutex of the signal seams, so a
 * raw terminal and a watch never change one signal's disposition at once:
 *   1. A signal somebody watches is theirs: raw mode leaves it alone, and so
 *      does any disposition that is not the default (a program's own handler
 *      or `SIG_IGN`, a sanitizer's).
 *   2. Every other signal whose default action ends the process and that can
 *      be caught gets `saw_terminal_ended` while the terminal is raw. It puts
 *      the terminal back, restores the default and raises the signal again,
 *      so the process still ends by that signal.
 *   3. A watch that begins while that handler is installed saves it as the
 *      watch's "previous" disposition (state 2), and the watch's end installs
 *      it again. A watch that ends after a raw mode has begun, over a default
 *      disposition, installs the handler.
 *   4. Nothing takes the handler out once a raw mode has begun (a request
 *      that fails before any has succeeded excepted): the 0 leaves it where it
 *      stands until the process ends. A handler that stands over a cooked
 *      terminal puts nothing back and ends the process as the default would,
 *      which keeps a signal that comes between two raw modes from ending the
 *      process while another thread is still making the terminal raw.
 * The stack-overflow handler (`saw_fault_handler`) puts the terminal back
 * itself, so SIGSEGV and SIGBUS are not touched where it stands.
 *
 * What the state is. One terminal is raw at a time. `saw_term_saved`,
 * `saw_term_fd` and `saw_term_owner` are published under a sequence number
 * that is odd while they are replaced, so a handler reads them without a lock
 * and gives up on a copy a new raw mode tore. The descriptor is the runtime's
 * own duplicate, so a program that closes its descriptor, or opens another
 * file in its number, leaves the return as it was. A process that is not the
 * one that made the terminal raw (a `fork` child that exits) puts nothing
 * back. `SIGTTOU` is blocked on the calling thread around every `tcsetattr`
 * and `tcsetpgrp`, since a process in the background would be stopped by it.
 *
 * What cannot be held: `SIGKILL`, `_exit`, and a stop (`SIGTSTP`, `SIGSTOP`,
 * `SIGTTIN`, `SIGTTOU`) leave the terminal raw. */
#include <grp.h>
#include <pwd.h>
#include <sys/ioctl.h>
#include <sys/utsname.h>
#include <termios.h>

#define SAW_TAG_NOT_FOUND 10L
#define SAW_TAG_EXHAUSTED 15L
#define SAW_TAG_OTHER 16L

static struct termios saw_term_saved;
static volatile int saw_term_fd = -1;
static volatile pid_t saw_term_owner;
static unsigned saw_term_seq;
static int saw_term_raw;
static int saw_term_closing;
/* The thread that began the end, which cannot wait for it: `closer` is
 * written once, before `closer_known` is set. */
static pthread_t saw_term_closer;
static int saw_term_closer_claimed;
static int saw_term_closer_known;
/* Under `__saw_sig_m`: whether a raw mode has stood since the handlers were
 * installed, so a watch that ends puts the handler back whatever the terminal. */
static int saw_term_armed;
/* Nonzero while a thread is about to change the terminal to raw or is doing it. */
static int saw_term_in_flight;
static int saw_term_exit_registered;
/* Per signal, under `__saw_sig_m`: 0 not ours, 1 our handler is installed, 2 a
 * watch holds it as the disposition to return to. */
static unsigned char saw_term_state[NSIG];

/* Whether a signal's default action ends the process and it can be caught. */
static int saw_terminal_ends(int s) {
    switch (s) {
    case SIGHUP: case SIGINT: case SIGQUIT: case SIGILL: case SIGTRAP: case SIGABRT:
    case SIGFPE: case SIGBUS: case SIGSEGV: case SIGSYS: case SIGPIPE: case SIGALRM:
    case SIGTERM: case SIGUSR1: case SIGUSR2: case SIGPROF: case SIGVTALRM:
    case SIGXCPU: case SIGXFSZ:
#ifdef SIGEMT
    case SIGEMT:
#endif
#ifdef SIGSTKFLT
    case SIGSTKFLT:
#endif
#ifdef __linux__
    case SIGIO: case SIGPWR:
#endif
        return 1;
    default:
        break;
    }
#ifdef __linux__
    /* The first two real-time signals are the C library's own. */
    if (s >= SIGRTMIN && s <= SIGRTMAX) return 1;
#endif
    return 0;
}

static void saw_ttou_block(sigset_t *before) {
    sigset_t one;
    sigemptyset(&one);
    sigaddset(&one, SIGTTOU);
    pthread_sigmask(SIG_BLOCK, &one, before);
}

/* Puts the saved attributes back if a terminal is raw. Lock-free and
 * async-signal-safe: it keeps errno, takes no lock and calls `tcsetattr`. */
static void saw_terminal_put_back(void) {
    int kept_errno = errno;
    if (__atomic_load_n(&saw_term_raw, __ATOMIC_SEQ_CST)) {
        unsigned first = __atomic_load_n(&saw_term_seq, __ATOMIC_ACQUIRE);
        if ((first & 1) == 0) {
            struct termios copy;
            const volatile unsigned char *from = (const volatile unsigned char *)&saw_term_saved;
            unsigned char *to = (unsigned char *)&copy;
            for (size_t k = 0; k < sizeof copy; k++) to[k] = from[k];
            int fd = saw_term_fd;
            pid_t owner = saw_term_owner;
            __atomic_thread_fence(__ATOMIC_ACQUIRE);
            if (__atomic_load_n(&saw_term_seq, __ATOMIC_RELAXED) == first && owner == getpid()) {
                sigset_t before;
                saw_ttou_block(&before);
                while (tcsetattr(fd, TCSANOW, &copy) != 0 && errno == EINTR) {}
                pthread_sigmask(SIG_SETMASK, &before, NULL);
            }
        }
    }
    errno = kept_errno;
}

/* How long a process that is ending waits for a thread that is changing the
 * terminal to raw, in steps of a millisecond. The thread makes one system
 * call, so the wait is short, unless the thread is this one, interrupted by the
 * signal that began the end: that waits all its steps, and the signal then ends
 * the process before the thread goes on to change anything. The wait is
 * `poll`, which POSIX lists as async-signal-safe and `nanosleep` it does not. */
#define SAW_TERMINAL_WAIT_STEPS 100

/* The process is ending: puts a raw terminal back, and makes sure that no thread
 * turns raw mode on after that. `closing` is set first, so a thread that has not
 * yet changed the terminal does not, and a thread that is changing it is waited
 * for and its change undone. */
static void saw_terminal_restore(void) {
    if (!__atomic_exchange_n(&saw_term_closer_claimed, 1, __ATOMIC_SEQ_CST)) {
        saw_term_closer = pthread_self();
        __atomic_store_n(&saw_term_closer_known, 1, __ATOMIC_SEQ_CST);
    }
    __atomic_store_n(&saw_term_closing, 1, __ATOMIC_SEQ_CST);
    saw_terminal_put_back();
    if (__atomic_load_n(&saw_term_in_flight, __ATOMIC_SEQ_CST)) {
        int kept_errno = errno;
        for (int k = 0; k < SAW_TERMINAL_WAIT_STEPS && __atomic_load_n(&saw_term_in_flight, __ATOMIC_SEQ_CST); k++)
            poll(NULL, 0, 1);
        errno = kept_errno;
    }
    /* Whether a thread was seen in flight or was done before the look, its change is undone. */
    saw_terminal_put_back();
}

static void saw_terminal_ended(int sig) {
    saw_terminal_restore();
    /* Field by field: a compiler may turn an initializer into a call of `memset`. */
    struct sigaction standard;
    sigemptyset(&standard.sa_mask);
    standard.sa_flags = 0;
    standard.sa_handler = SIG_DFL;
    sigaction(sig, &standard, NULL);
    raise(sig);
}

/* The registered exit handler. */
static void saw_terminal_at_exit(void) {
    saw_terminal_restore();
}

static int saw_disposition_is_default(const struct sigaction *now) {
    return now->sa_handler == SIG_DFL && (now->sa_flags & SA_SIGINFO) == 0;
}

static void saw_terminal_claim(int s) {
    struct sigaction mine = {0};
    mine.sa_handler = saw_terminal_ended;
    sigfillset(&mine.sa_mask);
    mine.sa_flags = SA_ONSTACK;
    if (sigaction(s, &mine, NULL) == 0) saw_term_state[s] = 1;
}

/* Rule 2, at the start of a raw terminal. The caller holds `__saw_sig_m`. */
static void saw_terminal_claim_all(void) {
    for (int s = 1; s < NSIG; s++) {
        struct sigaction now;
        if (!saw_terminal_ends(s) || (__saw_sig_state[s] & SAW_SIG_WATCHED)) continue;
        if (sigaction(s, NULL, &now) == 0 && saw_disposition_is_default(&now)) saw_terminal_claim(s);
    }
}

/* Rule 4, for a first raw mode that failed. The caller holds `__saw_sig_m`. */
static void saw_terminal_release_all(void) {
    for (int s = 1; s < NSIG; s++) {
        if (saw_term_state[s] == 1) {
            struct sigaction now, standard = {0};
            standard.sa_handler = SIG_DFL;
            if (sigaction(s, NULL, &now) == 0 && now.sa_handler == saw_terminal_ended) sigaction(s, &standard, NULL);
        } else if (saw_term_state[s] == 2) {
            memset(&__saw_sig_old[s], 0, sizeof __saw_sig_old[s]);
            __saw_sig_old[s].sa_handler = SIG_DFL;
        }
        saw_term_state[s] = 0;
    }
}

/* Rule 3, as a watch of `s` has taken its disposition. The caller holds
 * `__saw_sig_m`. */
static void saw_terminal_watch_began(int s) {
    if (saw_term_state[s] == 1) saw_term_state[s] = 2;
}

/* Rule 3, as a watch of `s` ends: whether the raw terminal's handler takes the
 * watch's place, in one step, where the disposition to return to is the default
 * and a raw mode has begun. */
static int saw_terminal_takes_over(int s) {
    if (saw_term_state[s] == 2) {
        saw_term_state[s] = 1;
        return 0;
    }
    if (!saw_term_armed || !saw_terminal_ends(s) ||
        !saw_disposition_is_default(&__saw_sig_old[s])) return 0;
    saw_terminal_claim(s);
    return saw_term_state[s] == 1;
}

/* Whether an error means the terminal is no longer there to be put back. */
static int saw_terminal_gone(int code) {
    return code == EIO || code == ENOTTY || code == EBADF || code == ENXIO || code == ENODEV;
}

/* A failed terminal call's tag; a process or group nobody has is `NotFound`. */
static long saw_failure(void) {
    int code = errno;
    long tag = __saw_rt_last_syserror();
    return -(code == ESRCH ? SAW_TAG_NOT_FOUND : tag);
}

/* How long a raw request that finds the process ending waits for the end, in
 * milliseconds. The end comes by a signal's default action, `exit` or an abort
 * as soon as the thread that began it is done, so the wait is the end's own
 * time; the limit only keeps a program whose exit handlers wait for this thread
 * from hanging. */
#define SAW_TERMINAL_END_WAIT_MS 10000

/* What a raw request answers once the process's end has begun: it waits there
 * for the end, and the answer is `-Other` only when the end has not come within
 * the limit, or when this thread is the one that is ending the process, which
 * cannot wait for itself. The caller holds no lock. */
static long saw_terminal_awaits_end(void) {
    struct timespec start, now;
    clock_gettime(CLOCK_MONOTONIC, &start);
    for (;;) {
        if (__atomic_load_n(&saw_term_closer_known, __ATOMIC_SEQ_CST) && pthread_equal(saw_term_closer, pthread_self()))
            break;
        poll(NULL, 0, 10);
        clock_gettime(CLOCK_MONOTONIC, &now);
        long waited = (long)(now.tv_sec - start.tv_sec) * 1000 + (now.tv_nsec - start.tv_nsec) / 1000000;
        if (waited >= SAW_TERMINAL_END_WAIT_MS) break;
    }
    return saw_refuse(SAW_TAG_OTHER);
}

/* 1 raw, 2 raw with the keys that send signals, 0 as it was. */
long __saw_rt_terminal_set_raw(long fd, long mode) {
    if (fd < 0 || fd > INT_MAX || mode < 0 || mode > 2) return saw_refuse(SAW_TAG_INVALID);
    long answer = 0;
    pthread_mutex_lock(&__saw_sig_m);
    if (mode == 0) {
        if (__atomic_load_n(&saw_term_raw, __ATOMIC_SEQ_CST)) {
            sigset_t before;
            int rc;
            saw_ttou_block(&before);
            do { rc = tcsetattr(saw_term_fd, TCSANOW, &saw_term_saved); } while (rc != 0 && errno == EINTR);
            int code = errno;
            pthread_sigmask(SIG_SETMASK, &before, NULL);
            if (rc != 0 && !saw_terminal_gone(code)) {
                errno = code;
                answer = -__saw_rt_last_syserror();
            } else {
                __atomic_store_n(&saw_term_raw, 0, __ATOMIC_SEQ_CST);
                close(saw_term_fd);
                saw_term_fd = -1;
            }
        }
        pthread_mutex_unlock(&__saw_sig_m);
        return answer;
    }
    if (__atomic_load_n(&saw_term_raw, __ATOMIC_SEQ_CST)) {
        pthread_mutex_unlock(&__saw_sig_m);
        return saw_refuse(SAW_TAG_EXISTS);
    }
    if (__atomic_load_n(&saw_term_closing, __ATOMIC_SEQ_CST)) {
        pthread_mutex_unlock(&__saw_sig_m);
        return saw_terminal_awaits_end();
    }
    if (!saw_term_exit_registered) {
        if (atexit(saw_terminal_at_exit) != 0) {
            pthread_mutex_unlock(&__saw_sig_m);
            return saw_refuse(SAW_TAG_EXHAUSTED);
        }
        saw_term_exit_registered = 1;
    }
    int own = fcntl((int)fd, F_DUPFD_CLOEXEC, 3);
    struct termios before, raw;
    if (own < 0 || tcgetattr(own, &before) != 0) {
        answer = -__saw_rt_last_syserror();
        if (own >= 0) close(own);
        pthread_mutex_unlock(&__saw_sig_m);
        return answer;
    }
    raw = before;
    raw.c_iflag &= ~(IGNBRK | BRKINT | PARMRK | ISTRIP | INLCR | IGNCR | ICRNL | IXON);
    raw.c_lflag &= ~(ECHO | ECHONL | ICANON | IEXTEN);
    if (mode == 1) raw.c_lflag &= ~ISIG;
    raw.c_cc[VMIN] = 1;
    raw.c_cc[VTIME] = 0;
    unsigned seq = saw_term_seq;
    __atomic_store_n(&saw_term_seq, seq + 1, __ATOMIC_RELEASE);
    __atomic_thread_fence(__ATOMIC_RELEASE);
    saw_term_saved = before;
    saw_term_fd = own;
    saw_term_owner = getpid();
    __atomic_store_n(&saw_term_seq, seq + 2, __ATOMIC_RELEASE);
    __atomic_store_n(&saw_term_raw, 1, __ATOMIC_SEQ_CST);
    int first = !saw_term_armed;
    saw_terminal_claim_all();
    sigset_t blocked;
    int rc = -1;
    int ending = 0;
    /* `in_flight` before the check of `closing`: an ending process either sees it
     * and waits, or has set `closing` first and this thread does not change anything. */
    __atomic_store_n(&saw_term_in_flight, 1, __ATOMIC_SEQ_CST);
    if (__atomic_load_n(&saw_term_closing, __ATOMIC_SEQ_CST)) {
        answer = saw_refuse(SAW_TAG_OTHER);
        ending = 1;
    } else {
        saw_ttou_block(&blocked);
        do { rc = tcsetattr(own, TCSANOW, &raw); } while (rc != 0 && errno == EINTR);
        if (rc != 0) answer = -__saw_rt_last_syserror();
        pthread_sigmask(SIG_SETMASK, &blocked, NULL);
    }
    __atomic_store_n(&saw_term_in_flight, 0, __ATOMIC_SEQ_CST);
    if (rc == 0 && __atomic_load_n(&saw_term_closing, __ATOMIC_SEQ_CST)) {
        answer = saw_refuse(SAW_TAG_OTHER);
        ending = 1;
    }
    if (answer != 0) {
        saw_terminal_put_back();
        __atomic_store_n(&saw_term_raw, 0, __ATOMIC_SEQ_CST);
        close(own);
        saw_term_fd = -1;
    }
    /* A request that fails as the first leaves no disposition changed, except
     * for an end that has begun, which needs the handlers. */
    if (answer != 0 && first && !ending) saw_terminal_release_all();
    else saw_term_armed = 1;
    pthread_mutex_unlock(&__saw_sig_m);
    return ending ? saw_terminal_awaits_end() : answer;
}

/* ---- A launch in place ---------------------------------------------------
 * `__saw_launch_in_place` turns this process into the program: it returns only
 * when that failed, and then this process is as it was, even to the threads that
 * look at its descriptors, directory and dispositions meanwhile. Changing this
 * process and undoing the change on a failure shows those threads the new
 * program's files, so the system changes only what the new program gets:
 *   macOS: `posix_spawn` with `POSIX_SPAWN_SETEXEC`, whose file actions, defaults
 *     and mask reach the new image alone. A source of an action may not be
 *     close-on-exec, so the descriptors it names are duplicates that are not,
 *     made and kept under the descriptor funnel's mutex: no `File.inherited`
 *     takes one, and a launch from another thread, which closes every descriptor
 *     it is not given, cannot hand one on.
 *   Linux: `execve` from a thread made by `clone` that shares memory and signals
 *     with this one and has descriptors and a directory of its own. Rosetta takes
 *     no other flags. This thread waits on a futex and makes no other call, since
 *     the thread shares its `errno`. A disposition is the process's: an ignored
 *     signal that is to be at its default gets a handler that does nothing, and
 *     the exec resets it.
 * The signal seams' mutex and the creation mask's are held to the end: no watch or
 * raw mode begins, and nobody reads the mask while it is 0777 for the program to
 * inherit. A raw terminal is made cooked for the program and put raw again after a
 * failure, without `saw_terminal_restore`, which ends the terminal's use for good. */

#ifdef __linux__
#include <sched.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <linux/futex.h>
#ifndef CLOSE_RANGE_CLOEXEC
#define CLOSE_RANGE_CLOEXEC (1U << 2)
#endif
#endif

typedef struct {
    struct sigaction before[NSIG];
    unsigned char changed[NSIG];
} saw_dispositions;

static void saw_unheard(int s) {
    (void)s;
}

/* Brings the dispositions to what the new program has: each signal whose bit
 * `ignored` sets ignored, the others not. `cleared` is for a host that resets
 * the others itself: with it, a signal that is ignored now and is not to be gets
 * a handler that does nothing, which the exec turns to the default. */
static void saw_dispositions_set(saw_dispositions *d, long ignored, int cleared) {
    memset(d->changed, 0, sizeof d->changed);
    for (int s = 1; s < NSIG; s++) {
        if (s == SIGKILL || s == SIGSTOP || sigaction(s, NULL, &d->before[s]) != 0) continue;
        int is = d->before[s].sa_handler == SIG_IGN && (d->before[s].sa_flags & SA_SIGINFO) == 0;
        int wanted = s < 63 && ((ignored >> s) & 1) != 0;
        if (is == wanted || (!wanted && !cleared)) continue;
        struct sigaction now;
        memset(&now, 0, sizeof now);
        sigemptyset(&now.sa_mask);
        now.sa_flags = SA_RESTART;
        now.sa_handler = wanted ? SIG_IGN : saw_unheard;
        d->changed[s] = sigaction(s, &now, NULL) == 0;
    }
}

static void saw_dispositions_undo(const saw_dispositions *d) {
    for (int s = 1; s < NSIG; s++) {
        if (d->changed[s]) sigaction(s, &d->before[s], NULL);
    }
}

/* What a raw terminal was before the launch made it cooked. */
typedef struct {
    int cooked;
    struct termios raw;
} saw_cooked;

/* Makes the terminal cooked, if the runtime holds one raw: 0, or the error number,
 * with nothing changed. The caller holds `__saw_sig_m`. */
static int saw_cook(saw_cooked *c) {
    c->cooked = 0;
    if (!__atomic_load_n(&saw_term_raw, __ATOMIC_SEQ_CST)) return 0;
    if (tcgetattr(saw_term_fd, &c->raw) != 0) return saw_terminal_gone(errno) ? 0 : errno;
    sigset_t before;
    saw_ttou_block(&before);
    int rc;
    do { rc = tcsetattr(saw_term_fd, TCSANOW, &saw_term_saved); } while (rc != 0 && errno == EINTR);
    int code = errno;
    pthread_sigmask(SIG_SETMASK, &before, NULL);
    if (rc != 0) return saw_terminal_gone(code) ? 0 : code;
    c->cooked = 1;
    return 0;
}

/* Makes the terminal raw again after a launch that failed. This is a change to raw
 * like the one of `__saw_rt_terminal_set_raw`, so it tells an ending process of
 * itself in the same way: `in_flight` before the check of `closing`, and its change
 * undone when the end began meanwhile. */
static void saw_cook_undo(const saw_cooked *c) {
    if (!c->cooked) return;
    __atomic_store_n(&saw_term_in_flight, 1, __ATOMIC_SEQ_CST);
    if (!__atomic_load_n(&saw_term_closing, __ATOMIC_SEQ_CST)) {
        sigset_t before;
        saw_ttou_block(&before);
        while (tcsetattr(saw_term_fd, TCSANOW, &c->raw) != 0 && errno == EINTR) {}
        pthread_sigmask(SIG_SETMASK, &before, NULL);
    }
    __atomic_store_n(&saw_term_in_flight, 0, __ATOMIC_SEQ_CST);
    if (__atomic_load_n(&saw_term_closing, __ATOMIC_SEQ_CST)) saw_terminal_put_back();
}

#ifdef __APPLE__
/* A duplicate of `fd` that is not close-on-exec, at a number that no descriptor
 * the program is given has, so that no action of the launch writes over it: the
 * number, or the negated error number. */
static long saw_unmarked_copy(const saw_launch *l, int fd) {
    int lowest = 3;
    for (;;) {
        int copy = fcntl(fd, F_DUPFD, lowest);
        if (copy < 0) return -(long)errno;
        if (!saw_launch_passes(l, copy)) return copy;
        close(copy);
        lowest = copy + 1;
    }
}

static long saw_replace_spawn(const saw_launch *l, const char *path, long ignored, const saw_cooked *cooked) {
    long count = l->passed_count;
    long *pairs = malloc(((size_t)count * 2 + 1) * sizeof *pairs);
    int *copies = malloc((size_t)(count + 3) * sizeof *copies);
    if (pairs == NULL || copies == NULL) {
        free(pairs);
        free(copies);
        return -(long)ENOMEM;
    }
    saw_launch mine = *l;
    mine.passed = pairs;
    int made = 0;
    long rc = 0;
    saw_dispositions d;
    memset(&d, 0, sizeof d);
    posix_spawn_file_actions_t actions;
    posix_spawnattr_t attributes;
    int actions_ready = 0, attributes_ready = 0;
    saw_descriptor_hold();
    for (int i = 0; i < 3 && rc == 0; i++) {
        if (l->stream[i] < 0) continue;
        long copy = saw_unmarked_copy(l, (int)l->stream[i]);
        if (copy < 0) rc = -copy;
        else { copies[made++] = (int)copy; mine.stream[i] = copy; }
    }
    for (long i = 0; i < count && rc == 0; i++) {
        long copy = saw_unmarked_copy(l, (int)l->passed[2 * i]);
        if (copy < 0) { rc = -copy; break; }
        copies[made++] = (int)copy;
        pairs[2 * i] = copy;
        pairs[2 * i + 1] = l->passed[2 * i + 1];
    }
    if (rc == 0) rc = posix_spawn_file_actions_init(&actions);
    if (rc == 0) actions_ready = 1;
    if (rc == 0) rc = posix_spawnattr_init(&attributes);
    if (rc == 0) attributes_ready = 1;
    sigset_t at_default, none;
    sigfillset(&at_default);
    for (int s = 1; s < NSIG; s++) {
        if (s < 63 && ((ignored >> s) & 1) != 0) sigdelset(&at_default, s);
    }
    sigemptyset(&none);
    if (rc == 0) rc = saw_launch_actions(&mine, &actions);
    if (rc == 0) rc = posix_spawnattr_setsigdefault(&attributes, &at_default);
    if (rc == 0) rc = posix_spawnattr_setsigmask(&attributes, &none);
    if (rc == 0) {
        rc = posix_spawnattr_setflags(&attributes, POSIX_SPAWN_SETEXEC | POSIX_SPAWN_SETSIGDEF | POSIX_SPAWN_SETSIGMASK |
                                                       POSIX_SPAWN_CLOEXEC_DEFAULT);
    }
    if (rc == 0) {
        saw_dispositions_set(&d, ignored, 0);
        pid_t pid;
        rc = posix_spawn(&pid, path, &actions, &attributes, l->argv, l->env);
        if (rc == 0) rc = EINVAL;
    }
    saw_cook_undo(cooked);
    saw_dispositions_undo(&d);
    for (int i = 0; i < made; i++) close(copies[i]);
    saw_descriptor_release();
    if (actions_ready) posix_spawn_file_actions_destroy(&actions);
    if (attributes_ready) posix_spawnattr_destroy(&attributes);
    free(pairs);
    free(copies);
    return -rc;
}
#else
typedef struct {
    const saw_launch *l;
    const char *path;
    long table;
    int error;
} saw_errand;

/* The thread that has the descriptors and the directory for itself, and makes
 * the exec. It returns only by the `exit` system call, with the error in the
 * errand, since it has no stack frame to return to. */
static int saw_replace_thread(void *at) {
    saw_errand *e = at;
    const saw_launch *l = e->l;
    int failed = 0;
    if (l->directory >= 0 && fchdir((int)l->directory) != 0) failed = errno;
    /* Everything but what the program is given is closed by the exec. */
    if (failed == 0 && close_range(3, ~0U, CLOSE_RANGE_CLOEXEC) != 0) {
        for (long fd = 3; fd < e->table; fd++) {
            int flags = fcntl((int)fd, F_GETFD, 0);
            if (flags >= 0) fcntl((int)fd, F_SETFD, flags | FD_CLOEXEC);
        }
    }
    for (int i = 0; i < 3 && failed == 0; i++) {
        long from = l->stream[i];
        if (from >= 0) {
            if (dup2((int)from, i) < 0) failed = errno;
        } else if (from == SAW_STREAM_FOLLOWS_STDOUT && (l->stream[1] >= 0 || saw_outlives_exec(1))) {
            if (dup2(1, i) < 0) failed = errno;
        }
    }
    for (long i = 0; i < l->passed_count && failed == 0; i++) {
        if (dup2((int)l->passed[2 * i], (int)l->passed[2 * i + 1]) < 0) failed = errno;
    }
    sigset_t set;
    if (failed == 0) {
        /* The kernel's call: this thread has no record of its own in the C library. */
        sigemptyset(&set);
        syscall(SYS_rt_sigprocmask, SIG_SETMASK, &set, NULL, 8);
        execve(e->path, l->argv, l->env);
        failed = errno;
    }
    sigfillset(&set);
    syscall(SYS_rt_sigprocmask, SIG_SETMASK, &set, NULL, 8);
    e->error = failed;
    syscall(SYS_exit, 0);
    return 0;
}

static long saw_replace_cloned(const saw_launch *l, const char *path, long ignored, const saw_cooked *cooked) {
    enum { STACK = 65536 };
    char *stack = mmap(NULL, STACK, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_STACK, -1, 0);
    if (stack == MAP_FAILED) return -(long)ENOMEM;
    saw_errand errand = {l, path, saw_close_limit(), 0};
    saw_dispositions d;
    sigset_t all, before;
    sigfillset(&all);
    pthread_sigmask(SIG_BLOCK, &all, &before);
    saw_dispositions_set(&d, ignored, 1);
    /* This thread's own record is the new one's: Rosetta takes no flags but a thread
     * library's, less the files and the directory. */
    void *record;
#if defined(__x86_64__)
    __asm__("mov %%fs:0, %0" : "=r"(record));
#elif defined(__aarch64__)
    __asm__("mrs %0, tpidr_el0" : "=r"(record));
#else
    record = __builtin_thread_pointer();
#endif
    int number = 0, alive = 1;
    int id = clone(saw_replace_thread, stack + STACK,
                   CLONE_VM | CLONE_SIGHAND | CLONE_THREAD | CLONE_SYSVSEM | CLONE_SETTLS | CLONE_PARENT_SETTID |
                       CLONE_CHILD_CLEARTID,
                   &errand, &number, record, &alive);
    int refused = errno;
    while (id > 0 && __atomic_load_n(&alive, __ATOMIC_ACQUIRE) != 0) {
        syscall(SYS_futex, &alive, FUTEX_WAIT, 1, NULL, NULL, 0);
    }
    int failed = id < 0 ? refused : errand.error;
    saw_cook_undo(cooked);
    saw_dispositions_undo(&d);
    pthread_sigmask(SIG_SETMASK, &before, NULL);
    munmap(stack, STACK);
    return -(long)(failed != 0 ? failed : EINVAL);
}
#endif

/* Turns this process into the program at `path`: only a failure returns, as the
 * negated error number, with this process as it was. `ignored` is `saw_launch_in`'s.
 * The launch has no group or session to give. */
long __saw_launch_in_place(const saw_launch *l, const char *path, long ignored) {
    long refused = saw_launch_look(l, path);
    if (refused != 0) return refused;
    pthread_mutex_lock(&__saw_sig_m);
    pthread_mutex_lock(&saw_creation_mask_lock);
    saw_cooked cooked;
    int failed = saw_cook(&cooked);
    long answer = -(long)failed;
    if (failed == 0) {
#ifdef __APPLE__
        answer = saw_replace_spawn(l, path, ignored, &cooked);
#else
        answer = saw_replace_cloned(l, path, ignored, &cooked);
#endif
    }
    pthread_mutex_unlock(&saw_creation_mask_lock);
    pthread_mutex_unlock(&__saw_sig_m);
    return answer;
}

/* A portable signal tag to this host's number (SIGUSR1 is 30 on macOS, 10 on
 * Linux). Tags match rt/ABI.md and the `Signal` enum in std/signal.saw,
 * which leaves out the tags from 8 on: no process can watch SIGKILL, SIGBUS
 * is asked about only to name it, and the rest are the other signals POSIX
 * names. A signal the host lacks is -1. */
long __saw_rt_signal_number(long tag) {
    switch (tag) {
        case 1: return SIGTERM;
        case 2: return SIGINT;
        case 3: return SIGHUP;
        case 4: return SIGQUIT;
        case 5: return SIGUSR1;
        case 6: return SIGUSR2;
#ifdef SIGWINCH
        case 7: return SIGWINCH;
#endif
        case 8: return SIGKILL;
        case 9: return SIGBUS;
        case 10: return SIGABRT;
        case 11: return SIGALRM;
        case 12: return SIGCHLD;
        case 13: return SIGCONT;
        case 14: return SIGFPE;
        case 15: return SIGILL;
        case 16: return SIGPIPE;
#ifdef SIGPOLL
        case 17: return SIGPOLL;
#endif
        case 18: return SIGPROF;
        case 19: return SIGSEGV;
        case 20: return SIGSTOP;
        case 21: return SIGSYS;
        case 22: return SIGTRAP;
        case 23: return SIGTSTP;
        case 24: return SIGTTIN;
        case 25: return SIGTTOU;
        case 26: return SIGURG;
        case 27: return SIGVTALRM;
        case 28: return SIGXCPU;
        case 29: return SIGXFSZ;
        default: return -1;
    }
}

/* Begin watching `signo` and return the pipe's read end for the reactor, or
 * the negated tag: Invalid for a number out of range, Exists for a signal
 * already watched (one owner per process-global disposition), and the
 * classified cause when the pipe or the handler could not be made. */
long __saw_rt_signal_watch(long signo) {
    if (signo <= 0 || signo >= NSIG) return saw_refuse(SAW_TAG_INVALID);
    int s = (int)signo;

    pthread_mutex_lock(&__saw_sig_m);       /* RULE 1 */

    if (!__saw_sig_init) {
        for (int i = 0; i < NSIG; i++) {
            __saw_sig_wr[i] = -1;
            __saw_sig_rd[i] = -1;
            __saw_sig_state[i] = 0;
        }
        __saw_sig_init = 1;
    }

    saw_sig_word cur = __saw_sig_state[s];
    if ((cur & SAW_SIG_WATCHED) || saw_sig_ignores[s] != 0) {
        pthread_mutex_unlock(&__saw_sig_m);
        return saw_refuse(SAW_TAG_EXISTS);
    }

    if (__saw_sig_wr[s] < 0) {
        /* First watch: create the process-lifetime pipe. Both ends are
         * non-blocking, so the handler never blocks a signalled thread and a
         * drain that loses a race gets EAGAIN instead of hanging. */
        int fds[2];
        long made = __saw_pipe_cloexec(fds);
        if (made != 0) {
            pthread_mutex_unlock(&__saw_sig_m);
            return made;
        }
        if (fcntl(fds[0], F_SETFL, fcntl(fds[0], F_GETFL, 0) | O_NONBLOCK) < 0 ||
            fcntl(fds[1], F_SETFL, fcntl(fds[1], F_GETFL, 0) | O_NONBLOCK) < 0) {
            /* Classified before the closes, which may replace errno. */
            long refused = -__saw_rt_last_syserror();
            close(fds[0]); close(fds[1]);
            pthread_mutex_unlock(&__saw_sig_m);
            return refused;
        }
        __saw_sig_rd[s] = fds[0];
        __saw_sig_wr[s] = fds[1];       /* published once, valid forever */
    } else {
        /* Re-watch reuses the pipe; start it empty. Late writes from an old
         * handler carry an old generation and the drain drops them. */
        __saw_sig_discard(s);
    }

    /* Publish the new generation before installing the handler, so a handler
     * that runs immediately already sees this watch. The other order would
     * lose a delivery. The generation only ever advances. */
    saw_sig_word gen = SAW_SIG_GEN(__saw_sig_state[s]) + 1;
    __atomic_store_n(&__saw_sig_state[s], SAW_SIG_WORD(gen, SAW_SIG_WATCHED),
                     __ATOMIC_RELEASE);

    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = __saw_sig_handler;
    sigemptyset(&sa.sa_mask);
    /* SA_RESTART: watching a signal must not make unrelated blocking calls
     * start returning EINTR. */
    sa.sa_flags = SA_RESTART;
    if (sigaction(s, &sa, &__saw_sig_old[s]) != 0) {
        long refused = -__saw_rt_last_syserror();
        /* Clear the flag but keep the generation: once published it is spent.
         * The pipe stays for a later watch. */
        __atomic_store_n(&__saw_sig_state[s], SAW_SIG_WORD(gen, 0),
                         __ATOMIC_RELEASE);
        pthread_mutex_unlock(&__saw_sig_m);
        return refused;
    }
    saw_terminal_watch_began(s);

    int rd = __saw_sig_rd[s];
    pthread_mutex_unlock(&__saw_sig_m);
    return (long)rd;
}

/* Stop watching `signo`: restore the previous disposition and empty the pipe.
 * Idempotent. Closes nothing (RULE 2). */
void __saw_rt_signal_unwatch(long signo) {
    if (signo <= 0 || signo >= NSIG) return;
    int s = (int)signo;

    pthread_mutex_lock(&__saw_sig_m);
    saw_sig_word cur = __saw_sig_state[s];
    if (!(cur & SAW_SIG_WATCHED)) {
        pthread_mutex_unlock(&__saw_sig_m);
        return;
    }
    /* Restore first, which stops new handler entries; then clear the flag and
     * keep the generation. */
    /* Over a raw terminal the default never stands, not even for a moment. */
    if (!saw_terminal_takes_over(s)) (void)sigaction(s, &__saw_sig_old[s], NULL);
    __atomic_store_n(&__saw_sig_state[s], SAW_SIG_WORD(SAW_SIG_GEN(cur), 0),
                     __ATOMIC_RELEASE);
    __saw_sig_discard(s);
    pthread_mutex_unlock(&__saw_sig_m);
}

/* Whether `signo` is ignored: 1, 0 for a signal that is not or that is watched, or the
 * negated tag (`-Invalid` for a number that is no signal, one past 32 bits too). It asks
 * `sigaction` and sets nothing, under the mutex of the watch transaction, so a watch in
 * progress is never read as an ignored signal. */
long __saw_rt_signal_ignored(long signo) {
    if (signo <= 0 || signo >= NSIG) return saw_refuse(SAW_TAG_INVALID);
    int s = (int)signo;
    pthread_mutex_lock(&__saw_sig_m);
    if (__saw_sig_state[s] & SAW_SIG_WATCHED) {
        pthread_mutex_unlock(&__saw_sig_m);
        return 0;
    }
    struct sigaction now;
    int asked = sigaction(s, NULL, &now);
    long refused = asked != 0 ? -__saw_rt_last_syserror() : 0;
    pthread_mutex_unlock(&__saw_sig_m);
    if (asked != 0) return refused;
    return (now.sa_flags & SA_SIGINFO) == 0 && now.sa_handler == SIG_IGN;
}

/* Whether `signo` can be ignored at all: not the two the system keeps, not the
 * signals of a fault (ignored, a fault repeats for ever on one host and ends the
 * program on the other), and not `SIGCHLD`, whose ignoring makes the system forget
 * how a child ended. */
static int saw_signal_ignorable(int s) {
    return s != SIGKILL && s != SIGSTOP && s != SIGCHLD && s != SIGSEGV && s != SIGBUS && s != SIGILL &&
           s != SIGFPE && s != SIGTRAP;
}

/* Ignores `signo` (`on` 1) or takes one hold back (`on` 0): 0, or the negated tag. The first hold
 * saves what stood and the last puts it back, over a raw terminal's handler as a watch's end
 * does (`saw_terminal_watch_began`, `saw_terminal_takes_over`). A watched signal is `-Exists`, a
 * number that is no signal, one that cannot be ignored and an `on` of another value `-Invalid`,
 * all before anything changes. A `0` with no hold is `0`. */
long __saw_rt_signal_ignore(long signo, long on) {
    if (signo <= 0 || signo >= NSIG || (on != 0 && on != 1) || !saw_signal_ignorable((int)signo))
        return saw_refuse(SAW_TAG_INVALID);
    int s = (int)signo;
    long answer = 0;
    pthread_mutex_lock(&__saw_sig_m);
    if (on == 1) {
        if (saw_sig_ignores[s] == 0) {
            if (__saw_sig_state[s] & SAW_SIG_WATCHED) {
                pthread_mutex_unlock(&__saw_sig_m);
                return saw_refuse(SAW_TAG_EXISTS);
            }
            struct sigaction none;
            memset(&none, 0, sizeof none);
            none.sa_handler = SIG_IGN;
            sigemptyset(&none.sa_mask);
            if (sigaction(s, &none, &__saw_sig_old[s]) != 0) {
                answer = -__saw_rt_last_syserror();
                pthread_mutex_unlock(&__saw_sig_m);
                return answer;
            }
            saw_terminal_watch_began(s);
        }
        saw_sig_ignores[s]++;
    } else if (saw_sig_ignores[s] > 0 && --saw_sig_ignores[s] == 0) {
        if (!saw_terminal_takes_over(s)) (void)sigaction(s, &__saw_sig_old[s], NULL);
    }
    pthread_mutex_unlock(&__saw_sig_m);
    return answer;
}

/* Send `signo` to this process: 0, or the negated tag of the refusal. */
long __saw_rt_signal_raise(long signo) {
    if ((long)(int)signo != signo) return saw_refuse(SAW_TAG_INVALID);
    return raise((int)signo) == 0 ? 0 : -__saw_rt_last_syserror();
}

/* Drain signal `signo`'s pipe, counting only records tagged with the current
 * generation (RULE 3). Returns that count (> 0 means a delivery), or
 * -WouldBlock if nothing current was pending, so the caller re-parks, or
 * -Invalid for a number out of range. The count is not a delivery count;
 * callers use only "> 0".
 *
 * In C rather than Saw because a Saw `extern "C" func read` is program-global
 * and would collide with programs that declare `read` themselves. */
long __saw_rt_signal_drain(long signo) {
    if (signo <= 0 || signo >= NSIG) return saw_refuse(SAW_TAG_INVALID);
    int s = (int)signo;
    int fd = __saw_sig_rd[s];
    if (fd < 0) return saw_refuse(SAW_TAG_WOULD_BLOCK);
    saw_sig_word want = SAW_SIG_GEN(
        __atomic_load_n(&__saw_sig_state[s], __ATOMIC_ACQUIRE));
    long matched = 0;
    /* A multiple of the record size, so a read never splits a record. */
    saw_sig_word buf[16];
    for (;;) {
        ssize_t n = read(fd, buf, sizeof(buf));
        if (n <= 0) break;
        size_t records = (size_t)n / sizeof(saw_sig_word);
        for (size_t i = 0; i < records; i++) {
            if (buf[i] == want) matched++;
        }
        if ((size_t)n < sizeof(buf)) break;   /* drained what was there */
    }
    return matched > 0 ? matched : saw_refuse(SAW_TAG_WOULD_BLOCK);
}

/* The pinned seed's runtime calls the number seam by this old name. It goes
 * with the next seed bump (SL-1429). */
long __saw_signal_number(long tag) {
    return __saw_rt_signal_number(tag);
}

/* ---- The system's name, the terminal, processes and accounts ------------
 * A call a signal interrupts is retried, and an argument a call cannot hold
 * is `-Invalid`, never cut short. In C for the layouts and macros of one host
 * (`utsname`, `winsize`, the terminal calls, the account records) and the `-1`
 * and `0` that `kill` reads as everybody and my group (DF-113a). */

/* A malloc'd copy of at most `most` bytes of `text` for the caller to give
 * back through `__saw_rt_release_text`, or NULL with the positive tag. */
static char *saw_copy_text(const char *text, size_t most, long *status_out) {
    size_t length = strnlen(text, most);
    char *copy = malloc(length + 1);
    if (copy == NULL) {
        *status_out = __saw_classify_code(ENOMEM);
        return NULL;
    }
    memcpy(copy, text, length);
    copy[length] = 0;
    *status_out = 0;
    return copy;
}

/* 0 the system, 1 its release, 2 its version, 3 the machine, 4 the host. */
char *__saw_rt_system_name(long which, long *status_out) {
    if (which < 0 || which > 4) {
        *status_out = saw_refused(SAW_TAG_INVALID);
        return NULL;
    }
    struct utsname names;
    if (uname(&names) != 0) {
        *status_out = -saw_failure();
        return NULL;
    }
    const char *field = which == 0 ? names.sysname : which == 1 ? names.release : which == 2 ? names.version
                      : which == 3 ? names.machine : names.nodename;
    size_t most = which == 0 ? sizeof names.sysname : which == 1 ? sizeof names.release : which == 2 ? sizeof names.version
                : which == 3 ? sizeof names.machine : sizeof names.nodename;
    return saw_copy_text(field, most, status_out);
}

/* Rows, then columns, in `out`; 0 and 0 when the terminal does not know. */
long __saw_rt_terminal_size(long fd, long *out) {
    if (fd < 0 || fd > INT_MAX) return saw_refuse(SAW_TAG_INVALID);
    struct winsize size;
    int rc;
    do { rc = ioctl((int)fd, TIOCGWINSZ, &size); } while (rc != 0 && errno == EINTR);
    if (rc != 0) return saw_failure();
    out[0] = size.ws_row;
    out[1] = size.ws_col;
    return 0;
}

/* The terminal's path as `ttyname_r` gives it, in a block the caller gives back. */
char *__saw_rt_terminal_name(long fd, long *status_out) {
    if (fd < 0 || fd > INT_MAX) {
        *status_out = saw_refused(SAW_TAG_INVALID);
        return NULL;
    }
    char path[4096];
    int code;
    do { code = ttyname_r((int)fd, path, sizeof path); } while (code == EINTR);
    if (code != 0) {
        *status_out = __saw_classify_code(code);
        return NULL;
    }
    return saw_copy_text(path, sizeof path, status_out);
}

/* The foreground group of the terminal, or the negated tag. */
long __saw_rt_terminal_group(long fd) {
    if (fd < 0 || fd > INT_MAX) return saw_refuse(SAW_TAG_INVALID);
    pid_t group;
    do { group = tcgetpgrp((int)fd); } while (group < 0 && errno == EINTR);
    return group < 0 ? saw_failure() : (long)group;
}

/* Makes `group` the foreground group. `SIGTTOU` is blocked meanwhile, so a
 * caller in the background is not stopped for asking. */
long __saw_rt_terminal_set_group(long fd, long group) {
    if (fd < 0 || fd > INT_MAX || group < 1 || group > INT_MAX) return saw_refuse(SAW_TAG_INVALID);
    sigset_t before;
    int rc;
    saw_ttou_block(&before);
    do { rc = tcsetpgrp((int)fd, (pid_t)group); } while (rc != 0 && errno == EINTR);
    long answer = rc == 0 ? 0 : saw_failure();
    pthread_sigmask(SIG_SETMASK, &before, NULL);
    return answer;
}

/* How the terminal behind `fd` is set up, as the host's `struct termios` bytes written to `out`:
 * their count, or the negated tag. It is `-Exists` while a raw mode of this process stands, whose
 * restore is what puts those settings back, and `-Invalid` when `room` cannot hold them. The
 * mutex of the raw terminal orders this call beside a raw mode that begins or ends on another
 * thread. */
long __saw_rt_terminal_settings(long fd, char *out, long room) {
    if (fd < 0 || fd > INT_MAX || out == NULL || room < (long)sizeof(struct termios)) return saw_refuse(SAW_TAG_INVALID);
    pthread_mutex_lock(&__saw_sig_m);
    if (__atomic_load_n(&saw_term_raw, __ATOMIC_SEQ_CST)) {
        pthread_mutex_unlock(&__saw_sig_m);
        return saw_refuse(SAW_TAG_EXISTS);
    }
    struct termios now;
    memset(&now, 0, sizeof now);
    int rc;
    do { rc = tcgetattr((int)fd, &now); } while (rc != 0 && errno == EINTR);
    long answer = rc == 0 ? (long)sizeof now : saw_failure();
    pthread_mutex_unlock(&__saw_sig_m);
    if (rc == 0) memcpy(out, &now, sizeof now);
    return answer;
}

/* Sets the terminal behind `fd` up as the `count` bytes `__saw_rt_terminal_settings` wrote say,
 * at once (`TCSANOW`: the other forms wait for output, which a stopped output holds for ever):
 * 0, or the negated tag. `-Invalid` for a `count` that is not their size. `-Exists` while a raw
 * mode of this process stands, with that mode untouched. `SIGTTOU` is blocked on the calling
 * thread meanwhile, so a caller in the background is not stopped.
 *
 * The change is made under `__saw_sig_m`, which every begin and end of a raw mode takes, so
 * none of them overlaps it. The end of a process takes no lock and puts back only while the raw
 * flag stands, and it leaves the flag standing, which is the one state in which this call
 * refuses: it never changes what an end put back until this process restores the raw mode
 * itself, and after that it goes through while the process is still ending, as asked. */
long __saw_rt_terminal_apply(long fd, const char *from, long count) {
    if (fd < 0 || fd > INT_MAX || from == NULL || count != (long)sizeof(struct termios)) return saw_refuse(SAW_TAG_INVALID);
    struct termios wanted;
    memcpy(&wanted, from, sizeof wanted);
    pthread_mutex_lock(&__saw_sig_m);
    if (__atomic_load_n(&saw_term_raw, __ATOMIC_SEQ_CST)) {
        pthread_mutex_unlock(&__saw_sig_m);
        return saw_refuse(SAW_TAG_EXISTS);
    }
    sigset_t before;
    int rc;
    saw_ttou_block(&before);
    do { rc = tcsetattr((int)fd, TCSANOW, &wanted); } while (rc != 0 && errno == EINTR);
    int code = errno;
    pthread_sigmask(SIG_SETMASK, &before, NULL);
    errno = code;
    long answer = rc == 0 ? 0 : saw_failure();
    pthread_mutex_unlock(&__saw_sig_m);
    return answer;
}

/* `fd` moved to a close-on-exec number of 3 or more, and the original closed: the new number, or -1
 * with errno set. A pseudo-terminal's ends are never a standard stream, since a program that closed
 * its standard input would otherwise hand one to a child as that stream. */
static int saw_pty_above(int fd) {
    int moved = fcntl(fd, F_DUPFD_CLOEXEC, 3);
    int saved = errno;
    close(fd);
    errno = saved;
    return moved;
}

/* How often a master is asked for again when the system says "open this again". */
#define SAW_PTY_TRIES 100

/* A new master, opened as `flags` say and moved to 3 or more, or -1 with errno set. macOS lets out a
 * word of its own, `EREDRIVEOPEN` (-6, in no header a program sees), when another process opens one at
 * the same moment, and the same call then works. No terminal left is `EAGAIN` in POSIX, `ENXIO` on
 * macOS and `ENOSPC` on Linux, and always `EAGAIN` here. */
static int saw_pty_master(int flags) {
    int master = posix_openpt(flags);
    for (int i = 0; master < 0 && errno == -6 && i < SAW_PTY_TRIES; i++) master = posix_openpt(flags);
    if (master >= 0) return saw_pty_above(master);
    if (errno == ENXIO || errno == ENOSPC) errno = EAGAIN;
    return -1;
}

/* The terminal of the pseudo-terminal whose master is `master`, opened close-on-exec without making
 * it this process's controlling terminal: its number, or -1 with errno set. Linux hands it over by
 * `TIOCGPTPEER`, which cannot name another terminal that took the name in between, and falls back to
 * the name on a kernel that lacks it; macOS has only the name. */
static int saw_pty_peer(int master) {
    char name[128];
#ifdef TIOCGPTPEER
    int peer = ioctl(master, TIOCGPTPEER, O_RDWR | O_NOCTTY | O_CLOEXEC);
    if (peer >= 0 || (errno != EINVAL && errno != ENOTTY)) return peer;
#endif
#ifdef __APPLE__
    if (ioctl(master, TIOCPTYGNAME, name) != 0) return -1;
#else
    int code = ptsname_r(master, name, sizeof name);
    if (code != 0) {
        errno = code;
        return -1;
    }
#endif
    return open(name, O_RDWR | O_NOCTTY | O_CLOEXEC);
}

/* The negated tag of the failed call, a full table of terminals (`EAGAIN`) as `Exhausted`. */
static long saw_pty_failure(void) {
    long answer = saw_failure();
    return answer == -SAW_TAG_WOULD_BLOCK ? -SAW_TAG_EXHAUSTED : answer;
}

/* Makes a pseudo-terminal: this process's end in `ends_out[0]`, close-on-exec and non-blocking, and
 * the terminal in `ends_out[1]`, close-on-exec and blocking, neither a standard stream and neither
 * this process's controlling terminal. 0, or the negated tag with nothing left open. macOS makes the
 * master and marks it in two calls, under the descriptor funnel's mutex (the top of this file). */
long __saw_rt_terminal_open_pair(long *ends_out) {
    if (ends_out == NULL) return saw_refuse(SAW_TAG_INVALID);
#ifdef __linux__
    int master = saw_pty_master(O_RDWR | O_NOCTTY | O_CLOEXEC);
#else
    saw_descriptor_hold();
    int master = saw_pty_master(O_RDWR | O_NOCTTY);
    int made = errno;
    saw_descriptor_release();
    errno = made;
#endif
    if (master < 0) return saw_pty_failure();
    int terminal = -1;
    if (grantpt(master) == 0 && unlockpt(master) == 0) terminal = saw_pty_peer(master);
    if (terminal >= 0) terminal = saw_pty_above(terminal);
    int flags = terminal >= 0 ? fcntl(master, F_GETFL) : -1;
    if (flags < 0 || fcntl(master, F_SETFL, flags | O_NONBLOCK) != 0) {
        long answer = saw_pty_failure();
        int saved = errno;
        close(master);
        if (terminal >= 0) close(terminal);
        errno = saved;
        return answer;
    }
    ends_out[0] = master;
    ends_out[1] = terminal;
    return 0;
}

/* Gives the terminal behind `fd` `rows` and `columns`, each 0 to 65535; the programs in front hear of
 * it by `SIGWINCH`. 0, or the negated tag. */
long __saw_rt_terminal_set_size(long fd, long rows, long columns) {
    if (fd < 0 || fd > INT_MAX || rows < 0 || rows > USHRT_MAX || columns < 0 || columns > USHRT_MAX) return saw_refuse(SAW_TAG_INVALID);
    struct winsize size;
    memset(&size, 0, sizeof size);
    size.ws_row = (unsigned short)rows;
    size.ws_col = (unsigned short)columns;
    int rc;
    do { rc = ioctl((int)fd, TIOCSWINSZ, &size); } while (rc != 0 && errno == EINTR);
    return rc == 0 ? 0 : saw_failure();
}

/* The words of `out`: process, parent, group, session, user, effective user,
 * user's group, effective group; how many were filled. */
long __saw_rt_proc_identity(long *out, long count) {
    if (count < 0) return saw_refuse(SAW_TAG_INVALID);
    long words[8] = { (long)getpid(), (long)getppid(), (long)getpgrp(), (long)getsid(0), (long)getuid(),
                      (long)geteuid(), (long)getgid(), (long)getegid() };
    long given = count < 8 ? count : 8;
    for (long k = 0; k < given; k++) out[k] = words[k];
    return given;
}

/* A signal to a process, or to a group when `group` is 1; `number` 0 asks
 * whether it is there. `kill` reads 0 and -1 as my group and everybody, and a
 * group of 1 is -1 to it, so a process below 1 and a group below 2 are
 * refused before any call. */
long __saw_rt_proc_send(long target, long group, long number) {
    if (target < 1 + (group == 1) || target > INT_MAX || (group != 0 && group != 1) || number < 0 || number > INT_MAX)
        return saw_refuse(SAW_TAG_INVALID);
    int rc;
    do { rc = group ? killpg((pid_t)target, (int)number) : kill((pid_t)target, (int)number); }
    while (rc != 0 && errno == EINTR);
    return rc == 0 ? 0 : saw_failure();
}

/* This process leads a group of its own. A session's leader leads one already,
 * and `setpgid(0, 0)` refuses it. */
long __saw_rt_proc_lead_group(void) {
    if (getpgrp() == getpid()) return 0;
    return setpgid(0, 0) == 0 ? 0 : saw_failure();
}

#define SAW_ACCOUNT_BUFFER_LEAST 1024L
#define SAW_ACCOUNT_BUFFER_MOST (1L << 20)

/* The record call's answer as a status: 0 found, NotFound for a name or id
 * the system has none of, else the error's tag. */
static long saw_account_status(int code, int found) {
    if (code == 0) return found ? 0 : saw_refused(SAW_TAG_NOT_FOUND);
    if (code == ENOENT || code == ESRCH) {
        __saw_classify_code(code);
        return SAW_TAG_NOT_FOUND;
    }
    return __saw_classify_code(code);
}

/* Runs `ask` with a buffer that doubles until the record fits. */
typedef int (*saw_account_ask)(const void *key, char *buffer, size_t size, void *record, int *found);

static long saw_account_run(saw_account_ask ask, const void *key, void *record, char **buffer_out) {
    long size = sysconf(_SC_GETPW_R_SIZE_MAX);
    long gsize = sysconf(_SC_GETGR_R_SIZE_MAX);
    if (gsize > size) size = gsize;
    if (size < SAW_ACCOUNT_BUFFER_LEAST) size = SAW_ACCOUNT_BUFFER_LEAST;
    for (;;) {
        char *buffer = malloc((size_t)size);
        int found = 0;
        if (buffer == NULL) return __saw_classify_code(ENOMEM);
        int code = ask(key, buffer, (size_t)size, record, &found);
        if (code == EINTR) {
            free(buffer);
            continue;
        }
        if (code == ERANGE) {
            free(buffer);
            if (size >= SAW_ACCOUNT_BUFFER_MOST) {
                __saw_classify_code(ERANGE);
                return SAW_TAG_EXHAUSTED;
            }
            size *= 2;
            continue;
        }
        long status = saw_account_status(code, found);
        if (status == 0) *buffer_out = buffer; else free(buffer);
        return status;
    }
}

struct saw_account_key { long kind; unsigned long id; const char *name; };

static int saw_ask_name(const void *key, char *buffer, size_t size, void *record, int *found) {
    const struct saw_account_key *k = key;
    if (k->kind == 0) {
        struct passwd *result = NULL;
        int code = getpwuid_r((uid_t)k->id, record, buffer, size, &result);
        *found = result != NULL;
        return code;
    }
    struct group *result = NULL;
    int code = getgrgid_r((gid_t)k->id, record, buffer, size, &result);
    *found = result != NULL;
    return code;
}

static int saw_ask_id(const void *key, char *buffer, size_t size, void *record, int *found) {
    const struct saw_account_key *k = key;
    if (k->kind == 0) {
        struct passwd *result = NULL;
        int code = getpwnam_r(k->name, record, buffer, size, &result);
        *found = result != NULL;
        return code;
    }
    struct group *result = NULL;
    int code = getgrnam_r(k->name, record, buffer, size, &result);
    *found = result != NULL;
    return code;
}

/* The name of user (`kind` 0) or group (1) `id`, in a block the caller gives
 * back, or NULL with the positive tag: `NotFound` when it has none. */
char *__saw_rt_account_name(long kind, long id, long *status_out) {
    if ((kind != 0 && kind != 1) || id < 0 || id > 4294967295L) {
        *status_out = saw_refused(SAW_TAG_INVALID);
        return NULL;
    }
    struct saw_account_key key = { kind, (unsigned long)id, NULL };
    union { struct passwd user; struct group group; } record;
    char *buffer = NULL;
    long status = saw_account_run(saw_ask_name, &key, &record, &buffer);
    if (status != 0) {
        *status_out = status;
        return NULL;
    }
    char *copy = saw_copy_text(kind == 0 ? record.user.pw_name : record.group.gr_name, SIZE_MAX / 2, status_out);
    free(buffer);
    return copy;
}

/* The id of the user or group called `name`: 0 or more, or the negated tag. */
long __saw_rt_account_id(long kind, const char *name) {
    if ((kind != 0 && kind != 1) || name == NULL) return saw_refuse(SAW_TAG_INVALID);
    struct saw_account_key key = { kind, 0, name };
    union { struct passwd user; struct group group; } record;
    char *buffer = NULL;
    long status = saw_account_run(saw_ask_id, &key, &record, &buffer);
    if (status != 0) return -status;
    long id = kind == 0 ? (long)record.user.pw_uid : (long)record.group.gr_gid;
    free(buffer);
    return id;
}

/* ---- DF-113b: the blocking-extern offload thread ------------------------
 * The offload seams are Saw (runtime/common/offload.saw); this thread body is
 * C because it calls a raw function pointer. `job->fn` is a compiler-
 * synthesized thunk that reads its arguments from `job->args` (design 183),
 * so this file needs no arity knowledge. The body touches only its own job
 * and the pipe's write end: run, store the result, publish `done` with
 * release, then write one byte.
 *
 * The raw code a failing call stamps lands in this thread's slot, which the
 * caller never reads, so `done` carries it: `1 + 2 * code`, and
 * `__saw_rt_offload_take` stamps it on the thread that takes the job.
 *
 * Layout must match `struct Job` in offload.saw (48 bytes, static_assert
 * there). `done` is accessed atomically on both sides. */
struct saw_offload_job {
    long fn;
    long args;
    long result;
    long done;      /* atomic */
    int  pipe_r;
    int  pipe_w;
    long thread;    /* pthread_t slot */
};

static void *__saw_offload_thread(void *jobp) {
    struct saw_offload_job *job = (struct saw_offload_job *)jobp;
    long (*thunk)(long) = (long (*)(long))job->fn;
    long res = thunk(job->args);
    job->result = res;
    __atomic_store_n(&job->done, 1L + 2L * __saw_rt_last_raw_code(), __ATOMIC_RELEASE);
    unsigned char one = 1;
    ssize_t w = write(job->pipe_w, &one, 1);
    (void)w;
    return NULL;
}

/* The offload thread's address, for `offload_start` to pass to
 * `__saw_rt_thread_spawn`. */
void *__saw_offload_thread_ptr(void) {
    return (void *)__saw_offload_thread;
}

/* ---- DF-186c: no 32-bit atomics through a pointer -----------------------
 * The Linux body of `__saw_rt_lock_acquire` / `_release`, the one-word lock
 * behind `Mutex<T>` (runtime/ABI.md). The macOS body is Saw
 * (runtime/host_macos/lock.saw).
 *
 * The futex word is the low four bytes of the `Int` std passes in; both
 * hosted targets are little-endian. Drepper's three states: 0 unlocked,
 * 1 locked, 2 locked with waiters, so uncontended acquire and release never
 * enter the kernel. Zero is unlocked, so a zero-initialized static `Mutex` is
 * valid.
 */
#ifdef __linux__
#include <linux/futex.h>
#include <sys/syscall.h>
#include <limits.h>
#include <stdint.h>

static void saw_futex_wait(uint32_t *word, uint32_t expect) {
    syscall(SYS_futex, word, FUTEX_WAIT_PRIVATE, expect, NULL, NULL, 0);
}

static void saw_futex_wake_one(uint32_t *word) {
    syscall(SYS_futex, word, FUTEX_WAKE_PRIVATE, 1, NULL, NULL, 0);
}

void __saw_rt_lock_acquire(void *state) {
    uint32_t *word = (uint32_t *)state;
    uint32_t expected = 0;
    if (__atomic_compare_exchange_n(word, &expected, 1u, 0,
                                    __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)) {
        return;   /* uncontended: no syscall */
    }
    /* Mark the lock contended before sleeping so the holder knows to wake us.
     * Swapping (not storing) catches a release that happened in between. */
    while (__atomic_exchange_n(word, 2u, __ATOMIC_ACQUIRE) != 0u) {
        saw_futex_wait(word, 2u);
    }
}

void __saw_rt_lock_release(void *state) {
    uint32_t *word = (uint32_t *)state;
    if (__atomic_exchange_n(word, 0u, __ATOMIC_RELEASE) == 2u) {
        saw_futex_wake_one(word);
    }
}

/* The try: a compare-exchange from unlocked to locked. The contract needs only
 * an atomic read and an acquire on success; seq_cst is stronger and costs
 * nothing here. A word the caller holds is 1 or 2, so the exchange fails and
 * the answer is 0. */
long __saw_rt_lock_try_acquire(void *state) {
    uint32_t *word = (uint32_t *)state;
    uint32_t expected = 0;
    return __atomic_compare_exchange_n(word, &expected, 1u, 0,
                                       __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST) ? 1 : 0;
}

/* ---- DF-113a: no C struct layout ---------------------------------------
 * `struct epoll_event` is packed on x86_64 only: 12 bytes with `data` at 4
 * there, 16 bytes with `data` at 8 elsewhere (aarch64 included).
 * host_linux/reactor.saw asks for the target's layout instead of hardcoding
 * it. */
#include <sys/epoll.h>

long __saw_epoll_event_size(void) {
    return (long)sizeof(struct epoll_event);
}

long __saw_epoll_data_offset(void) {
    return (long)offsetof(struct epoll_event, data);
}
#endif /* __linux__ */
