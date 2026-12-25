# A jump to a misaligned address completes, link included; the fetch from it fails.
        .text
        .globl main
main:   li    $t0, 0x00400006
        jalr  $t0
