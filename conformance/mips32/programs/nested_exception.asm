#! text_base: 0x80000000
# An exception inside the handler: EPC then holds the handler's own address.
        .text
        .globl main
main:   break
        li    $a0, -1               # never reached: the first EPC is lost
        li    $v0, 1
        syscall
        li    $v0, 10
        syscall

        nop                         # up to 0x80000180, where the handler belongs
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop

handler:
        mfc0  $a0, $14
        andi  $a0, $a0, 0xfff
        li    $v0, 1
        syscall                     # 0, then 408
        li    $a0, 10
        li    $v0, 11
        syscall
        addiu $s0, $s0, 1
        beq   $s0, 2, second
        break                       # Status.EXL is set, and the machine takes it all the same
        mfc0  $a0, $12
        li    $v0, 1
        syscall                     # the one eret cleared EXL
        li    $v0, 10
        syscall
second: mfc0  $a0, $14
        addiu $a0, $a0, 4
        mtc0  $a0, $14
        eret
