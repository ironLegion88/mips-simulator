# String operations: length, reverse in place, conversion to upper case in
# place, and a count of the digits in the string.

        .globl  main

        .data
phrase: .asciiz "Hello, World 2025!"
s_len:  .asciiz "length: "
s_rev:  .asciiz "\nreversed: "
s_up:   .asciiz "\nupper: "
s_dig:  .asciiz "\ndigits: "

        .text
main:
        li      $t0, 0              # length: count bytes up to the zero
len_loop:
        lb      $t1, phrase($t0)
        beqz    $t1, len_done
        addi    $t0, $t0, 1
        b       len_loop
len_done:
        move    $s0, $t0
        li      $v0, 4
        la      $a0, s_len
        syscall
        li      $v0, 1
        move    $a0, $s0
        syscall

        li      $t0, 0              # i, from the front
        addi    $t1, $s0, -1        # j, from the back
        srl     $t2, $s0, 1         # length / 2 swaps
rev:
        beqz    $t2, rev_done
        lb      $t3, phrase($t0)
        lb      $t4, phrase($t1)
        sb      $t4, phrase($t0)
        sb      $t3, phrase($t1)
        addi    $t0, $t0, 1
        addi    $t1, $t1, -1
        addi    $t2, $t2, -1
        b       rev
rev_done:
        li      $v0, 4
        la      $a0, s_rev
        syscall
        la      $a0, phrase
        syscall

        li      $t0, 0              # upper-case in place, count digits
        li      $s1, 0
        li      $t5, 'a'
up_loop:
        lb      $t1, phrase($t0)
        beqz    $t1, up_done
        addi    $t2, $t1, -48       # digit if (c - '0') < 10 unsigned
        bltu    $t2, 10, is_digit
        sub     $t2, $t1, $t5       # lower case if (c - 'a') <= 25 unsigned
        bgtu    $t2, 25, next_char
        andi    $t1, $t1, 0xDF      # clear bit 5
        sb      $t1, phrase($t0)
        b       next_char
is_digit:
        addi    $s1, $s1, 1
next_char:
        addi    $t0, $t0, 1
        b       up_loop
up_done:
        li      $v0, 4
        la      $a0, s_up
        syscall
        la      $a0, phrase
        syscall
        la      $a0, s_dig
        syscall
        li      $v0, 1
        move    $a0, $s1
        syscall
        li      $v0, 10
        syscall
