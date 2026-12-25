#! text_base: 0x80000000
# Syscalls that raise an exception: bad addresses, and heap requests that cannot be met.
        .text
        .globl main
main:   lui   $s0, 0x103f
        ori   $s0, $s0, 0xfffe      # the last two bytes of the data segment
        li    $t0, 65
        sb    $t0, 0($s0)
        sb    $t0, 1($s0)
        move  $a0, $s0
        li    $v0, 4
        syscall                     # 4: prints AA before it runs into the end
        li    $a0, 0
        li    $v0, 4
        syscall
        move  $a0, $s0
        li    $a1, 0
        li    $v0, 13
        syscall                     # 4: a file name that does not end
        li    $a0, 1
        move  $a1, $s0
        li    $a2, 4
        li    $v0, 15
        syscall                     # 4: write prints nothing
        move  $a0, $s0
        li    $a1, 6
        li    $v0, 8
        syscall                     # 5: read_string stores two characters
        lbu   $a0, 1($s0)
        li    $v0, 1
        syscall                     # the second one
        li    $a0, -4
        li    $v0, 9
        syscall                     # 8: a negative amount
        lui   $a0, 0x3c
        li    $v0, 9
        syscall                     # 8: one word too many
        li    $a0, 0
        li    $v0, 9
        syscall                     # the heap has not moved
        move  $a0, $v0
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
