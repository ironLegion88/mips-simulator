# Reads a count n and then n integers; prints their sum, minimum, maximum,
# and the average both as quotient and remainder and as a float.

        .globl  main
        .eqv    PRINT_INT   1
        .eqv    PRINT_FLOAT 2
        .eqv    PRINT_STR   4
        .eqv    READ_INT    5

        .data
total:  .word   0
p_n:    .asciiz "How many numbers? "
p_x:    .asciiz "Number: "
s_sum:  .asciiz "\nsum = "
s_min:  .asciiz "\nmin = "
s_max:  .asciiz "\nmax = "
s_avg:  .asciiz "\naverage = "
s_rem:  .asciiz " remainder "
s_flt:  .asciiz "\naverage as float = "

        .text
main:
        li      $v0, PRINT_STR
        la      $a0, p_n
        syscall
        li      $v0, READ_INT
        syscall
        move    $s0, $v0            # n
        li      $s1, 0              # numbers read
        li      $s2, 0x7FFFFFFF     # min so far
        li      $s3, 0x80000000     # max so far
read_loop:
        li      $v0, PRINT_STR
        la      $a0, p_x
        syscall
        li      $v0, READ_INT
        syscall
        lw      $t1, total
        add     $t1, $t1, $v0
        sw      $t1, total
        bge     $v0, $s2, not_min
        move    $s2, $v0
not_min:
        ble     $v0, $s3, not_max
        move    $s3, $v0
not_max:
        addi    $s1, $s1, 1
        blt     $s1, $s0, read_loop

        la      $a0, s_sum
        lw      $a1, total
        jal     print_pair
        la      $a0, s_min
        move    $a1, $s2
        jal     print_pair
        la      $a0, s_max
        move    $a1, $s3
        jal     print_pair

        lw      $t0, total
        div     $t0, $s0
        mflo    $a1
        la      $a0, s_avg
        jal     print_pair
        mfhi    $a1
        la      $a0, s_rem
        jal     print_pair

        mtc1    $t0, $f0            # float average = total / n
        cvt.s.w $f0, $f0
        mtc1    $s0, $f1
        cvt.s.w $f1, $f1
        div.s   $f12, $f0, $f1
        li      $v0, PRINT_STR
        la      $a0, s_flt
        syscall
        li      $v0, PRINT_FLOAT
        syscall
        li      $v0, 10
        syscall

# print_pair: print string $a0 followed by integer $a1
print_pair:
        li      $v0, PRINT_STR
        syscall
        li      $v0, PRINT_INT
        move    $a0, $a1
        syscall
        jr      $ra
