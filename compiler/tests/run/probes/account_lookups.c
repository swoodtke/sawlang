/* The C half of account_lookups.saw: the twin, which asks the account database through
 * getpwuid_r, getpwnam_r, getgrgid_r and getgrnam_r itself. */
#include <grp.h>
#include <pwd.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define BUFFER 65536

long probe_uid(void) { return (long)getuid(); }
long probe_gid(void) { return (long)getgid(); }

/* The name of user (kind 0) or group (1) `id` in the twin's database, or NULL. The result is
 * valid until the next call on this thread. */
static const char *twin_name(long kind, long id) {
    static __thread char buffer[BUFFER];
    static __thread struct passwd user;
    static __thread struct group group;
    if (kind == 0) {
        struct passwd *found = NULL;
        if (getpwuid_r((uid_t)id, &user, buffer, sizeof buffer, &found) != 0 || !found) return NULL;
        return found->pw_name;
    }
    struct group *found = NULL;
    if (getgrgid_r((gid_t)id, &group, buffer, sizeof buffer, &found) != 0 || !found) return NULL;
    return found->gr_name;
}

/* Whether Saw's answer for `id` agrees with the twin's: `text` and `length` are the name Saw
 * found, or a NULL `text` for no name. Both having none agree. */
long probe_name_agrees(long kind, long id, const char *text, long length) {
    const char *mine = twin_name(kind, id);
    if (!mine || !text) return !mine && !text;
    return (long)strlen(mine) == length && memcmp(mine, text, length) == 0;
}

/* Whether the twin holds a name for `id`. */
long probe_name_exists(long kind, long id) { return twin_name(kind, id) != NULL; }

/* Whether Saw's number for `name` agrees with the twin's: `found` is 0 when Saw found none. */
long probe_id_agrees(long kind, const char *name, long found, long id) {
    static __thread char buffer[BUFFER];
    static __thread struct passwd user;
    static __thread struct group group;
    long number = -1;
    if (kind == 0) {
        struct passwd *record = NULL;
        if (getpwnam_r(name, &user, buffer, sizeof buffer, &record) == 0 && record) number = (long)record->pw_uid;
    } else {
        struct group *record = NULL;
        if (getgrnam_r(name, &group, buffer, sizeof buffer, &record) == 0 && record) number = (long)record->gr_gid;
    }
    if (number < 0 || !found) return number < 0 && !found;
    return number == id;
}
