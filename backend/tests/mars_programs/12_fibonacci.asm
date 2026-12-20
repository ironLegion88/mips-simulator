# Recursive Fibonacci: prints fib(0) through fib(14) on one line. Each call
# saves $ra, $s0 and its argument on the stack around two nested calls.

        .globl  main

        .data
title:  .asciiz "Fibonacci: "
comma:  .asciiz ", "
s_last: .asciiz "\nfib(14) = "

        .text
main:
        li      $v0, 4
        la      $a0, title
        syscall
        li      $s0, 0              # n
fib_loop:
        move    $a0, $s0
        jal     fib
        move    $s1, $v0
        li      $v0, 1
        move    $a0, $s1
        syscall
        bge     $s0, 14, fib_end
        li      $v0, 4
        la      $a0, comma
        syscall
        addi    $s0, $s0, 1
        b       fib_loop
fib_end:
        li      $v0, 4
        la      $a0, s_last
        syscall
        li      $v0, 1
        move    $a0, $s1
        syscall
        li      $v0, 11
        li      $a0, 10
        syscall
        li      $v0, 10
        syscall

# fib: $a0 = n, returns fib(n) in $v0
fib:
        ble     $a0, 1, fib_base
        addi    $sp, $sp, -12
        sw      $ra, 8($sp)
        sw      $s0, 4($sp)
        sw      $a0, 0($sp)
        addi    $a0, $a0, -1
        jal     fib                 # fib(n-1)
        move    $s0, $v0
        lw      $a0, 0($sp)
        addi    $a0, $a0, -2
        jal     fib                 # fib(n-2)
        add     $v0, $s0, $v0
        lw      $a0, 0($sp)
        lw      $s0, 4($sp)
        lw      $ra, 8($sp)
        addi    $sp, $sp, 12
        jr      $ra
fib_base:
        move    $v0, $a0            # fib(0) = 0, fib(1) = 1
        jr      $ra
