# Sums over a range of integers: 1..n with a counting loop, the even
# numbers up to n, the closed form n(n+1)/2 as a check, and a countdown.

        .globl  main

        .data
limit:  .word   100
total:  .word   0
evens:  .word   0
msg1:   .asciiz "Sum 1.."
msg2:   .asciiz " = "
msg3:   .asciiz "\nSum of evens = "
msg4:   .asciiz "\nn(n+1)/2 = "
msg5:   .asciiz "\nSum 10 down to 1 = "

        .text
main:
        lw      $t0, limit          # n
        li      $t1, 1              # i
        li      $t2, 0              # running sum
sum_loop:
        bgt     $t1, $t0, sum_done
        add     $t2, $t2, $t1
        addi    $t1, $t1, 1
        b       sum_loop
sum_done:
        sw      $t2, total

        li      $t1, 2              # even numbers 2, 4, ..., n
        li      $t3, 0
even_loop:
        add     $t3, $t3, $t1
        addi    $t1, $t1, 2
        ble     $t1, $t0, even_loop
        sw      $t3, evens

        li      $v0, 4
        la      $a0, msg1
        syscall
        li      $v0, 1
        lw      $a0, limit
        syscall
        li      $v0, 4
        la      $a0, msg2
        syscall
        li      $v0, 1
        lw      $a0, total
        syscall
        li      $v0, 4
        la      $a0, msg3
        syscall
        li      $v0, 1
        lw      $a0, evens
        syscall

        lw      $t0, limit          # closed form
        addi    $t1, $t0, 1
        mul     $t1, $t0, $t1
        sra     $t1, $t1, 1
        li      $v0, 4
        la      $a0, msg4
        syscall
        li      $v0, 1
        move    $a0, $t1
        syscall

        li      $t1, 10             # countdown 10, 9, ..., 1
        li      $t2, 0
down:
        add     $t2, $t2, $t1
        addi    $t1, $t1, -1
        bge     $t1, 1, down
        li      $v0, 4
        la      $a0, msg5
        syscall
        li      $v0, 1
        move    $a0, $t2
        syscall

        li      $v0, 10
        syscall
