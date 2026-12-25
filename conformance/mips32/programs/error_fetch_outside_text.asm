# A jump to the data segment: the fetch fails.
        .text
        .globl main
main:   li    $t0, 0x10010000
        jr    $t0
