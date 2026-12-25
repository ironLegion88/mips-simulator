# Every branch taken and passed over, jumps, links, and a taken branch to the next instruction.
        .text
helper: li    $a0, 100
        j     show                 # show returns to helper's caller

back:   jr    $t1

        .globl main
main:   li    $s0, -1
        li    $s1, 1
        li    $a0, 0                # each branch that behaves adds its own bit
        beq   $s0, $s0, a1
        addiu $a0, $a0, 1000
a1:     addiu $a0, $a0, 1
        beq   $s0, $s1, bad
        bne   $s0, $s1, a2
        addiu $a0, $a0, 1000
a2:     addiu $a0, $a0, 2
        bne   $s0, $s0, bad
        blez  $zero, a3
        addiu $a0, $a0, 1000
a3:     addiu $a0, $a0, 4
        blez  $s1, bad
        bgtz  $s1, a4
        addiu $a0, $a0, 1000
a4:     addiu $a0, $a0, 8
        bgtz  $zero, bad
        bltz  $s0, a5
        addiu $a0, $a0, 1000
a5:     addiu $a0, $a0, 16
        bltz  $zero, bad
        bgez  $zero, a6
        addiu $a0, $a0, 1000
a6:     addiu $a0, $a0, 32
        bgez  $s0, bad
        beq   $zero, $zero, a7      # taken, to the next instruction
a7:     addiu $a0, $a0, 64
        li    $ra, 5
        bltzal $s1, bad            # not taken: $ra stays 5
        bgezal $s0, bad
        addu  $a0, $a0, $ra
        jal   show
        bltzal $s0, helper          # taken: $ra is the next instruction
        bgezal $s1, helper
        jal   helper
        la    $t0, helper
        jalr  $t0
        la    $t1, back
        jalr  $t1, $t1             # jumps to the old $t1; back returns through the new one
        la    $t0, a8
        li    $ra, 9
        jalr  $zero, $t0           # no link
bad:    li    $a0, -1
        jal   show
a8:     move  $a0, $ra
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
