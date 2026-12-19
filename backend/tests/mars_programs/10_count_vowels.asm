# Reads two lines of text and counts the vowels, consonants and digits in
# each one.

        .globl  main

        .data
vowels: .ascii  "aeiouAEIOU"
buffer: .space  80
prompt: .asciiz "Enter a line: "
s_echo: .asciiz "You typed: "
s_vow:  .asciiz "vowels: "
s_con:  .asciiz ", consonants: "
s_dig:  .asciiz ", digits: "

        .text
main:
        li      $s7, 2              # number of lines to read
line_loop:
        li      $v0, 4
        la      $a0, prompt
        syscall
        li      $v0, 8              # read_string into buffer
        la      $a0, buffer
        li      $a1, 80
        syscall
        li      $v0, 4
        la      $a0, s_echo
        syscall
        la      $a0, buffer         # the buffer keeps the newline
        syscall

        li      $s0, 0              # vowels
        li      $s1, 0              # consonants
        li      $s2, 0              # digits
        li      $t0, 0              # index
scan:
        lb      $t1, buffer($t0)
        beqz    $t1, report
        beq     $t1, 10, report     # stop at the newline
        li      $t2, 0
vloop:
        lb      $t3, vowels($t2)
        beq     $t1, $t3, is_vowel
        addi    $t2, $t2, 1
        blt     $t2, 10, vloop
        ori     $t4, $t1, 0x20      # fold to lower case
        addi    $t4, $t4, -97
        bleu    $t4, 25, is_cons    # 'a'..'z'
        addi    $t4, $t1, -48
        bgeu    $t4, 10, next       # not '0'..'9' either
        addi    $s2, $s2, 1
        b       next
is_vowel:
        addi    $s0, $s0, 1
        b       next
is_cons:
        addi    $s1, $s1, 1
next:
        addi    $t0, $t0, 1
        b       scan

report:
        la      $a0, s_vow
        move    $a1, $s0
        jal     print_count
        la      $a0, s_con
        move    $a1, $s1
        jal     print_count
        la      $a0, s_dig
        move    $a1, $s2
        jal     print_count
        li      $v0, 11
        li      $a0, 10
        syscall
        addi    $s7, $s7, -1
        bnez    $s7, line_loop
        li      $v0, 10
        syscall

# print_count: print string $a0 then integer $a1
print_count:
        li      $v0, 4
        syscall
        li      $v0, 1
        move    $a0, $a1
        syscall
        jr      $ra
