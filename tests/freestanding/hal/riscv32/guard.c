// The guard of a hosted case's stack on riscv32 (`hal/hosted.c`): one locked
// PMP entry that grants nothing, which machine mode obeys as well, over a
// range whose size is a power of two and whose base is a multiple of it.

typedef unsigned char u8;
typedef unsigned long usize;

#define PMP_LOCKED 0x80
#define PMP_NAPOT 0x18

void fs_guard_trap(void);

void fs_guard(u8 *base, usize bytes) {
    // A NAPOT entry's low ones say the size: `bytes / 8 - 1`, in units of four
    // bytes above.
    usize entry = ((usize)base >> 2) | (bytes / 8 - 1);
    __asm__ volatile("csrw pmpaddr0, %0" ::"r"(entry));
    __asm__ volatile("csrw pmpcfg0, %0" ::"r"(PMP_LOCKED | PMP_NAPOT));
    __asm__ volatile("csrw mtvec, %0" ::"r"(fs_guard_trap));
    __asm__ volatile("sfence.vma");
}

// The trap leaves the stack that ran out for the boot stub's.
__asm__(
    ".section .text.fs_guard_trap, \"ax\", @progbits\n"
    ".balign 4\n"
    ".globl fs_guard_trap\n"
    "fs_guard_trap:\n"
    "    csrr a0, mtval\n"
    "    la sp, _stack_top\n"
    "    tail fs_guard_fault\n"
    ".section .text.fs_call_on_stack, \"ax\", @progbits\n"
    ".balign 4\n"
    ".globl fs_call_on_stack\n"
    "fs_call_on_stack:\n"
    "    addi sp, sp, -16\n"
    "    sw ra, 12(sp)\n"
    "    sw s0, 8(sp)\n"
    "    mv s0, sp\n"
    "    mv sp, a1\n"
    "    jalr a0\n"
    "    mv sp, s0\n"
    "    lw ra, 12(sp)\n"
    "    lw s0, 8(sp)\n"
    "    addi sp, sp, 16\n"
    "    ret\n");
