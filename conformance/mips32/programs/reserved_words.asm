#! text_base: 0x80000000
#! mars: cannot put a word it does not know into a program
# Words that are no instruction of this machine: exception 10 for each.
        .text
        .globl main
main:   li    $t1, 77
        nop   #= 0x00294842         rotr $t1, $t1, 1
        nop   #= 0x01494846         rotrv $t1, $t1, $t2
        nop   #= 0x45020001         bc1fl
        nop   #= 0x45030001         bc1tl
        nop   #= 0x45050001         bc1t 1
        nop   #= 0x46041132         c.eq.s 1, $f2, $f4
        nop   #= 0x00494842         srl with rs = 2
        nop   #= 0x01494886         srlv with shamt = 2
        nop   #= 0x46041072         c.eq.s with fd = 1
        nop   #= 0x42000058         eret with another bit set
        nop   #= 0x0000003f         no such funct
        nop   #= 0xfc000000         no such opcode
        nop   #= 0x46a00000         no such FP format
        nop   #= 0x04020000         no such branch
        nop   #= 0x42800000         no such COP0 operation
        move  $a0, $t1
        li    $v0, 1
        syscall                     # still 77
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
