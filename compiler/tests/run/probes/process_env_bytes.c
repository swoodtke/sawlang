/* The C half of process_env_bytes.saw: what a child's environment holds, read from `environ`
 * itself, so that no shell or library decides which names and bytes are shown. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef __APPLE__
#include <crt_externs.h>
#define ENVIRON (*_NSGetEnviron())
#else
extern char **environ;
#define ENVIRON environ
#endif

static int by_text(const void *a, const void *b) {
    return strcmp(*(char *const *)a, *(char *const *)b);
}

/* Prints each entry of the environment as the hexadecimal of its bytes, one a line, in order of
   those lines. */
void probe_dump_environment(void) {
    size_t count = 0;
    while (ENVIRON[count] != NULL) count++;
    char **lines = calloc(count + 1, sizeof(char *));
    for (size_t i = 0; i < count; i++) {
        size_t length = strlen(ENVIRON[i]);
        lines[i] = malloc(2 * length + 1);
        for (size_t at = 0; at < length; at++) {
            sprintf(lines[i] + 2 * at, "%02x", (unsigned char)ENVIRON[i][at]);
        }
    }
    qsort(lines, count, sizeof(char *), by_text);
    for (size_t i = 0; i < count; i++) {
        printf("%s\n", lines[i]);
        free(lines[i]);
    }
    free(lines);
    fflush(stdout);
}
