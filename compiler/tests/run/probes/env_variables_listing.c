/* The C half of env_variables_listing.saw: the twin, which reads `environ` itself and splits each
 * entry at its first `=`, and the launcher that runs the program again with an environment a parent
 * made. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __APPLE__
#include <crt_externs.h>
#include <mach-o/dyld.h>
#define ENVIRON (*_NSGetEnviron())
#else
extern char **environ;
#define ENVIRON environ
#endif

/* The program's own path. */
static const char *self_path(void) {
    static char path[4096];
#ifdef __APPLE__
    uint32_t size = sizeof path;
    if (_NSGetExecutablePath(path, &size) != 0) return NULL;
#else
    ssize_t n = readlink("/proc/self/exe", path, sizeof path - 1);
    if (n < 0) return NULL;
    path[n] = 0;
#endif
    return path;
}

/* Runs this program as a child with the argument `mode` and an environment of the kind `kind`:
 * 0 none, 1 many entries, 2 odd ones (no `=`, a `=` in a value, an empty value, an empty name,
 * bytes that are no text, a duplicate), 3 a few ordinary ones with the allocator's scribbling on.
 * Its standard output is this one's. Returns its exit status, or 255 + signal. */
long probe_run_child(const char *mode, long kind) {
    const char *self = self_path();
    char *none[] = {NULL};
    char *odd[] = {"NOEQ", "=lead", "A=b=c", "EMPTY=", "BYTES=caf\xE9\xFF", "A\xE9N=x", "DUP=1", "DUP=2",
                   "", "TAIL=end", NULL};
    char *scribbling[] = {
#ifdef __APPLE__
        "MallocScribble=1",
#else
        "MALLOC_PERTURB_=165",
#endif
        "PLAIN=yes", NULL};
    char *many[301];
    char *const *envp = kind == 0 ? none : kind == 2 ? odd : kind == 3 ? scribbling : many;
    if (kind == 1) {
        for (int k = 0; k < 300; k++) {
            char entry[64];
            snprintf(entry, sizeof entry, "MANY_%d=value_%d", k, k);
            many[k] = strdup(entry);
        }
        many[300] = NULL;
    }
    pid_t pid = fork();
    if (pid == 0) {
        execle(self, self, "child", mode, (char *)NULL, envp);
        _exit(127);
    }
    int status;
    waitpid(pid, &status, 0);
    if (kind == 1) for (int k = 0; k < 300; k++) free(many[k]);
    return WIFEXITED(status) ? WEXITSTATUS(status) : 255 + WTERMSIG(status);
}

/* How many entries of `environ` hold at least a byte. */
long probe_environ_entries(void) {
    long n = 0;
    for (char **e = ENVIRON; e && *e; e++) if (**e) n++;
    return n;
}

/* How many entries of `environ` split, at the first `=` (or whole, with an empty value, when
 * there is none), into exactly this name and this value. */
long probe_environ_matches(const char *name, long name_length, const char *value, long value_length) {
    long found = 0;
    for (char **e = ENVIRON; e && *e; e++) {
        const char *entry = *e;
        if (!*entry) continue;
        const char *equals = strchr(entry, '=');
        long n = equals ? equals - entry : (long)strlen(entry);
        const char *v = equals ? equals + 1 : "";
        if (n == name_length && memcmp(entry, name, n) == 0 &&
            (long)strlen(v) == value_length && memcmp(v, value, value_length) == 0)
            found++;
    }
    return found;
}

static volatile long race_over;
void probe_race_end(void) { __atomic_store_n(&race_over, 1, __ATOMIC_SEQ_CST); }
long probe_race_is_over(void) { return __atomic_load_n(&race_over, __ATOMIC_SEQ_CST); }
