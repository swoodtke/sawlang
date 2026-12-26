/* The C half of runtime_seams_descriptor_directory_text.saw: a `readdir` of
 * this program's own, which the runtime's `__saw_rt_fs_readdir` calls in the
 * same link, so a directory read can be made to fail with an errno. */
#define _GNU_SOURCE
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <stddef.h>

static long failing = 0;

void probe_fail_readdir(long on) {
    failing = on;
}

struct dirent *readdir(DIR *stream) {
    if (failing) {
        errno = EIO;
        return NULL;
    }
    static struct dirent *(*real)(DIR *);
    if (!real) real = (struct dirent *(*)(DIR *))dlsym(RTLD_NEXT, "readdir");
    return real(stream);
}

/* The descriptor behind the stream, which the probe closes to make
 * `closedir` fail. */
long probe_directory_descriptor(void *stream) {
    return dirfd((DIR *)stream);
}
