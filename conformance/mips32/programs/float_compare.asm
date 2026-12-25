# Comparisons and the branches on their result. A comparison with NaN is false.
        .data
        .align 3
oned:   .double 1.0
twod:   .double 2.0
zerod:  .double 0.0
minusd: .double -0.0
nand:   .word 0, 0x7ff80000
ones:   .float 1.0
twos:   .float 2.0
zeros:  .float 0.0
minuss: .float -0.0
nans:   .word 0x7fc00000
        .text
        .globl main
main:
        l.s   $f2, ones
        l.s   $f4, ones
        jal   alls
        l.s   $f2, ones
        l.s   $f4, twos
        jal   alls
        l.s   $f2, twos
        l.s   $f4, ones
        jal   alls
        l.s   $f2, nans
        l.s   $f4, ones
        jal   alls
        l.s   $f2, zeros
        l.s   $f4, minuss
        jal   alls
        l.d   $f2, oned
        l.d   $f4, oned
        jal   alld
        l.d   $f2, oned
        l.d   $f4, twod
        jal   alld
        l.d   $f2, twod
        l.d   $f4, oned
        jal   alld
        l.d   $f2, nand
        l.d   $f4, oned
        jal   alld
        l.d   $f2, zerod
        l.d   $f4, minusd
        jal   alld
        li    $v0, 10
        syscall

alls:   move  $s7, $ra             # one digit per comparison: eq, lt, le
        li    $a0, 0
        c.eq.s $f2, $f4
        bc1f  s0
        addiu $a0, $a0, 100
s0:     bc1t  s0t
        addiu $a0, $a0, 200
s0t:
        c.lt.s $f2, $f4
        bc1f  s1
        addiu $a0, $a0, 10
s1:     bc1t  s1t
        addiu $a0, $a0, 20
s1t:
        c.le.s $f2, $f4
        bc1f  s2
        addiu $a0, $a0, 1
s2:     bc1t  s2t
        addiu $a0, $a0, 2
s2t:
        jal   show
        jr    $s7

alld:   move  $s7, $ra             # one digit per comparison: eq, lt, le
        li    $a0, 0
        c.eq.d $f2, $f4
        bc1f  d0
        addiu $a0, $a0, 100
d0:     bc1t  d0t
        addiu $a0, $a0, 200
d0t:
        c.lt.d $f2, $f4
        bc1f  d1
        addiu $a0, $a0, 10
d1:     bc1t  d1t
        addiu $a0, $a0, 20
d1t:
        c.le.d $f2, $f4
        bc1f  d2
        addiu $a0, $a0, 1
d2:     bc1t  d2t
        addiu $a0, $a0, 2
d2t:
        jal   show
        jr    $s7

show:                           # prints $a0 and a line feed
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra
