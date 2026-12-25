#! text_base: 0x80000000
# A fetch that fails stops the machine even when a handler is loaded.
        .text
        .globl main
main:   lui   $t0, 0x1001
        li    $a0, 1
        li    $v0, 1
        syscall
        jr    $t0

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
        nop

handler:                            # prints Cause.ExcCode, the low bits of EPC, and BadVAddr; skips the instruction
        move  $k1, $v0
        mfc0  $a0, $13
        srl   $a0, $a0, 2
        li    $v0, 1
        syscall
        li    $a0, 32
        li    $v0, 11
        syscall
        mfc0  $a0, $14
        andi  $a0, $a0, 0xfff
        li    $v0, 1
        syscall
        li    $a0, 32
        li    $v0, 11
        syscall
        mfc0  $a0, $8
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        mfc0  $k0, $14
        addiu $k0, $k0, 4
        mtc0  $k0, $14
        move  $v0, $k1
        eret
