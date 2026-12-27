/* The C half of runtime_seams_accounts.saw: the twin, which asks the account database itself. */
#define _GNU_SOURCE
#include <grp.h>
#include <pwd.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static char user_buffer[8192], group_buffer[1 << 16];
static struct passwd user_record;
static struct group group_record;

/* The user's name for `id`, or NULL. */
const char *probe_user_name(long id) {
    struct passwd *found = NULL;
    if (getpwuid_r((uid_t)id, &user_record, user_buffer, sizeof user_buffer, &found) != 0) return NULL;
    return found ? found->pw_name : NULL;
}

const char *probe_group_name(long id) {
    struct group *found = NULL;
    if (getgrgid_r((gid_t)id, &group_record, group_buffer, sizeof group_buffer, &found) != 0) return NULL;
    return found ? found->gr_name : NULL;
}

/* The user's id for `name`, or -1. */
long probe_user_id(const char *name) {
    struct passwd *found = NULL;
    if (getpwnam_r(name, &user_record, user_buffer, sizeof user_buffer, &found) != 0) return -1;
    return found ? (long)found->pw_uid : -1;
}

long probe_group_id(const char *name) {
    struct group *found = NULL;
    if (getgrnam_r(name, &group_record, group_buffer, sizeof group_buffer, &found) != 0) return -1;
    return found ? (long)found->gr_gid : -1;
}

long probe_equal(const char *first, const char *second) { return strcmp(first, second) == 0; }

long probe_my_user(void) { return (long)getuid(); }
long probe_my_group(void) { return (long)getgid(); }

/* An id that no account has: the first of a stretch that the twin finds empty. */
long probe_unused_id(long kind) {
    for (long id = 54321; id < 60000; id++) {
        if (kind == 0 ? probe_user_name(id) == NULL : probe_group_name(id) == NULL) return id;
    }
    return -1;
}

/* A name of `length` letters, which no account has. */
const char *probe_long_name(long length) {
    static char name[8200];
    memset(name, 'a', (size_t)length);
    name[length] = 0;
    return name;
}
