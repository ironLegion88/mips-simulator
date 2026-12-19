# Bit manipulation: logical operations and shifts printed in hex, a population
# count, and one bit pattern compared as a signed and as an unsigned number.

        .globl  main

        .data
hexdig: .ascii  "0123456789ABCDEF"
s_and:  .asciiz "x and y  = 0x"
s_xor:  .asciiz "x xor y  = 0x"
s_not:  .asciiz "not x    = 0x"
s_srl:  .asciiz "-256 srl 4 = 0x"
s_sra:  .asciiz "-256 sra 4 = 0x"
s_low:  .asciiz "lowest set bit of x = 0x"
s_pop:  .asciiz "bits set in x: "
s_lt:   .asciiz "\nsigned:   0xFFFFFFFF < 1\n"
s_ge:   .asciiz "\nsigned:   0xFFFFFFFF >= 1\n"
s_gt:   .asciiz "unsigned: 0xFFFFFFFF > 1"
s_le:   .asciiz "unsigned: 0xFFFFFFFF <= 1"

        .text
# show: print the label at $a0, then $a1 as 8 hex digits, then a newline
show:
        li      $v0, 4
        syscall
        li      $t1, 8              # digits left
show_digit:
        srl     $t2, $a1, 28        # top nibble selects the digit
        lb      $a0, hexdig($t2)
        li      $v0, 11
        syscall
        sll     $a1, $a1, 4
        addi    $t1, $t1, -1
        bnez    $t1, show_digit
        li      $a0, 10
        syscall
        jr      $ra

main:
        li      $s0, 0x12345678     # x
        li      $s1, 0x0F0F00FF     # y
        and     $a1, $s0, $s1
        la      $a0, s_and
        jal     show
        xor     $a1, $s0, $s1
        la      $a0, s_xor
        jal     show
        not     $a1, $s0
        la      $a0, s_not
        jal     show
        li      $s2, -256
        srl     $a1, $s2, 4         # logical: zeros shifted in
        la      $a0, s_srl
        jal     show
        sra     $a1, $s2, 4         # arithmetic: sign bit copied
        la      $a0, s_sra
        jal     show
        neg     $t0, $s0            # x and -x keeps only the lowest 1 bit
        and     $a1, $s0, $t0
        la      $a0, s_low
        jal     show
        li      $s3, 0              # population count of x
        move    $t0, $s0
pop_loop:
        andi    $t1, $t0, 1
        add     $s3, $s3, $t1
        srl     $t0, $t0, 1
        bnez    $t0, pop_loop
        li      $v0, 4
        la      $a0, s_pop
        syscall
        li      $v0, 1
        move    $a0, $s3
        syscall
        li      $t0, -1             # bit pattern 0xFFFFFFFF
        li      $t1, 1
        slt     $t2, $t0, $t1
        la      $a0, s_lt
        bnez    $t2, print_signed
        la      $a0, s_ge
print_signed:
        li      $v0, 4
        syscall
        la      $a0, s_gt
        bgtu    $t0, $t1, print_unsigned
        la      $a0, s_le
print_unsigned:
        syscall
        li      $v0, 10
        syscall
