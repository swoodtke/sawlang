// A program of `hal/hosted.c`'s for the size of its guard (conformance row T46):
// a caller and a function that calls nothing, each with a frame a little under a
// page, entered with little of the stack left. The caller touches only the top of
// its frame, where its return address is, and the other only the bottom of its
// own, so on riscv32 the two step over a guard of one page.
//
// It is in C because a Saw function that leaves most of its frame untouched calls
// another to use the rest. The runner compiles it through LLVM's IR, where it gives
// each function the request for stack probes that sawc's functions carry, since
// clang ignores its own flag for a bare-metal target.

typedef unsigned char u8;
typedef unsigned long usize;

#define CALLER_BYTES 4000
#define LEAF_BYTES 4040
// Room for the caller's return address and no more, so its frame ends in the guard.
#define ROOM_BYTES 96

// The bytes of the stack below the caller's frame (`hal/hosted.c`).
usize fs_stack_left(void);

// 0, which the optimizer cannot know: it keeps each array whole.
static volatile int zero;

__attribute__((noinline)) static int leaf(int n) {
    volatile u8 a[LEAF_BYTES];
    int at = zero;
    a[at] = (u8)n;
    return a[at];
}

__attribute__((noinline)) static int caller(int n) {
    volatile u8 b[CALLER_BYTES];
    int r = leaf(n);
    return n == 99 ? r + b[zero] : r;
}

__attribute__((noinline)) static int down(int n) {
    volatile u8 mark[16];
    mark[0] = 1;
    if (fs_stack_left() < ROOM_BYTES) return caller(n);
    return down(n) + mark[0];
}

int main(int argc, char **argv) {
    (void)argv;
    return down(argc + 7) != 0;
}
