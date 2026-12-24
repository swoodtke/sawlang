/* The link script of a process image, for every architecture: the shape a
 * kernel's programs are linked with, which the suite checks and never boots.
 *
 * It names the sections an ordinary program has and no other, each in one
 * memory region, with the zeroed memory last. A section it does not name is
 * placed after the ones it does, so one with bytes in it lands past `.bss`,
 * and the link then stores every zeroed byte before it. The runner holds that
 * no case's image does (`process_image_problem`): `.saw_bt` and arm64's global
 * offset table, which the table of the task dumps once needed, are such
 * sections.
 *
 * `.bss` holds an arena of 64 KiB beside what the program zeroes, so the
 * difference is one no reader misses.
 */

MEMORY {
    IMAGE (rwxa) : ORIGIN = 0x40200000, LENGTH = 0x100000
}

SECTIONS {
    .text : ALIGN(4096) {
        *(.literal .literal.* .text .text.*)
        . = ALIGN(4096);
    } > IMAGE

    .rodata : ALIGN(4096) {
        *(.rodata .rodata.*)
        *(.srodata .srodata.*)
        . = ALIGN(4096);
    } > IMAGE

    .data : ALIGN(4096) {
        *(.data .data.*)
        *(.sdata .sdata.*)
        . = ALIGN(16);
    } > IMAGE

    .bss (NOLOAD) : {
        *(.sbss .sbss.*)
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(16);
        . = . + 0x10000;
    } > IMAGE

    /DISCARD/ : {
        *(.comment)
        *(.eh_frame .eh_frame_hdr)
        *(.note .note.*)
        *(.ARM.attributes)
        *(.ARM.exidx*)
        *(.riscv.attributes)
        *(.xtensa.info)
        *(.xt.prop .xt.prop.* .xt.lit .xt.lit.*)
    }
}
