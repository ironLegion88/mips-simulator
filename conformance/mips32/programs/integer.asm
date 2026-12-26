# Integer arithmetic, logic, shifts and comparisons.
        .text
        .globl main
main:   li    $s0, 0x80000001
        li    $s1, 33              # a shift amount: only the low 5 bits count
        li    $s2, 0x0ff0f00f
        add   $a0, $s0, $s1
        jal   show
        addu  $a0, $s0, $s0        # wraps to 2
        jal   show
        addi  $a0, $s1, -40
        jal   show
        addiu $a0, $s0, -2         # wraps to the largest integer
        jal   show
        sub   $a0, $s1, $s2
        jal   show
        subu  $a0, $zero, $s0
        jal   show
        and   $a0, $s0, $s2
        jal   show
        andi  $a0, $s0, 0xffff     # the immediate is not sign-extended
        jal   show
        or    $a0, $s0, $s2
        jal   show
        ori   $a0, $s0, 0x8000
        jal   show
        xor   $a0, $s0, $s2
        jal   show
        xori  $a0, $s2, 0xffff
        jal   show
        nor   $a0, $s0, $s2
        jal   show
        lui   $a0, 0x8000
        jal   show
        sll   $a0, $s0, 4
        jal   show
        srl   $a0, $s0, 4
        jal   show
        sra   $a0, $s0, 4
        jal   show
        sllv  $a0, $s0, $s1
        jal   show
        srlv  $a0, $s0, $s1
        jal   show
        srav  $a0, $s0, $s1
        jal   show
        slt   $a0, $s0, $zero
        jal   show
        sltu  $a0, $s0, $zero
        jal   show
        slti  $a0, $s0, -1
        jal   show
        sltiu $a0, $s0, -1         # sign-extended, then compared as unsigned
        jal   show
        clz   $a0, $s2
        jal   show
        clz   $a0, $zero
        jal   show
        clo   $a0, $s0
        jal   show
        addu  $zero, $s0, $s0      # $zero stays 0
        move  $a0, $zero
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
