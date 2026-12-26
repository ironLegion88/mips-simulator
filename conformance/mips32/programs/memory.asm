# Loads and stores of every size, and the first and last words of each segment.
        .data
bytes:  .byte -128, 0x7f, -1, 0x01, 0x55, 0x66, 0x77, -120
room:   .space 24
        .text
        .globl main
main:   la    $s0, bytes
        lb    $a0, 0($s0)
        jal   show
        lbu   $a0, 0($s0)
        jal   show
        lh    $a0, 2($s0)
        jal   show
        lh    $a0, 6($s0)
        jal   show
        lhu   $a0, 6($s0)
        jal   show
        lw    $a0, 4($s0)
        jal   show
        lw    $zero, 4($s0)        # reads memory and drops the value
        move  $a0, $zero
        jal   show
        li    $s1, 0x11223344
        sw    $s1, 8($s0)
        sh    $s1, 12($s0)         # the low half only
        sb    $s1, 15($s0)         # the low byte only
        lw    $a0, 8($s0)
        jal   show
        lw    $a0, 12($s0)
        jal   show
        lwc1  $f2, 4($s0)
        swc1  $f2, 16($s0)
        lw    $a0, 16($s0)
        jal   show
        ldc1  $f4, 0($s0)          # the low word goes to the even register
        sdc1  $f4, 24($s0)
        mfc1  $a0, $f4
        jal   show
        lw    $a0, 28($s0)
        jal   show

        la    $s2, ends            # each address is read, written and read again
        li    $s3, 10
next:   lw    $s4, 0($s2)
        lw    $a0, 0($s4)          # never written: 0
        jal   show
        sw    $s1, 0($s4)
        lw    $a0, 0($s4)
        jal   show
        addiu $s2, $s2, 4
        addiu $s3, $s3, -1
        bnez  $s3, next
        li    $v0, 10
        syscall

show:                           # prints $a0 and a line feed
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra
        .data
ends:   .word 0x10000000, 0x103ffffc, 0x10040000, 0x7fc00000, 0x7fffeffc, 0x7ffffffc
        .word 0x90000000, 0x903ffffc, 0xffff0000, 0xffff000c
