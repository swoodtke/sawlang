/* The C half of system_error_kinds_of_the_file_system.saw: the error numbers
 * of this host, which differ between hosts, and a limit on the size of a file. */
#include <errno.h>
#include <signal.h>
#include <sys/resource.h>

/* The number at `index` of the list the probe classifies, 0 past its end. */
long probe_errno(long index) {
    static const long numbers[] = {
        ENOTSUP, EOPNOTSUPP, ENOSYS, EISDIR, ENOTDIR, ENOTEMPTY, EXDEV, EROFS, ENOSPC, EDQUOT, EFBIG, EPERM,
        ENOENT,
    };
    if (index < 0 || index >= (long)(sizeof numbers / sizeof numbers[0])) return 0;
    return numbers[index];
}

/* Files may not grow past `bytes`, and a write past it answers `EFBIG`
 * instead of raising SIGXFSZ. */
void probe_limit_file_size(long bytes) {
    struct rlimit limit;
    getrlimit(RLIMIT_FSIZE, &limit);
    limit.rlim_cur = (rlim_t)bytes;
    setrlimit(RLIMIT_FSIZE, &limit);
    signal(SIGXFSZ, SIG_IGN);
}
