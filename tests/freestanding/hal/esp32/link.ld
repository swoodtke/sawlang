/* Freestanding-suite linker script: the original ESP32, running from RAM.
 *
 * The part's ROM has no direct boot: it loads an esptool image's segments into
 * RAM and jumps to the header's entry, so nothing executes in place from
 * flash. Code and its literal pools run from IRAM at 0x4008_0400; read-only
 * data, .data, .bss and the stack live in DRAM at 0x3FFB_0000, because IRAM
 * takes 32-bit accesses only and a byte load from it faults. Each section's
 * load address is its run address, since the ROM places every segment, so the
 * boot stub copies nothing.
 *
 * L32R reaches only backwards, so `.iram` puts the vector table's literal
 * pool ahead of the table, and every other function's pool just ahead of its
 * code, which one input pattern does. The table needs a 1 KiB-aligned address,
 * and the stubs define `_vector_base` at it.
 *
 * `.fsmark` IS THE ASSERTION. `cases/link_address.saw` puts an `@section`
 * static in it and checks the address it reads back against the number written
 * below: IRAM's first word, 0x4008_0000, whose low 24 bits are the suite's
 * 0x8_0000 and which one 32-bit load reads. DRAM ends below 0x3FFE_0000, where
 * the ROM keeps its own data. No `MEMORY` block: a section placed `> REGION`
 * would take its address from the region's cursor and ignore the explicit one
 * this section exists to test.
 */

OUTPUT_ARCH(xtensa)
ENTRY(_entry)

SECTIONS {
    .fsmark 0x40080000 : {
        KEEP(*(.fsmark))
    }

    .iram 0x40080400 : {
        *(.iram.vectors.literal)
        . = ALIGN(1024);
        KEEP(*(.iram.vectors))
        . = ALIGN(4);
        *(.entry.literal) *(.entry)
        *(.literal .literal.* .text .text.*)
        . = ALIGN(4);
    }

    .rodata 0x3FFB0000 : ALIGN(4) {
        *(.rodata .rodata.*)
        . = ALIGN(4);
    }

    /* A table `@section("saw_table")` places, kept with the read-only data it
     * is read beside. The name is a C identifier, so the linker defines
     * `__start_saw_table` and `__stop_saw_table` around it
     * (`cases/section_walk.saw`). */
    saw_table : ALIGN(4) {
        *(saw_table)
        . = ALIGN(4);
    }

    .data : ALIGN(4) {
        *(.data .data.*)
        . = ALIGN(4);
    }

    .bss (NOLOAD) : ALIGN(16) {
        _bss_start = .;
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(16);
        _bss_end = .;
    }

    .stack (NOLOAD) : ALIGN(16) {
        . += 0x10000;
        _stack_top = .;
    }

    ASSERT(_stack_top <= 0x3FFE0000, "the image's DRAM overruns the ROM's data")
    ASSERT(ADDR(.iram) + SIZEOF(.iram) <= 0x400A0000, "the code overruns IRAM0")

    /DISCARD/ : {
        *(.comment)
        *(.eh_frame .eh_frame_hdr)
        *(.note .note.*)
        *(.xtensa.info)
        *(.xt.prop .xt.prop.* .xt.lit .xt.lit.*)
    }
}
