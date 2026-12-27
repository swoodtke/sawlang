/* The C half of runtime_seams_environment.saw: the twin, which reads `environ` itself, and the
 * launcher that runs this program again with an environment a parent made odd. */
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
 * 0 this process's, 1 none, 2 odd, 3 this process's with the allocator's scribbling on. Its
 * standard output is this one's. Returns its exit status, or 255 + signal. */
long probe_run_child(const char *mode, long kind) {
    const char *self = self_path();
    char *none[] = {NULL};
    char *odd[] = {"NOEQ", "=empty", "BYTES=caf\xE9\xFF", "A=b", "", "DUP=1", "DUP=2", NULL};
    char *scribbling[] = {
#ifdef __APPLE__
        "MallocScribble=1",
#else
        "MALLOC_PERTURB_=165",
#endif
        NULL};
    char *const *envp = kind == 1 ? none : kind == 2 ? odd : kind == 3 ? scribbling : ENVIRON;
    pid_t pid = fork();
    if (pid == 0) {
        execle(self, self, "child", mode, (char *)NULL, envp);
        _exit(127);
    }
    int status;
    waitpid(pid, &status, 0);
    return WIFEXITED(status) ? WEXITSTATUS(status) : 255 + WTERMSIG(status);
}

/* Makes this process's `environ` NULL, as C code that clears the environment does. */
void probe_clear_environ(void) { ENVIRON = NULL; }

/* How many entries of `block` there are: each ended by a NUL, the list by an empty one. */
long probe_block_entries(const char *block) {
    long n = 0;
    while (*block) { n++; block += strlen(block) + 1; }
    return n;
}

/* Whether `block` is two NULs. */
long probe_block_is_two_nuls(const char *block) { return block[0] == 0 && block[1] == 0; }

/* How many entries of `environ` hold at least a byte. */
long probe_environ_entries(void) {
    long n = 0;
    for (char **e = ENVIRON; e && *e; e++) if (**e) n++;
    return n;
}

/* Whether `block` holds exactly the nonempty entries of `environ`, in its order. */
long probe_block_matches_environ(const char *block) {
    for (char **e = ENVIRON; e && *e; e++) {
        if (!**e) continue;
        if (strcmp(*e, block) != 0) return 0;
        block += strlen(block) + 1;
    }
    return *block == 0;
}

/* Whether `block` has an entry that is exactly `text`. */
long probe_block_has(const char *block, const char *text) {
    while (*block) {
        if (strcmp(block, text) == 0) return 1;
        block += strlen(block) + 1;
    }
    return 0;
}

/* How many entries of `block` that name a variable of the race (`RACE_n=value_n`) have the
 * wrong value, are cut or mixed, or appear twice, which no copy of one moment can hold. Entries
 * that belong to something else are not counted. */
long probe_block_torn(const char *block) {
    long torn = 0;
    int seen[64] = {0};
    while (*block) {
        if (strncmp(block, "RACE_", 5) == 0) {
            int n = -1, m = -1;
            if (sscanf(block, "RACE_%d=value_%d", &n, &m) != 2 || n != m || n < 0 || n >= 64) torn++;
            else if (seen[n]++) torn++;
        }
        block += strlen(block) + 1;
    }
    return torn;
}

static volatile long race_over;
void probe_race_end(void) { __atomic_store_n(&race_over, 1, __ATOMIC_SEQ_CST); }
long probe_race_is_over(void) { return __atomic_load_n(&race_over, __ATOMIC_SEQ_CST); }

/* Whether `block` has the entry whose value is `caf` and the bytes E9 and FF, which no text holds. */
long probe_block_has_odd_bytes(const char *block) { return probe_block_has(block, "BYTES=caf\xE9\xFF"); }
