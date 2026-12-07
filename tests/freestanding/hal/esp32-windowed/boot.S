/* Freestanding-suite boot stub: the original ESP32 under Espressif's QEMU, windowed, esptool image.
 *
 * A TEST STUB IS NOT A KERNEL. It owns the reset path, a vector table that
 * reports every fault but the window exceptions, and the hooks every case
 * needs. Everything above them is Saw. The whole native surface:
 *
 *   _entry                          the first instruction the ROM runs
 *   fs_console_write(ptr, len)      bytes out of UART0
 *   fs_platform_exit(code)          stop the machine carrying `code`
 *   fs_clock_ticks()                timer group 0's timer 0, 64 bits
 *   fs_clock_frequency()            the rate it counts at, in ticks per second
 *   fs_cpu_cycles()                 CCOUNT, to hold that rate against the CPU's clock
 *
 * This is hal/esp32/boot.S for the windowed ABI, and differs in four ways:
 *
 *   - The start-up keeps the register windows. PS.WOE is set so `entry` and
 *     `retw` rotate a window, WINDOWBASE is 0 and WINDOWSTART 1 (only the
 *     base window live), and the case is entered with `callx8`. A word at
 *     [sp-12] below the bottom frame holds a valid stack pointer: the first
 *     window spill reads its caller's stack pointer from there.
 *   - The `fs_*` hooks are windowed bodies (`entry` / `retw`), since Saw
 *     reaches them with `callx8`.
 *   - The six window vectors (overflow and underflow for 4, 8 and 12 registers)
 *     are the architecture's fixed save and restore sequences instead of
 *     fault reports. The Xtensa ISA defines them with the windowed ABI's
 *     spill layout (the base save area of a frame is at [sp-16..sp-4], the
 *     extra save area of an 8- or 12-register call below its caller's stack
 *     pointer at [caller sp-32..] and [caller sp-48..]); each sequence is
 *     written from the definitions of `s32e`, `l32e`, `rfwo` and `rfwu` in
 *     the ISA's window overflow and underflow exception handlers. Every
 *     other vector reports and stops, as in the call0 stub.
 *   - The fault path and the fall-off path end through `exit_body`, a label
 *     inside `fs_platform_exit` past its `entry`, so no call0 caller enters a
 *     windowed function. The fault report's own helpers are leaf code with no
 *     windowed caller and keep call0 calls among themselves.
 *
 * The ROM has no direct boot: it copies each segment of an esptool image to
 * its RAM address and enters the header's entry with a windowed call, PS.WOE
 * set and WINDOWBASE nonzero. The first act is to reset the windows to a known
 * state: writing WINDOWBASE renames every address register, which is why
 * nothing is kept in one across it. Nothing is copied here, since the ROM
 * placed every segment (hal/esp32/link.ld); only .bss is zeroed. The part has
 * no SYSTIMER, so the clock is timer group 0's timer 0, started here, and the
 * two watchdogs the ROM leaves running are switched off first.
 */

    .equ UART0_FIFO,     0x3FF40000
    .equ TIMG0,          0x3FF5F000
    .equ T0CONFIG,       0x00
    .equ T0LO,           0x04
    .equ T0HI,           0x08
    .equ T0UPDATE,       0x0C       /* any write latches the counter into T0LO and T0HI */
    .equ WDTCONFIG0,     0x48
    .equ WDTWPROTECT,    0x64
    .equ RTC_WDTCONFIG0, 0x3FF4808C
    .equ RTC_WDTWPROTECT, 0x3FF480A4
    .equ WDT_KEY,        0x50D83AA1 /* unlocks a watchdog's registers for writing */
    /* The ROM leaves the CPU and APB on the 40 MHz crystal (the PLL is off), so
     * DIVIDER 2 counts at 20 MHz (cases/clock_rate.saw holds it against CCOUNT).
     * A TIMG alarm never raises its interrupt under Espressif's QEMU `esp32`
     * machine, so a timer interrupt here must use CCOMPARE0. */
    .equ T0_RUN,         0xC0004000 /* EN | INCREASE | DIVIDER 2: APB's 40 MHz halved */
    .equ T0_HZ,          20000000
    .equ SYS_EXIT,       1          /* simcall's exit service */
    .equ EXIT_FELL_OFF,  70         /* fs_main returned without reporting */
    .equ EXIT_FAULT,     71         /* an exception reached a vector */

    /* The emulator reads ATOMCTL's low two bits and makes `s32c1i` fault when
     * they are zero. The ROM leaves 0x15; setting it here keeps the image from
     * depending on what the ROM did. */
    .equ ATOMCTL_VALUE,  0x15

    /* INTLEVEL 15, EXCM 0, UM 0, WOE 1 (bit 18). */
    .equ PS_BOOT,        0x4000F

    .section .entry, "ax"
    .literal .Lbss_start, _bss_start
    .literal .Lbss_end, _bss_end
    .literal .Lvecbase, _vector_base
    .literal .Lstack, _stack_top
    .literal .Lmain, fs_main
    .literal .Lps_boot, PS_BOOT
    .literal .Ltimg0, TIMG0
    .literal .Lwdt_key, WDT_KEY
    .literal .Lrtc_cfg, RTC_WDTCONFIG0
    .literal .Lrtc_prot, RTC_WDTWPROTECT
    .literal .Lt0_run, T0_RUN
    .align 4
    .global _entry
_entry:
    movi    a2, 1                   /* a0-a3 are never window-checked, so PS.WOE can stay set */
    wsr     a2, windowstart
    movi    a2, 0
    wsr     a2, windowbase
    rsync
    l32r    a9, .Lps_boot
    wsr     a9, ps
    rsync
    movi    a9, ATOMCTL_VALUE
    wsr     a9, atomctl

    l32r    a8, .Ltimg0             /* timer group 0's watchdog off */
    l32r    a9, .Lwdt_key
    s32i    a9, a8, WDTWPROTECT
    movi    a10, 0
    s32i    a10, a8, WDTCONFIG0
    s32i    a10, a8, WDTWPROTECT
    l32r    a11, .Lrtc_prot        /* the RTC watchdog off */
    s32i    a9, a11, 0
    l32r    a12, .Lrtc_cfg
    s32i    a10, a12, 0
    s32i    a10, a11, 0
    l32r    a9, .Lt0_run            /* the clock */
    s32i    a9, a8, T0CONFIG

    l32r    a3, .Lbss_start         /* .bss, zeroed a word at a time */
    l32r    a4, .Lbss_end
    movi    a5, 0
1:  bgeu    a3, a4, 2f
    s32i    a5, a3, 0
    addi    a3, a3, 4
    j       1b
2:  l32r    a9, .Lvecbase
    wsr     a9, vecbase
    isync
    l32r    a1, .Lstack
    addi    a1, a1, -64             /* headroom above the bottom frame */
    addi    a2, a1, 32
    addi    a3, a1, -12
    s32i    a2, a3, 0               /* the word the first spill reads as the caller's sp */

    /* Enter the case. A case reports its own verdict and exits through
     * `fs_platform_exit`; RETURNING here is a case that never said anything,
     * which must not read as a pass. */
    l32r    a8, .Lmain
    callx8  a8
    movi    a2, EXIT_FELL_OFF
    j       exit_body

/* ---- vectors, IRAM; VECBASE must be the table's first byte ---------------- */

/* The six window vectors run with PS.EXCM set and WINDOWBASE rotated to the
 * window being saved or restored; `s32e` and `l32e` address the save area
 * through the rotated registers. Every other entry reports itself and ends
 * the machine: a case that faults prints one line naming the vector, the
 * cause and where, and exits non-zero. */
    .section .iram.vectors, "ax"
    .literal .Lkstack, _stack_top
    .literal .Lreport, fs_fault_report

    .align 1024
    .global _vector_base
_vector_base:
    .org 0x000
    s32e    a0, a5, -16             /* WindowOverflow4: save a0-a3 below the frame's sp (a5) */
    s32e    a1, a5, -12
    s32e    a2, a5, -8
    s32e    a3, a5, -4
    rfwo
    .org 0x040
    l32e    a0, a5, -16             /* WindowUnderflow4: restore a0-a3 */
    l32e    a1, a5, -12
    l32e    a2, a5, -8
    l32e    a3, a5, -4
    rfwu
    .org 0x080
    s32e    a0, a9, -16             /* WindowOverflow8: a0-a3 below a9; a4-a7 below the caller's sp */
    l32e    a0, a1, -12
    s32e    a1, a9, -12
    s32e    a2, a9, -8
    s32e    a3, a9, -4
    s32e    a4, a0, -32
    s32e    a5, a0, -28
    s32e    a6, a0, -24
    s32e    a7, a0, -20
    rfwo
    .org 0x0C0
    l32e    a0, a9, -16             /* WindowUnderflow8 */
    l32e    a1, a9, -12
    l32e    a2, a9, -8
    l32e    a7, a1, -12
    l32e    a3, a9, -4
    l32e    a4, a7, -32
    l32e    a5, a7, -28
    l32e    a6, a7, -24
    l32e    a7, a7, -20
    rfwu
    .org 0x100
    s32e    a0, a13, -16            /* WindowOverflow12: a0-a3 below a13; a4-a11 below the caller's sp */
    l32e    a0, a1, -12
    s32e    a1, a13, -12
    s32e    a2, a13, -8
    s32e    a3, a13, -4
    s32e    a4, a0, -48
    s32e    a5, a0, -44
    s32e    a6, a0, -40
    s32e    a7, a0, -36
    s32e    a8, a0, -32
    s32e    a9, a0, -28
    s32e    a10, a0, -24
    s32e    a11, a0, -20
    rfwo
    .org 0x140
    l32e    a0, a13, -16            /* WindowUnderflow12 */
    l32e    a1, a13, -12
    l32e    a2, a13, -8
    l32e    a11, a1, -12
    l32e    a3, a13, -4
    l32e    a4, a11, -48
    l32e    a5, a11, -44
    l32e    a6, a11, -40
    l32e    a7, a11, -36
    l32e    a8, a11, -32
    l32e    a9, a11, -28
    l32e    a10, a11, -24
    l32e    a11, a11, -20
    rfwu
    .org 0x180
    movi    a2, 0x180               /* Level2 */
    j       vec_fatal
    .org 0x1C0
    movi    a2, 0x1C0               /* Level3 */
    j       vec_fatal
    .org 0x200
    movi    a2, 0x200               /* Level4 */
    j       vec_fatal
    .org 0x240
    movi    a2, 0x240               /* Level5 */
    j       vec_fatal
    .org 0x280
    movi    a2, 0x280               /* Debug */
    j       vec_fatal
    .org 0x2C0
    movi    a2, 0x2C0               /* NMI */
    j       vec_fatal
    .org 0x300
    movi    a2, 0x300               /* Kernel: an exception with PS.UM=0 */
    j       vec_fatal
    .org 0x340
    movi    a2, 0x340               /* User: an exception with PS.UM=1 */
    j       vec_fatal
    .org 0x3C0
    movi    a2, 0x3C0               /* Double: an exception with PS.EXCM=1 */
    j       vec_fatal
    .org 0x400

vec_fatal:
    rsr     a3, exccause
    rsr     a4, epc1
    rsr     a5, excvaddr
    l32r    a1, .Lkstack
    l32r    a8, .Lreport
    callx0  a8
1:  j       1b

/* ---- the fault report ----------------------------------------------------- */

/* fs_fault_report(vector, exccause, epc1, excvaddr) — never returns. The
 * four values wait in callee-saved registers while the line is written. The
 * cause is named for the ones a bare program meets; the numbers are the
 * ISA's. Reached with `callx0` from a vector and left through `exit_body`, it
 * and its helpers use no window. */
    .section .text.fault, "ax"
    /* esp-clang's default external assembler writes a literal's offset from
     * a local label into the literal's bytes with a RELA addend of 0, which
     * ld.lld uses, so the literal would resolve to its section's start. The
     * runner assembles this file with -fintegrated-as (xtensa_cc_args), whose
     * relocations carry the offset. (SL-1228) */
    .literal .Lfault_intro, .Lintro
    .literal .Lfault_cause, .Lcause_label
    .literal .Lfault_epc, .Lepc_label
    .literal .Lfault_addr, .Laddr_label
    .literal .Lfault_end, .Lnewline
    .align 4
    .global fs_fault_report
fs_fault_report:
    mov     a12, a2
    mov     a13, a3
    mov     a14, a4
    mov     a15, a5
    l32r    a2, .Lfault_intro
    call0   put_text
    mov     a2, a12
    call0   put_hex
    l32r    a2, .Lfault_cause
    call0   put_text
    mov     a2, a13
    call0   put_hex
    movi    a2, 0x20
    call0   put_byte
    mov     a2, a13
    call0   cause_name
    call0   put_text
    l32r    a2, .Lfault_epc
    call0   put_text
    mov     a2, a14
    call0   put_hex
    l32r    a2, .Lfault_addr
    call0   put_text
    mov     a2, a15
    call0   put_hex
    l32r    a2, .Lfault_end
    call0   put_text
    movi    a2, EXIT_FAULT
    j       exit_body

/* The text of an ISA exception cause, or an empty string. A `call0` target
 * must be 4-byte aligned, so each routine below starts on that boundary. */
    .section .text.fault_name, "ax"
    .literal .Lnames, .Lcause_table
    .literal .Lunnamed, .Lno_name
    .align 4
cause_name:
    l32r    a8, .Lnames
1:  l32i    a9, a8, 0
    bltz    a9, 2f
    beq     a9, a2, 3f
    addi    a8, a8, 8
    j       1b
2:  l32r    a2, .Lunnamed
    ret
3:  l32i    a2, a8, 4
    ret

/* put_byte(a2): one byte to the console. */
    .section .text.put, "ax"
    .literal .Luart_put, UART0_FIFO
    .align 4
put_byte:
    l32r    a8, .Luart_put
    s8i     a2, a8, 0
    ret

/* put_text(a2): a NUL-terminated string. */
    .align 4
put_text:
    l32r    a8, .Luart_put
1:  l8ui    a9, a2, 0
    beqz    a9, 2f
    s8i     a9, a8, 0
    addi    a2, a2, 1
    j       1b
2:  ret

/* put_hex(a2): `0x` and eight hex digits. */
    .align 4
put_hex:
    l32r    a8, .Luart_put
    movi    a9, 0x30
    s8i     a9, a8, 0
    movi    a9, 0x78
    s8i     a9, a8, 0
    movi    a10, 28
1:  ssr     a10
    srl     a9, a2
    movi    a11, 15
    and     a9, a9, a11
    movi    a11, 10
    bltu    a9, a11, 2f
    addi    a9, a9, 39              /* 'a' - 10 - '0' */
2:  addi    a9, a9, 0x30
    s8i     a9, a8, 0
    addi    a10, a10, -4
    bgez    a10, 1b
    ret

    .section .rodata.fault, "a"
.Lintro:       .asciz "fs: fault vector="
.Lcause_label: .asciz " exccause="
.Lepc_label:   .asciz " epc1="
.Laddr_label:  .asciz " excvaddr="
.Lnewline:     .asciz "\n"
.Lno_name:     .asciz ""
.Lname_0:      .asciz "IllegalInstruction"
.Lname_1:      .asciz "Syscall"
.Lname_2:      .asciz "InstrFetchError"
.Lname_3:      .asciz "LoadStoreError"
.Lname_4:      .asciz "Level1Interrupt"
.Lname_5:      .asciz "Alloca"
.Lname_6:      .asciz "IntegerDivideByZero"
.Lname_9:      .asciz "Unaligned"
.Lname_12:     .asciz "InstrDataError"
.Lname_13:     .asciz "LoadStoreDataError"
.Lname_14:     .asciz "InstrAddrError"
.Lname_15:     .asciz "LoadStoreAddrError"
.Lname_20:     .asciz "InstrProhibited"
.Lname_28:     .asciz "LoadProhibited"
.Lname_29:     .asciz "StoreProhibited"
.Lname_32:     .asciz "Coprocessor0Disabled"
    .align 4
.Lcause_table:
    .word 0, .Lname_0
    .word 1, .Lname_1
    .word 2, .Lname_2
    .word 3, .Lname_3
    .word 4, .Lname_4
    .word 5, .Lname_5
    .word 6, .Lname_6
    .word 9, .Lname_9
    .word 12, .Lname_12
    .word 13, .Lname_13
    .word 14, .Lname_14
    .word 15, .Lname_15
    .word 20, .Lname_20
    .word 28, .Lname_28
    .word 29, .Lname_29
    .word 32, .Lname_32
    .word -1, 0

/* ---- the console ---------------------------------------------------------- */

/* void fs_console_write(const char *ptr, unsigned len)
 *
 * One byte store per character: the UART's FIFO never reports full under the
 * emulator, so there is nothing to poll. */
    .section .text.console, "ax"
    .literal .Luart_write, UART0_FIFO
    .align 4
    .global fs_console_write
fs_console_write:
    entry   a1, 16
    beqz    a3, 2f
    l32r    a8, .Luart_write
1:  l8ui    a9, a2, 0
    s8i     a9, a8, 0
    addi    a2, a2, 1
    addi    a3, a3, -1
    bnez    a3, 1b
2:  retw

/* ---- the exit ------------------------------------------------------------- */

/* void fs_platform_exit(unsigned code) — never returns.
 *
 * `simcall` with a2 = SYS_EXIT and a3 = the status ends QEMU when it runs with
 * -semihosting. A FAILING exit must never read as a passing one, so a nonzero
 * `code` whose low byte is zero is promoted to 1: the host sees the low
 * byte of the status. `exit_body` is the part past `entry`, entered by a
 * jump from the start-up and the fault report, which run no window. */
    .section .text.exit, "ax"
    .align 4
    .global fs_platform_exit
fs_platform_exit:
    entry   a1, 16
exit_body:
    mov     a3, a2
    beqz    a3, 1f
    movi    a8, 0xFF
    and     a3, a3, a8
    bnez    a3, 1f
    movi    a3, 1
1:  movi    a2, SYS_EXIT
    simcall
2:  waiti   15
    j       2b

/* ---- the clock ------------------------------------------------------------ */

/* unsigned long long fs_clock_ticks(void)
 *
 * Timer 0 of timer group 0, a 64-bit counter at 20 MHz. Its value registers
 * hold a latch: a write to T0UPDATE takes one, and both halves are read from
 * it, so they cannot tear. */
    .section .text.clock, "ax"
    .literal .Ltimer, TIMG0
    .literal .Lt0_hz, T0_HZ
    .align 4
    .global fs_clock_ticks
fs_clock_ticks:
    entry   a1, 16
    l32r    a8, .Ltimer
    movi    a9, 1
    s32i    a9, a8, T0UPDATE
    memw
    l32i    a2, a8, T0LO
    l32i    a3, a8, T0HI
    retw

/* unsigned long long fs_clock_frequency(void) */
    .align 4
    .global fs_clock_frequency
fs_clock_frequency:
    entry   a1, 16
    l32r    a2, .Lt0_hz
    movi    a3, 0
    retw

/* unsigned fs_cpu_cycles(void): CCOUNT, which runs at the CPU's clock. A case
 * sets it against `fs_clock_ticks` to hold the rate `fs_clock_frequency`
 * claims. */
    .align 4
    .global fs_cpu_cycles
fs_cpu_cycles:
    entry   a1, 16
    rsr     a2, ccount
    retw
