// The guard of a hosted case's stack on arm64 (`hal/hosted.c`): pages mapped
// nowhere. The boot stub maps memory in blocks of 1 GiB, so this builds a
// table that maps the same addresses with the 2 MiB the guard is in as pages,
// and leaves the guard's out.

typedef unsigned char u8;
typedef unsigned long usize;
typedef unsigned long long u64;

#define ENTRIES 512
#define PAGE 0x1000UL
#define BLOCK 0x200000UL
#define MEMORY_BASE 0x40000000UL
// Valid, access flag, inner shareable, attribute 1 (normal memory), as the
// stub's own block; a page's descriptor has bit 1 set where a block's has not,
// and a table's is its address with both low bits.
#define NORMAL_BLOCK 0x705UL
#define NORMAL_PAGE 0x707UL
#define TABLE 0x3UL

extern u64 _page_table[];
static u64 top[ENTRIES] __attribute__((aligned(4096)));
static u64 blocks[ENTRIES] __attribute__((aligned(4096)));
static u64 pages[ENTRIES] __attribute__((aligned(4096)));

void fs_guard_vectors(void);

void fs_guard(u8 *base, usize bytes) {
    usize first = (usize)base;
    usize split = first & ~(BLOCK - 1);
    for (usize i = 0; i < ENTRIES; i++) {
        usize block = MEMORY_BASE + i * BLOCK;
        blocks[i] = block == split ? ((usize)pages | TABLE) : (block | NORMAL_BLOCK);
        usize page = split + i * PAGE;
        pages[i] = page >= first && page < first + bytes ? 0 : (page | NORMAL_PAGE);
    }
    top[0] = _page_table[0];
    top[1] = (usize)blocks | TABLE;
    __asm__ volatile(
        "msr vbar_el1, %0\n"
        "dsb ish\n"
        "msr ttbr0_el1, %1\n"
        "isb\n"
        "tlbi vmalle1\n"
        "dsb ish\n"
        "isb\n" ::"r"(fs_guard_vectors), "r"(top) : "memory");
}

// Every vector is the one report, on the boot stub's stack, since the one
// that ran out is where the exception finds the stack pointer.
__asm__(
    ".section .text.fs_guard_vectors, \"ax\", @progbits\n"
    ".balign 2048\n"
    ".globl fs_guard_vectors\n"
    "fs_guard_vectors:\n"
    ".rept 16\n"
    "    b fs_guard_trap\n"
    "    .balign 128\n"
    ".endr\n"
    "fs_guard_trap:\n"
    "    mrs x0, far_el1\n"
    "    ldr x1, =_stack_top\n"
    "    mov sp, x1\n"
    "    b fs_guard_fault\n"
    "    .ltorg\n"
    ".section .text.fs_call_on_stack, \"ax\", @progbits\n"
    ".balign 4\n"
    ".globl fs_call_on_stack\n"
    "fs_call_on_stack:\n"
    "    stp x29, x30, [sp, #-32]!\n"
    "    str x19, [sp, #16]\n"
    "    mov x19, sp\n"
    "    mov sp, x1\n"
    "    blr x0\n"
    "    mov sp, x19\n"
    "    ldr x19, [sp, #16]\n"
    "    ldp x29, x30, [sp], #32\n"
    "    ret\n");
