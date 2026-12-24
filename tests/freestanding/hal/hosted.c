// The start-up of a hosted case: a program built `-c --runtime` for a
// bare-metal target, whose C entry `main` sawc defines. It is the miniature of
// a system's start-up for a hosted program, in C because Saw cannot name
// `main`.
//
// Where the board can take a range of addresses away (`FS_GUARD_BYTES`, set by
// the runner beside `hal/<arch>/guard.c`), `main` runs on a stack that ends at
// such a range, as runtime/ABI.md asks of a hosted runtime ("The guard below
// each stack"), with memory of somebody else's below it. That memory holds one
// mark in every byte, and both ends of a run count the ones that changed: a
// frame that steps over the guard is a count above zero, and one that meets it
// is a fault inside the guard and a count of zero.

typedef unsigned char u8;
typedef unsigned long usize;

int main(int argc, char **argv);
void fs_console_write(const char *ptr, usize len);
void fs_platform_exit(unsigned code) __attribute__((noreturn));

static void text(const char *s) {
    usize n = 0;
    while (s[n] != 0) n++;
    fs_console_write(s, n);
}

static void number(usize n) {
    char digits[24];
    usize at = sizeof digits;
    do {
        digits[--at] = (char)('0' + n % 10);
        n /= 10;
    } while (n != 0);
    fs_console_write(digits + at, sizeof digits - at);
}

static char *no_arguments[1];
static int status;

static void run(void) { status = main(0, no_arguments); }

#ifdef FS_GUARD_BYTES

#define EXIT_GUARD 72
#define EXIT_ELSEWHERE 73

// The stack, the guard below it, and below both the memory an overflow must
// not reach. The largest frame of a guard case, which an unoptimised build
// holds twice, ends inside `BELOW_BYTES`.
#define STACK_BYTES 0x8000
#define BELOW_BYTES 0x20000
#define MARK 0x5A
#define GUARD_ALIGN 8192

static u8 memory[BELOW_BYTES + FS_GUARD_BYTES + STACK_BYTES] __attribute__((aligned(GUARD_ALIGN)));

// Makes every load and store in `[base, base + bytes)` fault, each fault
// answered by `fs_guard_fault` with the address it was for.
void fs_guard(u8 *base, usize bytes);
// Calls `f` on the stack whose high end is `top`.
void fs_call_on_stack(void (*f)(void), u8 *top);

static void report_below(void) {
    usize changed = 0;
    for (usize i = 0; i < BELOW_BYTES; i++) {
        if (memory[i] != MARK) changed++;
    }
    text("fs hosted bytes_changed_below=");
    number(changed);
    text("\n");
}

// How much of the stack is below the caller's frame.
__attribute__((noinline)) usize fs_stack_left(void) {
    return (usize)__builtin_frame_address(0) - ((usize)memory + BELOW_BYTES + FS_GUARD_BYTES);
}

__attribute__((noreturn)) void fs_guard_fault(usize address) {
    usize base = (usize)memory + BELOW_BYTES;
    int inside = address >= base && address < base + FS_GUARD_BYTES;
    text("\nfs hosted fault_in_guard=");
    number((usize)inside);
    text("\n");
    report_below();
    fs_platform_exit(inside ? EXIT_GUARD : EXIT_ELSEWHERE);
}

void fs_main(void) {
    for (usize i = 0; i < BELOW_BYTES; i++) memory[i] = MARK;
    fs_guard(memory + BELOW_BYTES, FS_GUARD_BYTES);
    fs_call_on_stack(run, memory + sizeof memory);
    report_below();
    text("fs hosted status=");
    number((usize)status);
    text("\n");
    fs_platform_exit((unsigned)status);
}

#else

void fs_main(void) {
    run();
    text("fs hosted status=");
    number((usize)status);
    text("\n");
    fs_platform_exit((unsigned)status);
}

#endif
