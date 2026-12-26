# Running past the last instruction finishes the program.
        .text
        .globl main
main:   li    $a0, 5
        li    $v0, 1
        syscall
