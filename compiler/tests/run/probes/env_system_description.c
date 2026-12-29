/* The C half of env_system_description.saw: the twin, which asks `uname(2)` itself. */
#include <string.h>
#include <sys/utsname.h>

/* Whether word `which` of `uname` (0 the system, 1 its release, 2 its version, 3 the machine,
 * 4 the host) is exactly the `length` bytes at `text`. */
long probe_uname_is(long which, const char *text, long length) {
    struct utsname name;
    if (uname(&name) != 0) return 0;
    const char *word = which == 0 ? name.sysname : which == 1 ? name.release : which == 2 ? name.version
                     : which == 3 ? name.machine : name.nodename;
    return (long)strlen(word) == length && memcmp(word, text, length) == 0;
}
