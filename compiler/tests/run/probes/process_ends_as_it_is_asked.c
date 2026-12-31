/* The C side of process_ends_as_it_is_asked.saw: a child that ends right after a
   look that found it running. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <signal.h>
#include "probe_signal.h"
#include <stdatomic.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

static atomic_int armed;

/* The next look answers that the child runs, and has ended by the time it
   returns. */
void probe_end_after_the_next_look(void) { atomic_store(&armed, 1); }

int waitid(idtype_t kind, id_t id, siginfo_t *info, int options) {
    int (*real)(idtype_t, id_t, siginfo_t *, int) = (int (*)(idtype_t, id_t, siginfo_t *, int))dlsym(RTLD_NEXT, "waitid");
    int answer = real(kind, id, info, options);
    if (kind == P_PID && atomic_exchange(&armed, 0) != 0) {
        siginfo_t ended;
        probe_signal_child((long)id, SIGTERM);
        while (real(P_PID, id, &ended, WEXITED | WNOWAIT) != 0 && errno == EINTR) {
        }
    }
    return answer;
}
