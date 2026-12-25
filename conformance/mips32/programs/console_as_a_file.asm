#! mars: differs: a negative length crashes it, and it reads piped input through descriptor 0 without regard to lines
# read from descriptor 0 takes a line with its line feed, and leaves what does not fit for the next read.
        .data
buffer: .space 16
        .text
        .globl main
main:   li    $s0, 4
next:   li    $a0, 0
        la    $a1, buffer
        li    $a2, 4
        li    $v0, 14
        syscall                     # abcd, ef and a line feed, then a new line: gh and a line feed
        move  $a0, $v0
        jal   show
        lw    $a0, buffer
        jal   show
        addiu $s0, $s0, -1
        bnez  $s0, next
        li    $s0, 14               # a negative length: -1, from read and from write
again:  li    $a0, 0
        li    $a2, -1
        move  $v0, $s0
        syscall
        move  $a0, $v0
        jal   show
        addiu $s0, $s0, 1
        bne   $s0, 16, again
        li    $v0, 10
        syscall

show:                           # prints $a0 and a line feed
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra
