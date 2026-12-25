# A misaligned load with no handler: exception 4.
        .text
        .globl main
main:   li    $t0, 0x10010002
        lw    $t1, 0($t0)
