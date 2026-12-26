# Printing integers, characters, strings, floats and doubles, and exit with a code.
        .data
        .align 3
values: .double 0.0, -0.0, 1.0, 0.1, 123456.789, 9999999.0, 10000000.0, 0.001, 0.00099, 1.5e300, 5.0e-324
floats: .float 0.0, -0.0, 1.0, 0.1, 3.1415927, 9999999.0, 10000000.0, 0.001, 0.00099, 1.5e30, 1.0e-45
hello:  .asciiz "a string\twith a tab"
empty:  .asciiz ""
        .text
        .globl main
main:   li    $a0, -2147483648
        jal   show
        la    $a0, hello
        li    $v0, 4
        syscall
        la    $a0, empty
        syscall
        li    $a0, 0x141            # only the low 8 bits: A
        li    $v0, 11
        syscall
        jal   line
        la    $s0, values
        li    $s1, 11
nextd:  l.d   $f12, 0($s0)
        li    $v0, 3
        syscall
        jal   line
        addiu $s0, $s0, 8
        addiu $s1, $s1, -1
        bnez  $s1, nextd
        la    $s0, floats
        li    $s1, 11
nexts:  l.s   $f12, 0($s0)
        li    $v0, 2
        syscall
        jal   line
        addiu $s0, $s0, 4
        addiu $s1, $s1, -1
        bnez  $s1, nexts
        li    $a0, -3
        li    $v0, 17
        syscall

line:   li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra

show:                           # prints $a0 and a line feed
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra
