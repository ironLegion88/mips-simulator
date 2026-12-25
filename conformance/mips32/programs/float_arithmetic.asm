# Single and double arithmetic, with infinities, NaN, subnormal numbers and rounding.
        .data
        .align 3
xd:     .double -1.5
yd:     .double 0.25
bigd:   .double 1.0e200
tinyd:  .word 1, 0
tenthd: .double 0.1
xs:     .float -1.5
ys:     .float 0.25
bigs:   .float 1.0e30
tinys:  .word 1
tenths: .float 0.1
        .text
        .globl main
main:
        l.s   $f2, xs
        l.s   $f4, ys
        add.s $f12, $f2, $f4
        jal   shows
        sub.s $f12, $f2, $f4
        jal   shows
        mul.s $f12, $f2, $f4
        jal   shows
        div.s $f12, $f2, $f4
        jal   shows
        abs.s $f12, $f2
        jal   shows
        neg.s $f12, $f2
        jal   shows
        mov.s $f12, $f2
        jal   shows
        div.s $f12, $f2, $f0       # by zero: minus infinity
        jal   shows
        div.s $f12, $f0, $f0       # not a number
        jal   shows
        sub.s $f12, $f12, $f2      # and it stays one
        jal   shows
        l.s   $f6, bigs
        mul.s $f12, $f6, $f6       # too large: infinity
        jal   shows
        l.s   $f6, tinys         # the smallest subnormal number is kept
        add.s $f12, $f6, $f0
        jal   shows
        l.s   $f6, tenths
        add.s $f12, $f6, $f6       # rounded to nearest
        add.s $f12, $f12, $f6
        jal   shows
        l.d   $f2, xd
        l.d   $f4, yd
        add.d $f12, $f2, $f4
        jal   showd
        sub.d $f12, $f2, $f4
        jal   showd
        mul.d $f12, $f2, $f4
        jal   showd
        div.d $f12, $f2, $f4
        jal   showd
        abs.d $f12, $f2
        jal   showd
        neg.d $f12, $f2
        jal   showd
        mov.d $f12, $f2
        jal   showd
        div.d $f12, $f2, $f0       # by zero: minus infinity
        jal   showd
        div.d $f12, $f0, $f0       # not a number
        jal   showd
        sub.d $f12, $f12, $f2      # and it stays one
        jal   showd
        l.d   $f6, bigd
        mul.d $f12, $f6, $f6       # too large: infinity
        jal   showd
        l.d   $f6, tinyd         # the smallest subnormal number is kept
        add.d $f12, $f6, $f0
        jal   showd
        l.d   $f6, tenthd
        add.d $f12, $f6, $f6       # rounded to nearest
        add.d $f12, $f12, $f6
        jal   showd
        li    $v0, 10
        syscall

shows:  li    $v0, 2               # prints $f12 and its bits
        syscall
        li    $a0, 32
        li    $v0, 11
        syscall
        mfc1  $a0, $f12
        j     show
showd:  li    $v0, 3
        syscall
        li    $a0, 32
        li    $v0, 11
        syscall
        mfc1  $a0, $f13
        li    $v0, 1
        syscall
        li    $a0, 32
        li    $v0, 11
        syscall
        mfc1  $a0, $f12
        j     show

show:                           # prints $a0 and a line feed
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra
