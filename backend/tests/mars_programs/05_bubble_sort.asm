# Bubble sort of a word array in place, printing the array before and after.
# The printing procedure is written above main.

        .globl  main

        .data
nums:   .word   34, 7, 23, 32, 5, 62, -4, 18, 0, 11
n:      .word   10
before: .asciiz "Before: "
after:  .asciiz "After:  "
space:  .asciiz " "
newline: .asciiz "\n"

        .text
# print_array: print the first $a0 words of nums separated by spaces
print_array:
        move    $t0, $a0
        li      $t1, 0              # index
pa_loop:
        bge     $t1, $t0, pa_done
        sll     $t2, $t1, 2
        lw      $a0, nums($t2)
        li      $v0, 1
        syscall
        li      $v0, 4
        la      $a0, space
        syscall
        addi    $t1, $t1, 1
        b       pa_loop
pa_done:
        li      $v0, 4
        la      $a0, newline
        syscall
        jr      $ra

main:
        li      $v0, 4
        la      $a0, before
        syscall
        lw      $a0, n
        jal     print_array

        lw      $s0, n
        addi    $s1, $s0, -1        # number of passes
        li      $t0, 0              # pass
outer:
        bge     $t0, $s1, sorted
        li      $t1, 0              # j
        sub     $t2, $s1, $t0       # compare up to this j
inner:
        bge     $t1, $t2, next_pass
        sll     $t3, $t1, 2         # offset of nums[j]
        addi    $t6, $t3, 4         # offset of nums[j+1]
        lw      $t4, nums($t3)
        lw      $t5, nums($t6)
        ble     $t4, $t5, no_swap
        sw      $t5, nums($t3)
        sw      $t4, nums($t6)
no_swap:
        addi    $t1, $t1, 1
        b       inner
next_pass:
        addi    $t0, $t0, 1
        b       outer

sorted:
        li      $v0, 4
        la      $a0, after
        syscall
        lw      $a0, n
        jal     print_array

        li      $v0, 10
        syscall
