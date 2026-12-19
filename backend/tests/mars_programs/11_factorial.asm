# Factorial of n = 0..12 computed two ways: an iterative loop and a
# recursive procedure that keeps n and $ra on the stack.

        .globl  main

        .data
s_fact: .asciiz "! = "
s_rec:  .asciiz "  (recursive: "
s_end:  .asciiz ")\n"

        .text
# fact_iter: $a0 = n, returns n! in $v0
fact_iter:
        li      $v0, 1
fi_loop:
        blez    $a0, fi_done
        mul     $v0, $v0, $a0
        addi    $a0, $a0, -1
        b       fi_loop
fi_done:
        jr      $ra

# fact_rec: $a0 = n, returns n! in $v0
fact_rec:
        addi    $sp, $sp, -8
        sw      $ra, 4($sp)
        sw      $a0, 0($sp)
        bgt     $a0, 1, fr_recurse
        li      $v0, 1              # 0! = 1! = 1
        b       fr_return
fr_recurse:
        addi    $a0, $a0, -1
        jal     fact_rec            # (n-1)!
        lw      $a0, 0($sp)
        mul     $v0, $v0, $a0       # n * (n-1)!
fr_return:
        lw      $ra, 4($sp)
        addi    $sp, $sp, 8
        jr      $ra

main:
        li      $s0, 0              # n
loop:
        move    $a0, $s0
        jal     fact_iter
        move    $s1, $v0
        move    $a0, $s0
        jal     fact_rec
        move    $s2, $v0

        li      $v0, 1
        move    $a0, $s0
        syscall
        li      $v0, 4
        la      $a0, s_fact
        syscall
        li      $v0, 1
        move    $a0, $s1
        syscall
        li      $v0, 4
        la      $a0, s_rec
        syscall
        li      $v0, 1
        move    $a0, $s2
        syscall
        li      $v0, 4
        la      $a0, s_end
        syscall

        addi    $s0, $s0, 1
        ble     $s0, 12, loop
        li      $v0, 10
        syscall
