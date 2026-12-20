# Palindrome check over a table of strings stored as an array of string
# addresses. The checking procedure is written above main.

        .globl  main

        .data
w1:     .asciiz "racecar"
w2:     .asciiz "level"
w3:     .asciiz "mips"
w4:     .asciiz "a"
w5:     .asciiz "abccba"
w6:     .asciiz "abcda"
        .align  2
words:  .word   w1, w2, w3, w4, w5, w6
nwords: .word   6
yes:    .asciiz " is a palindrome\n"
no:     .asciiz " is not a palindrome\n"
total:  .asciiz "palindromes found: "

        .text
# is_pal: $a0 = address of a string; returns $v0 = 1 if it reads the same
# backwards, 0 otherwise
is_pal:
        move    $t0, $a0            # left pointer
        move    $t1, $a0
find_end:
        lb      $t2, 0($t1)
        beqz    $t2, found_end
        addi    $t1, $t1, 1
        b       find_end
found_end:
        addi    $t1, $t1, -1        # right pointer: last character
compare:
        bgeu    $t0, $t1, pal_yes   # pointers met or crossed
        lb      $t2, 0($t0)
        lb      $t3, 0($t1)
        bne     $t2, $t3, pal_no
        addi    $t0, $t0, 1
        addi    $t1, $t1, -1
        b       compare
pal_yes:
        li      $v0, 1
        jr      $ra
pal_no:
        li      $v0, 0
        jr      $ra

main:
        li      $s0, 0              # index
        li      $s1, 0              # palindromes found
        lw      $s2, nwords
loop:
        sll     $t0, $s0, 2
        lw      $s3, words($t0)     # address of the current word
        move    $a0, $s3
        li      $v0, 4
        syscall
        move    $a0, $s3
        jal     is_pal
        beqz    $v0, print_no
        addi    $s1, $s1, 1
        la      $a0, yes
        b       print_msg
print_no:
        la      $a0, no
print_msg:
        li      $v0, 4
        syscall
        addi    $s0, $s0, 1
        blt     $s0, $s2, loop

        la      $a0, total
        syscall
        li      $v0, 1
        move    $a0, $s1
        syscall
        li      $v0, 10
        syscall
