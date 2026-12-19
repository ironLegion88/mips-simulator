# Greatest common divisor (Euclid's algorithm) and least common multiple of
# pairs of positive integers read from the user, until the user answers n.

        .globl  main

        .data
prompt_a: .asciiz "Enter first number: "
prompt_b: .asciiz "Enter second number: "

        .text
main:
        li      $v0, 4
        la      $a0, prompt_a
        syscall
        li      $v0, 5              # read_int
        syscall
        sw      $v0, num_a
        li      $v0, 4
        la      $a0, prompt_b
        syscall
        li      $v0, 5
        syscall
        sw      $v0, num_b

        lw      $a0, num_a
        lw      $a1, num_b
        jal     gcd
        move    $s0, $v0
        li      $v0, 4
        la      $a0, s_gcd
        syscall
        li      $v0, 1
        move    $a0, $s0
        syscall

        lw      $t0, num_a          # lcm = (a / gcd) * b
        div     $t0, $s0
        mflo    $t0
        lw      $t1, num_b
        mul     $t0, $t0, $t1
        li      $v0, 4
        la      $a0, s_lcm
        syscall
        li      $v0, 1
        move    $a0, $t0
        syscall

        li      $v0, 4
        la      $a0, again
        syscall
        li      $v0, 12             # read_char
        syscall
        sb      $v0, answer
        li      $v0, 11
        li      $a0, 10
        syscall
        lb      $t0, answer
        beq     $t0, 121, main      # 'y' asks again
        li      $v0, 4
        la      $a0, bye
        syscall
        li      $v0, 10
        syscall

        .data
num_a:  .word   0
num_b:  .word   0
answer: .byte   0
s_gcd:  .asciiz "gcd = "
s_lcm:  .asciiz ", lcm = "
again:  .asciiz "\nAnother pair (y/n)? "
bye:    .asciiz "Goodbye.\n"

        .text
# gcd: $a0, $a1 positive; returns their greatest common divisor in $v0
gcd:
        beqz    $a1, gcd_done
        rem     $t0, $a0, $a1
        move    $a0, $a1
        move    $a1, $t0
        b       gcd
gcd_done:
        move    $v0, $a0
        jr      $ra
