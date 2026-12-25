# Reading integers, floats, doubles, characters and strings.
        .data
        .align 3
buffer: .byte 1:16
        .text
        .globl main
main:   li    $s0, 3
ints:   li    $v0, 5
        syscall
        move  $a0, $v0
        jal   show
        addiu $s0, $s0, -1
        bnez  $s0, ints
        li    $s0, 4
floats: li    $v0, 6
        syscall
        mfc1  $a0, $f0
        jal   show
        addiu $s0, $s0, -1
        bnez  $s0, floats
        li    $v0, 7
        syscall
        mfc1  $a0, $f1
        jal   show
        mfc1  $a0, $f0
        jal   show
        li    $v0, 12
        syscall
        move  $a0, $v0
        jal   show
        li    $a1, 8                # room to spare: the line, a line feed, a zero byte
        jal   string
        li    $a1, 4                # three characters fit, and no line feed
        jal   string
        li    $a1, 1                # only the zero byte
        jal   string
        li    $a1, 0                # nothing
        jal   string
        li    $v0, 10
        syscall

string: la    $a0, buffer           # reads a string and shows the first 8 bytes of the buffer
        li    $v0, 8
        syscall
        move  $s7, $ra
        lw    $a0, buffer
        jal   show
        lw    $a0, buffer+4
        jal   show
        jr    $s7

show:                           # prints $a0 and a line feed
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra
