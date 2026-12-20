# Nested procedure calls: main -> sum_max -> max3 -> max2. Each non-leaf
# procedure saves $ra and the registers it uses on the stack; main checks
# afterwards that $sp and its own $s0 came back unchanged.

        .globl  main

        .data
triples: .half  3, -8, 5,  12, 40, 7,  -2, -9, -1
s_max:  .asciiz "max3 = "
s_sum:  .asciiz "sum of maxima = "
s_ok:   .asciiz "\nstack balanced, $s0 preserved"

        .text
# max2: leaf procedure, $v0 = larger of $a0 and $a1
max2:
        move    $v0, $a0
        bge     $a0, $a1, max2_done
        move    $v0, $a1
max2_done:
        jr      $ra

# max3: $v0 = largest of $a0, $a1, $a2 (calls max2 twice)
max3:
        addi    $sp, $sp, -8
        sw      $ra, 4($sp)
        sw      $a2, 0($sp)
        jal     max2
        move    $a0, $v0
        lw      $a1, 0($sp)         # the third value
        jal     max2
        lw      $ra, 4($sp)
        addi    $sp, $sp, 8
        jr      $ra

# sum_max: prints max3 of each triple; returns the sum of the maxima
sum_max:
        addi    $sp, $sp, -12
        sw      $ra, 8($sp)
        sw      $s0, 4($sp)
        sw      $s1, 0($sp)
        li      $s0, 0              # byte offset into triples
        li      $s1, 0              # sum of maxima
sm_loop:
        lh      $a0, triples($s0)
        addi    $t0, $s0, 2
        lh      $a1, triples($t0)
        addi    $t0, $s0, 4
        lh      $a2, triples($t0)
        jal     max3
        add     $s1, $s1, $v0
        move    $t1, $v0
        li      $v0, 4
        la      $a0, s_max
        syscall
        li      $v0, 1
        move    $a0, $t1
        syscall
        li      $v0, 11
        li      $a0, 10
        syscall
        addi    $s0, $s0, 6
        blt     $s0, 18, sm_loop
        move    $v0, $s1
        lw      $s1, 0($sp)
        lw      $s0, 4($sp)
        lw      $ra, 8($sp)
        addi    $sp, $sp, 12
        jr      $ra

main:
        move    $s7, $sp            # remember the stack pointer
        li      $s0, 1234           # must survive the call
        jal     sum_max
        move    $t0, $v0
        li      $v0, 4
        la      $a0, s_sum
        syscall
        li      $v0, 1
        move    $a0, $t0
        syscall
        bne     $sp, $s7, finish
        bne     $s0, 1234, finish
        li      $v0, 4
        la      $a0, s_ok
        syscall
finish:
        li      $v0, 10
        syscall
