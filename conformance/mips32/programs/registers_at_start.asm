# The registers a program starts with, and a start at a global main that is not the first instruction.
        .data
        .align 3
bytes:  .space 8
        .text
        break                       # never reached
        .globl main
main:   move  $s0, $ra
        move  $s1, $v0
        move  $a0, $gp
        jal   show
        move  $a0, $sp
        jal   show
        or    $a0, $s0, $s1         # $ra, $v0, HI, LO, $f0 and $f31 start at 0
        mfhi  $t0
        or    $a0, $a0, $t0
        mflo  $t0
        or    $a0, $a0, $t0
        mfc1  $t0, $f0
        or    $a0, $a0, $t0
        mfc1  $t0, $f31
        or    $a0, $a0, $t0
        lw    $t0, bytes
        or    $a0, $a0, $t0
        jal   show
        mfc0  $a0, $12              # Status
        jal   show
        bc1t  over                  # the FP condition flag starts false
        li    $a0, 1
        jal   show
over:
        li    $v0, 10
        syscall

show:                           # prints $a0 and a line feed
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra
