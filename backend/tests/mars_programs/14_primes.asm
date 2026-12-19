# Sieve of Eratosthenes: prints the primes up to 100, ten per line, then
# how many there are.

        .globl  main

        .data
sieve:  .space  101                 # sieve[i] = 1 once i is known composite
s_cnt:  .asciiz "\nprimes found: "

        .text
main:
        li      $t0, 2              # candidate i
outer:
        mul     $t1, $t0, $t0       # start crossing out at i * i
        bgt     $t1, 100, collect
        lb      $t2, sieve($t0)
        bnez    $t2, next_i         # i is composite: nothing to do
        li      $t3, 1
mark:
        sb      $t3, sieve($t1)
        add     $t1, $t1, $t0
        ble     $t1, 100, mark
next_i:
        addi    $t0, $t0, 1
        b       outer

collect:
        li      $t0, 2
        li      $s0, 0              # primes printed so far
        li      $s1, 10             # primes per line
print_loop:
        lb      $t2, sieve($t0)
        bnez    $t2, skip
        li      $v0, 1
        move    $a0, $t0
        syscall
        addi    $s0, $s0, 1
        div     $s0, $s1
        mfhi    $t5                 # count mod 10
        li      $v0, 11
        li      $a0, 32             # space between numbers
        bnez    $t5, sep
        li      $a0, 10             # newline after every tenth prime
sep:
        syscall
skip:
        addi    $t0, $t0, 1
        ble     $t0, 100, print_loop

        li      $v0, 4
        la      $a0, s_cnt
        syscall
        li      $v0, 1
        move    $a0, $s0
        syscall
        li      $v0, 10
        syscall
