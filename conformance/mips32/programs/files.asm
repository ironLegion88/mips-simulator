# The file services: descriptors, flags, reading to the end, appending, and what they refuse.
        .data
name:   .asciiz "notes.txt"
none:   .asciiz "missing.txt"
text:   .ascii "hello, file\n"
buffer: .space 32
        .text
        .globl main
main:   la    $a0, name
        li    $a1, 1
        jal   open                  # 3, the lowest free descriptor
        move  $s0, $v0
        la    $a0, name
        li    $a1, 0
        jal   open                  # -1: the name is already open
        move  $a0, $s0
        la    $a1, text
        li    $a2, 12
        li    $v0, 15
        jal   call                  # 12 bytes written
        move  $a0, $s0
        la    $a1, buffer
        li    $a2, 4
        li    $v0, 14
        jal   call                  # -1: open for writing only
        jal   close
        la    $a0, name
        li    $a1, 9                # append
        jal   open
        move  $a0, $s0
        la    $a1, text
        li    $a2, 5
        li    $v0, 15
        jal   call
        jal   close
        la    $a0, name
        li    $a1, 0
        jal   open
        move  $a0, $s0
        la    $a1, buffer
        li    $a2, 14
        li    $v0, 14
        jal   call                  # 14
        move  $a0, $s0
        li    $v0, 14
        jal   call                  # the 3 that are left
        move  $a0, $s0
        li    $v0, 14
        jal   call                  # 0 at the end
        move  $a0, $s0
        li    $v0, 15
        jal   call                  # -1: open for reading only
        jal   close
        move  $a0, $s0
        li    $v0, 14
        jal   call                  # -1: closed
        la    $a0, none
        li    $a1, 0
        jal   open                  # -1, but the descriptor and the name are taken
        la    $a0, none
        li    $a1, 1
        jal   open                  # -1
        la    $a0, name
        li    $a1, 0
        jal   open                  # 4
        la    $a0, text
        li    $a1, 2
        jal   open                  # -1: no such flags
        li    $a0, 1                # descriptors 1 and 2 are the console
        la    $a1, text
        li    $a2, 12
        li    $v0, 15
        jal   call
        li    $a0, 2
        li    $a2, 0
        li    $v0, 15
        jal   call
        li    $v0, 10
        syscall

open:   li    $v0, 13
call:   syscall
        move  $s6, $v0
        move  $s7, $ra
        move  $a0, $v0
        jal   show
        move  $v0, $s6
        jr    $s7
close:  move  $a0, $s0
        li    $v0, 16
        syscall
        jr    $ra

show:                           # prints $a0 and a line feed
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra
