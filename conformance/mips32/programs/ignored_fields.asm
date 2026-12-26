#! mars: cannot put these words into a program
# Fields that should be zero and are not: the machine ignores them.
        .text
        .globl main
main:   li    $s0, 5
        li    $s1, 9
        nop   #= 0x02112060         add   $a0, $s0, $s1   with shamt = 1
        jal   show
        nop   #= 0x3e240007         lui   $a0, 7          with rs = 17
        jal   show
        nop   #= 0x02302100         sll   $a0, $s0, 4     with rs = 17
        jal   show
        nop   #= 0x0211085a         div   $s0, $s1        with rd = 1, shamt = 1
        nop   #= 0x02312050         mfhi  $a0             with rs = 17, rt = 17, shamt = 1
        jal   show
        nop   #= 0x40046007         mfc0  $a0, $12        with sel = 7
        jal   show
        nop   #= 0x4490100f         mtc1  $s0, $f2        with low bits set
        mfc1  $a0, $f2
        jal   show
        li    $a0, 3
        nop   #= 0x1e110001         bgtz  $s0, +1         with rt = 17
        li    $a0, -1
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
