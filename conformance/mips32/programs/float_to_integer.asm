#! mars: differs: cvt.w truncates there, NaN gives 0, and a value that does not fit gives the nearest limit
# cvt.w rounds to nearest, ties to even; NaN, infinities and values that do not fit give 0x7fffffff.
        .data
        .align 3
doubles: .double 2.5, 3.5, -2.5, -3.7, 2147483647.4, 2147483647.5, -2147483648.5, -2147483649.0
        .word 0, 0x7ff80000, 0, 0x7ff00000, 0, 0xfff00000
singles: .float 0.5, 1.5, -0.5, -1.7, 2147483520.0, 2147483648.0, -2147483648.0, -1.0e10
        .word 0x7fc00000, 0x7f800000, 0xff800000
        .text
        .globl main
main:   la    $s0, doubles
        li    $s1, 11
nextd:  l.d   $f2, 0($s0)
        cvt.w.d $f4, $f2
        mfc1  $a0, $f4
        jal   show
        addiu $s0, $s0, 8
        addiu $s1, $s1, -1
        bnez  $s1, nextd
        la    $s0, singles
        li    $s1, 11
nexts:  l.s   $f2, 0($s0)
        cvt.w.s $f4, $f2
        mfc1  $a0, $f4
        jal   show
        addiu $s0, $s0, 4
        addiu $s1, $s1, -1
        bnez  $s1, nexts
        li    $v0, 10
        syscall

show:                           # prints $a0 and a line feed
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra
