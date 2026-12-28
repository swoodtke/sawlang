/* The C side of the probe of `__saw_rt_signal_ignored`: sets a signal's disposition to
   what the probe asks, which no Saw seam does. */
#include <signal.h>

static void handled(int signo) { (void)signo; }

/* The signal `signo` ignored, as a program started by `nohup` has SIGHUP. */
void probe_ignore(long signo) { signal((int)signo, SIG_IGN); }

/* The signal `signo` at its default. */
void probe_default(long signo) { signal((int)signo, SIG_DFL); }

/* The signal `signo` caught by a handler that does nothing. */
void probe_catch(long signo) { signal((int)signo, handled); }
