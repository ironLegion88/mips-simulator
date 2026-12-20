# Integer arithmetic: add, subtract, multiply, divide (quotient and remainder),
# negate, not, abs, and the 64-bit product of a multiply that overflows.

        .globl  main

        .data
a_val:      .word   47
b_val:      .word   -6
lbl_sum:    .asciiz "a + b     = "
lbl_diff:   .asciiz "a - b     = "
lbl_prod:   .asciiz "a * b     = "
nl:         .asciiz "\n"

        .text
main:
        lw      $s0, a_val          # a = 47
        lw      $s1, b_val          # b = -6

        add     $a1, $s0, $s1
        la      $a0, lbl_sum
        jal     show
        sub     $a1, $s0, $s1
        la      $a0, lbl_diff
        jal     show
        mul     $a1, $s0, $s1
        la      $a0, lbl_prod
        jal     show

        div     $s0, $s1            # LO = quotient, HI = remainder
        mflo    $s2
        mfhi    $s3
        move    $a1, $s2
        la      $a0, lbl_quot
        jal     show
        move    $a1, $s3
        la      $a0, lbl_rem
        jal     show

        neg     $a1, $s1
        la      $a0, lbl_neg
        jal     show
        not     $a1, $s0
        la      $a0, lbl_not
        jal     show
        abs     $a1, $s1
        la      $a0, lbl_abs
        jal     show

        li      $t0, 100000         # 100000 * 50000 does not fit in 32 bits
        li      $t1, 50000
        mult    $t0, $t1
        mfhi    $a1
        la      $a0, lbl_hi
        jal     show
        mflo    $a1
        la      $a0, lbl_lo
        jal     show

        li      $v0, 10
        syscall

        .data
lbl_quot:   .asciiz "a / b     = "
lbl_rem:    .asciiz "a % b     = "
lbl_neg:    .asciiz "-b        = "
lbl_not:    .asciiz "~a        = "
lbl_abs:    .asciiz "|b|       = "
lbl_hi:     .asciiz "HI        = "
lbl_lo:     .asciiz "LO        = "

        .text
# show: print the label at $a0, the integer in $a1, then a newline
show:
        li      $v0, 4
        syscall
        move    $a0, $a1
        li      $v0, 1
        syscall
        li      $v0, 4
        la      $a0, nl
        syscall
        jr      $ra
