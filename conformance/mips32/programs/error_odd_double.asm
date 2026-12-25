#! mars: refuses to assemble it
# A double in an odd register is an error, but no exception: Coprocessor 0 records nothing.
        .text
        .globl main
main:   li    $t0, 0x10010000
        nop   #= 0xd5030000         ldc1  $f3, 0($t0)
