/* The C side of offload_storages_share_bytes.saw: blocking calls of one to
   five word arguments, each answering a sum or a product the probe states. */
#include <unistd.h>

long ob_five(long a, long b, long c, long d, long e) { return a + b + c + d + e; }
long ob_three(long a, long b, long c) { return a * 100 + b * 10 + c; }
long ob_two(long a, long b) { return a * b; }

/* ob_five after a nap, long enough for a sibling task to cancel the caller
   while its call is in flight. */
long ob_nap_five(long a, long b, long c, long d, long e) {
    usleep(60000);
    return a + b + c + d + e;
}
