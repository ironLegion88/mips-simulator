# Reading and writing the Coprocessor 0 registers MARS also has, and eret without an exception.
        .text
        .globl main
main:   li    $t0, -1
        mtc0  $t0, $8               # BadVAddr
        mfc0  $a0, $8
        jal   show
        mtc0  $t0, $13              # Cause
        mfc0  $a0, $13
        jal   show
        mtc0  $t0, $12              # Status: every bit can be written
        mfc0  $a0, $12
        jal   show
        mtc0  $t0, $15              # no such register
        mfc0  $a0, $15
        jal   show
        la    $t0, after
        mtc0  $t0, $14              # EPC
        eret
        li    $a0, 1
        jal   show
after:  mfc0  $a0, $12              # eret cleared Status.EXL
        jal   show
        la    $t0, last
        mtc0  $t0, $14
        eret                        # EXL is already clear: jumps to EPC all the same
        li    $a0, 1
        jal   show
last:
        li    $v0, 10
        syscall

show:                           # prints $a0 and a line feed
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra
