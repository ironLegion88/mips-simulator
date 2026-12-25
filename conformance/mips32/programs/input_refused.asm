#! mars: differs: it stops the program at the first of these
# Input a service cannot read is refused, and the service waits for another line.
        .data
buffer: .space 8
        .text
        .globl main
main:   li    $v0, 5                # refused: twelve, 1_000, 2147483648, an empty line
        syscall
        move  $a0, $v0
        jal   show
        li    $v0, 6                # refused: 1,5 and nan
        syscall
        mfc1  $a0, $f0
        jal   show
        li    $v0, 7                # refused: 0x10
        syscall
        mfc1  $a0, $f1
        jal   show
        li    $v0, 12               # refused: an empty line; then the first character counts
        syscall
        move  $a0, $v0
        jal   show
        la    $a0, buffer           # any line is a string; characters keep their low 8 bits
        li    $a1, 8
        li    $v0, 8
        syscall
        lw    $a0, buffer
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
