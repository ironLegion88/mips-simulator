#! mars: crashes on the first of these addresses
# Bytes at the very edges of the stack and of the device page.
        .text
        .globl main
main:   li    $s1, 0x5a
        li    $t0, 0x7fbffffd
        sb    $s1, 0($t0)
        lb    $a0, 0($t0)
        jal   show
        li    $t0, 0x7ffffffc
        sb    $s1, 0($t0)
        lb    $a0, 0($t0)
        jal   show
        li    $t0, 0xfffffffe
        sb    $s1, 0($t0)
        lbu   $a0, 0($t0)
        jal   show
        li    $t0, 0x7ffffffd       # inside the top word, but no access may start here
        lb    $a0, 0($t0)

show:                           # prints $a0 and a line feed
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra
