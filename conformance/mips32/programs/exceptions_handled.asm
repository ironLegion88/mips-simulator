#! text_base: 0x80000000
# Exceptions with a handler: it runs with Cause, EPC and BadVAddr set, and eret goes on after the instruction.
        .text
        .globl main
main:   lui   $s0, 0x7fff
        ori   $s0, $s0, 0xffff
        li    $s1, 77
        add   $s1, $s0, $s0         # 12: overflow, and $s1 keeps its value
        addi  $s1, $s0, 1
        lui   $s2, 0x8000
        sub   $s1, $s2, $s0
        move  $a0, $s1
        li    $v0, 1
        syscall                     # 77
        lui   $t0, 0x1001
        lw    $s1, 2($t0)           # 4: not a multiple of the size
        lh    $s1, 1($t0)
        lw    $s1, 0($zero)         # 4: no such memory
        lui   $t1, 0x0040
        lw    $s1, 0($t1)           # 4: a text segment
        lui   $t1, 0x1040
        lb    $s1, 0($t1)           # 4: just past the data segment
        lwc1  $f2, 1($t0)
        ldc1  $f2, 4($t0)           # 4: a double needs a multiple of 8
        sw    $s0, 2($t0)           # 5: the same for stores
        sh    $s0, 1($t0)
        sb    $s0, 0($zero)
        lui   $t1, 0x8000
        sw    $s0, 0($t1)
        swc1  $f2, 2($t0)
        sdc1  $f2, 4($t0)
        break                       # 9
        break
        li    $v0, 99
        syscall                     # 8: no such service
        li    $v0, 0
        syscall
        move  $a0, $s1              # still 77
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
