# Multiplication table for 1..9 with right-aligned columns three wide.

        .globl  main
        .eqv    PRINT_INT  1
        .eqv    PRINT_STR  4
        .eqv    PRINT_CHAR 11
        .eqv    EXIT       10
        .eqv    SIZE       9

        .data
space:  .byte   32
nl:     .byte   10
corner: .asciiz "  x |"
bar:    .asciiz " |"
rule:   .asciiz "----+---------------------------\n"

        .text
main:
        li      $v0, PRINT_STR      # header row
        la      $a0, corner
        syscall
        li      $s1, 1
head_loop:
        move    $a0, $s1
        jal     pad3
        addi    $s1, $s1, 1
        ble     $s1, SIZE, head_loop
        li      $v0, PRINT_CHAR
        lb      $a0, nl
        syscall
        li      $v0, PRINT_STR
        la      $a0, rule
        syscall

        li      $s0, 1              # row
row_loop:
        move    $a0, $s0
        jal     pad3
        li      $v0, PRINT_STR
        la      $a0, bar
        syscall
        li      $s1, 1              # column
col_loop:
        mul     $a0, $s0, $s1
        jal     pad3
        addi    $s1, $s1, 1
        ble     $s1, SIZE, col_loop
        li      $v0, PRINT_CHAR
        lb      $a0, nl
        syscall
        addi    $s0, $s0, 1
        ble     $s0, SIZE, row_loop

        li      $v0, EXIT
        syscall

# pad3: print $a0 right-aligned in a field three characters wide
pad3:
        move    $t0, $a0
        li      $v0, PRINT_CHAR
        lb      $a0, space
        bge     $t0, 100, pad_num
        bge     $t0, 10, pad_one
        syscall                     # one-digit numbers get two spaces
pad_one:
        syscall
pad_num:
        li      $v0, PRINT_INT
        move    $a0, $t0
        syscall
        jr      $ra
