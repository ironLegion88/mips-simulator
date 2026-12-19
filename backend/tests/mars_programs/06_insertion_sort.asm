# Insertion sort on an array of signed halfwords, printed as a
# comma-separated list.

        .globl  main
        .eqv    N 9

        .data
vals:   .half   300, -25, 1200, 7, -300, 45, 45, 0, 999
title:  .asciiz "Sorted halfwords: "

        .text
main:
        li      $t0, 1              # i = 1
outer:
        bge     $t0, N, print
        sll     $t1, $t0, 1
        lh      $s0, vals($t1)      # key = vals[i]
        addi    $t2, $t0, -1        # j = i - 1
inner:
        bltz    $t2, place
        sll     $t3, $t2, 1
        lh      $t4, vals($t3)
        ble     $t4, $s0, place
        addi    $t5, $t3, 2
        sh      $t4, vals($t5)      # vals[j+1] = vals[j]
        addi    $t2, $t2, -1
        b       inner
place:
        addi    $t3, $t2, 1
        sll     $t3, $t3, 1
        sh      $s0, vals($t3)      # vals[j+1] = key
        addi    $t0, $t0, 1
        b       outer

print:
        li      $v0, 4
        la      $a0, title
        syscall
        li      $t0, 0
print_loop:
        sll     $t1, $t0, 1
        lh      $a0, vals($t1)
        li      $v0, 1
        syscall
        addi    $t0, $t0, 1
        beq     $t0, N, print_done
        li      $v0, 11
        li      $a0, 44             # ','
        syscall
        li      $a0, 32             # ' '
        syscall
        b       print_loop
print_done:
        li      $v0, 10
        syscall
