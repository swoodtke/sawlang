/* The C side of file_watch.saw: it stands in the system's call that arms a
   watch on a file, so a write can be put at an exact place in a re-arming, or the
   system can answer that it cannot watch; a write can be put in the look that ends
   a wait whose time ran out; the open descriptors can be counted; and a limit on
   open files that the next open reaches. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <string.h>
#include <sys/resource.h>
#include <unistd.h>
#ifdef __APPLE__
#include <sys/event.h>
#else
#include <sys/inotify.h>
#endif

enum { HOOK_NONE = 0, HOOK_WRITE_BEFORE = 1, HOOK_WRITE_AFTER = 2, HOOK_REFUSE = 3, HOOK_WRITE_AT_LOOK = 4 };

static int hook_mode;
static int hook_skip;
static char hook_path[256];
static struct rlimit saved;

/* Sets what the next arming does, after `skip` armings that do nothing:
   append one byte to `path` just before the watch is registered, just after, or
   refuse it as a system that cannot watch the file does. Refusing lasts until
   mode 0. */
void probe_hook(int mode, const char *path, int skip) {
    hook_mode = mode;
    hook_skip = skip;
    strncpy(hook_path, path, sizeof hook_path - 1);
    hook_path[sizeof hook_path - 1] = 0;
}

static void put_a_byte(void) {
    int fd = open(hook_path, O_WRONLY | O_APPEND);
    if (fd >= 0) {
        (void)!write(fd, "!", 1);
        close(fd);
    }
}

/* What the hook does at this arming: -1 refuse, 0 nothing, 1 write before, 2 write after. */
static int this_arming(void) {
    if (hook_mode == HOOK_REFUSE) {
        return -1;
    }
    if (hook_mode == HOOK_NONE || hook_mode == HOOK_WRITE_AT_LOOK) {
        return 0;
    }
    if (hook_skip > 0) {
        hook_skip--;
        return 0;
    }
    int mode = hook_mode;
    hook_mode = HOOK_NONE;
    return mode;
}

#ifdef __APPLE__
int kevent(int kq, const struct kevent *changes, int nchanges, struct kevent *events, int nevents, const struct timespec *timeout) {
    int (*real)(int, const struct kevent *, int, struct kevent *, int, const struct timespec *) =
        (int (*)(int, const struct kevent *, int, struct kevent *, int, const struct timespec *))dlsym(RTLD_NEXT, "kevent");
    int what = 0;
    if (nchanges > 0 && changes[0].filter == EVFILT_VNODE) {
        what = this_arming();
    }
    if (what == -1) {
        errno = EINVAL;
        return -1;
    }
    if (what == HOOK_WRITE_BEFORE) {
        put_a_byte();
    }
    int answer = real(kq, changes, nchanges, events, nevents, timeout);
    if (what == HOOK_WRITE_AFTER) {
        put_a_byte();
    }
    return answer;
}
#else
int inotify_add_watch(int fd, const char *path, uint32_t mask) {
    int (*real)(int, const char *, uint32_t) = (int (*)(int, const char *, uint32_t))dlsym(RTLD_NEXT, "inotify_add_watch");
    int what = this_arming();
    if (what == -1) {
        errno = EINVAL;
        return -1;
    }
    if (what == HOOK_WRITE_BEFORE) {
        put_a_byte();
    }
    int answer = real(fd, path, mask);
    if (what == HOOK_WRITE_AFTER) {
        put_a_byte();
    }
    return answer;
}
#endif

/* Stands in poll(2): with mode HOOK_WRITE_AT_LOOK set, the first look at one
   descriptor that asks for no wait appends one byte to the file first, so the
   change falls in the instant after a wait's time ran out and before the look
   that ends it. It then answers as the system does. */
int poll(struct pollfd *fds, nfds_t nfds, int timeout) {
    int (*real)(struct pollfd *, nfds_t, int) = (int (*)(struct pollfd *, nfds_t, int))dlsym(RTLD_NEXT, "poll");
    if (hook_mode == HOOK_WRITE_AT_LOOK && nfds == 1 && timeout == 0 && fds[0].events == POLLIN) {
        hook_mode = HOOK_NONE;
        put_a_byte();
    }
    return real(fds, nfds, timeout);
}

/* How many descriptors this process holds open. */
int probe_open_descriptors(void) {
    int count = 0;
    for (int fd = 0; fd < 4096; fd++) {
        if (fcntl(fd, F_GETFD) >= 0) {
            count++;
        }
    }
    return count;
}

/* Lowers the limit on open files to the lowest number that is free, so every
   open after it is refused. Returns 0, or -1 when it could not. */
int probe_refuse_descriptors(void) {
    int spare = dup(0);
    if (spare < 0 || getrlimit(RLIMIT_NOFILE, &saved) != 0) {
        return -1;
    }
    close(spare);
    struct rlimit lowered = saved;
    lowered.rlim_cur = (rlim_t)spare;
    return setrlimit(RLIMIT_NOFILE, &lowered);
}

int probe_allow_descriptors(void) {
    return setrlimit(RLIMIT_NOFILE, &saved);
}
