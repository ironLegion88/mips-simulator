# Array statistics: sum, maximum and minimum of a word array, then the
# total and the count of 31-day months from a byte table of month lengths.

        .globl  main

        .data
days:   .byte   31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31
        .align  2
array:  .word   12, -7, 45, 3, 0, 88, -19, 23, 56, 9
count:  .word   10
s_sum:  .asciiz "sum = "
s_max:  .asciiz "\nmax = "
s_min:  .asciiz "\nmin = "
s_days: .asciiz "\ndays in a year = "
s_long: .asciiz "\nmonths with 31 days = "

        .text
main:
        lw      $t9, count          # number of elements
        li      $t0, 0              # byte offset
        li      $t1, 0              # index
        li      $s0, 0              # sum
        lw      $s1, array          # max = array[0]
        lw      $s2, array          # min = array[0]
stat_loop:
        lw      $t2, array($t0)
        add     $s0, $s0, $t2
        ble     $t2, $s1, not_max
        move    $s1, $t2
not_max:
        slt     $t3, $t2, $s2       # t3 = (x < min)
        beqz    $t3, not_min
        move    $s2, $t2
not_min:
        addi    $t0, $t0, 4
        addi    $t1, $t1, 1
        blt     $t1, $t9, stat_loop

        li      $t0, 0              # month index
        li      $t1, 12             # months left
        li      $s3, 0              # total days
        li      $s4, 0              # 31-day months
day_loop:
        lb      $t2, days($t0)
        add     $s3, $s3, $t2
        addi    $t2, $t2, -31
        bnez    $t2, short_month
        addi    $s4, $s4, 1
short_month:
        addi    $t0, $t0, 1
        addi    $t1, $t1, -1
        bnez    $t1, day_loop

        la      $a0, s_sum
        move    $a1, $s0
        jal     print_pair
        la      $a0, s_max
        move    $a1, $s1
        jal     print_pair
        la      $a0, s_min
        move    $a1, $s2
        jal     print_pair
        la      $a0, s_days
        move    $a1, $s3
        jal     print_pair
        la      $a0, s_long
        move    $a1, $s4
        jal     print_pair

        li      $v0, 10
        syscall

# print_pair: print string $a0 followed by integer $a1
print_pair:
        li      $v0, 4
        syscall
        li      $v0, 1
        move    $a0, $a1
        syscall
        jr      $ra
