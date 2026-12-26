#! mars: differs: it has neither Count nor Compare, and reads both as 0
# Count goes up by one as each instruction starts, so mfc0 sees its own tick.
        .text
        .globl main
main:   mfc0  $a0, $9
        jal   show
        mfc0  $s0, $9
        nop
        nop
        mfc0  $a0, $9
        subu  $a0, $a0, $s0
        jal   show
        li    $t0, -2
        mtc0  $t0, $9
        nop                         # Count is 0xffffffff
        mfc0  $a0, $9               # and wraps to 0
        jal   show
        li    $t0, 5
        mtc0  $t0, $11              # Compare holds a value and does nothing with it
        mtc0  $zero, $9
        nop
        nop
        nop
        nop
        nop
        nop
        mfc0  $a0, $11
        jal   show
        mfc0  $a0, $13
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
