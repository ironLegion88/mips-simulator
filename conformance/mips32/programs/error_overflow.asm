# Overflow with no handler: exception 12.
        .text
        .globl main
main:   lui   $t0, 0x7fff
        ori   $t0, $t0, 0xffff
        addi  $t0, $t0, 1
