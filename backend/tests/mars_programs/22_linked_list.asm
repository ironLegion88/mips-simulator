# A linked list laid out statically in the data segment: each node holds a
# value, the address of a name string and the address of the next node
# (0 ends the list). Then a table of string addresses is printed backwards.

        .globl  main

        .data
head:   .word   n1
n1:     .word   72, nm1, n2
n2:     .word   -15, nm2, n3
n3:     .word   300, nm3, n4
n4:     .word   8, nm4, 0
nm1:    .asciiz "alpha"
nm2:    .asciiz "beta"
nm3:    .asciiz "gamma"
nm4:    .asciiz "delta"
colon:  .asciiz ": "
s_sum:  .asciiz "nodes: "
s_tot:  .asciiz ", total: "

        .text
main:
        lw      $s0, head           # current node
        li      $s1, 0              # sum of values
        li      $s2, 0              # node count
walk:
        beqz    $s0, walk_done
        lw      $a0, 4($s0)         # name
        li      $v0, 4
        syscall
        la      $a0, colon
        syscall
        lw      $t0, 0($s0)         # value
        add     $s1, $s1, $t0
        addi    $s2, $s2, 1
        move    $a0, $t0
        li      $v0, 1
        syscall
        li      $v0, 11
        li      $a0, 10
        syscall
        lw      $s0, 8($s0)         # follow the next pointer
        b       walk
walk_done:
        li      $v0, 4
        la      $a0, s_sum
        syscall
        li      $v0, 1
        move    $a0, $s2
        syscall
        li      $v0, 4
        la      $a0, s_tot
        syscall
        li      $v0, 1
        move    $a0, $s1
        syscall
        li      $v0, 11
        li      $a0, 10
        syscall

        .data
days:   .word   d0, d1, d2, d3, d4, d5, d6
d0:     .asciiz "Sun"
d1:     .asciiz "Mon"
d2:     .asciiz "Tue"
d3:     .asciiz "Wed"
d4:     .asciiz "Thu"
d5:     .asciiz "Fri"
d6:     .asciiz "Sat"
sep:    .asciiz ", "

        .text
        li      $t0, 6              # print the days from Sat back to Sun
day_loop:
        sll     $t1, $t0, 2
        lw      $a0, days($t1)
        li      $v0, 4
        syscall
        beqz    $t0, days_done
        la      $a0, sep
        syscall
        addi    $t0, $t0, -1
        b       day_loop
days_done:
        li      $v0, 10
        syscall
