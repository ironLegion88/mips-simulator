# A 3x4 matrix stored row by row: prints each row sum and the grand total,
# then builds the 4x3 transpose in a separate array and prints it.

        .globl  main
        .eqv    ROWS 3
        .eqv    COLS 4

        .data
matrix: .word    4, -2,  7,  1
        .word    0,  3, -5,  8
        .word    6,  9,  2, -1
title:  .asciiz "Transpose:\n"
        .align  2
trans:  .space  48                  # 4 rows x 3 columns x 4 bytes
s_row:  .asciiz "row sum: "
s_tot:  .asciiz "total: "

        .text
main:
        li      $s0, 0              # grand total
        li      $t0, 0              # r
row_loop:
        li      $t1, 0              # c
        li      $t2, 0              # row sum
col_loop:
        mul     $t3, $t0, COLS      # offset of matrix[r][c]
        add     $t3, $t3, $t1
        sll     $t3, $t3, 2
        lw      $t4, matrix($t3)
        add     $t2, $t2, $t4
        mul     $t5, $t1, ROWS      # offset of trans[c][r]
        add     $t5, $t5, $t0
        sll     $t5, $t5, 2
        sw      $t4, trans($t5)
        addi    $t1, $t1, 1
        blt     $t1, COLS, col_loop
        add     $s0, $s0, $t2
        li      $v0, 4
        la      $a0, s_row
        syscall
        li      $v0, 1
        move    $a0, $t2
        syscall
        li      $v0, 11
        li      $a0, 10
        syscall
        addi    $t0, $t0, 1
        blt     $t0, ROWS, row_loop

        li      $v0, 4
        la      $a0, s_tot
        syscall
        li      $v0, 1
        move    $a0, $s0
        syscall
        li      $v0, 11
        li      $a0, 10
        syscall

        li      $v0, 4
        la      $a0, title
        syscall
        li      $t0, 0              # offset into trans
        li      $t1, 0              # column counter within a row
print_loop:
        lw      $a0, trans($t0)
        li      $v0, 1
        syscall
        li      $v0, 11
        li      $a0, 9              # tab between columns
        addi    $t1, $t1, 1
        blt     $t1, ROWS, sep
        li      $a0, 10             # newline after the last column
        li      $t1, 0
sep:
        syscall
        addi    $t0, $t0, 4
        blt     $t0, 48, print_loop
        li      $v0, 10
        syscall
