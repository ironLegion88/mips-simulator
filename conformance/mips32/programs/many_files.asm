#! mars: crashes when the table is full
# Opening files until the table is full: descriptors 3 to 31, then -1. A closed one is used again.
        .data
name:   .asciiz "A"
        .text
        .globl main
main:   li    $s0, 31
        li    $a1, 1
next:   la    $a0, name
        li    $v0, 13
        syscall
        move  $a0, $v0
        jal   show
        lb    $t0, name
        addiu $t0, $t0, 1
        sb    $t0, name
        addiu $s0, $s0, -1
        bnez  $s0, next
        li    $a0, 17
        li    $v0, 16
        syscall
        la    $a0, name
        li    $v0, 13
        syscall
        move  $a0, $v0
        jal   show
        li    $v0, 10
        syscall

show:                           # prints $a0 and a line feed
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra
