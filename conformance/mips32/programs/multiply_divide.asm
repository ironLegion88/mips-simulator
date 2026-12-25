# HI and LO: products, quotients, and the cases that raise no exception.
        .text
        .globl main
main:   li    $s0, -7
        li    $s1, 3
        lui   $s2, 0x8000           # the smallest integer
        li    $s3, -1
        mult  $s0, $s1
        jal   hilo
        multu $s0, $s1
        jal   hilo
        div   $s0, $s1             # the quotient is cut towards zero, the remainder is negative
        jal   hilo
        divu  $s0, $s1
        jal   hilo
        div   $s2, $s3             # does not fit: LO is the smallest integer again, HI is 0
        jal   hilo
        mult  $s2, $s2             # leaves 0x40000000 in HI
        div   $s0, $zero           # changes neither
        jal   hilo
        divu  $s0, $zero
        jal   hilo
        mul   $a0, $s2, $s1        # also writes HI and LO, as mult does
        jal   show
        jal   hilo
        mthi  $s0
        mtlo  $s1
        jal   hilo
        li    $v0, 10
        syscall

hilo:   move  $s7, $ra
        mfhi  $a0
        jal   show
        mflo  $a0
        jal   show
        jr    $s7

show:                           # prints $a0 and a line feed
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra
