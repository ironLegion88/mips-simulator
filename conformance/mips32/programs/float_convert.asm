# Conversions between single, double and integer, apart from cvt.w (see float_to_integer).
        .data
        .align 3
exact:  .double 0.1
large:  .double 1.0e300
nand:   .word 0x56789abc, 0x7ff81234
nans:   .word 0x7fc12345
third:  .float 0.33333334
        .text
        .globl main
main:   li    $t0, 16777217          # one more than single precision can hold
        mtc1  $t0, $f2
        cvt.s.w $f12, $f2
        jal   shows
        cvt.d.w $f12, $f2
        jal   showd
        li    $t0, -2147483648
        mtc1  $t0, $f3               # an integer or a single may be in an odd register
        cvt.d.w $f12, $f3
        jal   showd
        l.d   $f2, exact
        cvt.s.d $f12, $f2
        jal   shows
        l.d   $f2, large             # too large for single precision: infinity
        cvt.s.d $f12, $f2
        jal   shows
        l.s   $f2, third
        cvt.d.s $f12, $f2
        jal   showd
        l.d   $f2, nand              # NaN loses its other bits in a conversion
        cvt.s.d $f12, $f2
        jal   shows
        l.s   $f2, nans
        cvt.d.s $f12, $f2
        jal   showd
        neg.s $f12, $f2              # but not in neg, abs and mov
        jal   shows
        abs.s $f12, $f12
        jal   shows
        mov.s $f12, $f2
        jal   shows
        li    $v0, 10
        syscall

shows:  mfc1  $a0, $f12
        j     show
showd:  move  $s7, $ra
        mfc1  $a0, $f13
        jal   show
        mfc1  $a0, $f12
        jal   show
        jr    $s7

show:                           # prints $a0 and a line feed
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra
