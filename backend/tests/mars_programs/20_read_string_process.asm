# Reads a line of text and then a single character. Reports the number of
# words and capitals, how often the character occurs, and the line with that
# character replaced by '*'.

        .globl  main

        .data
buffer: .space  100
target: .byte   0
p_line: .asciiz "Enter a line: "
p_char: .asciiz "Enter a character: "
s_word: .asciiz "\nwords: "
s_cap:  .asciiz "\ncapitals: "
s_hits: .asciiz "\nmatches: "
s_new:  .asciiz "\nresult: "

        .text
main:
        li      $v0, 4
        la      $a0, p_line
        syscall
        li      $v0, 8              # read_string, at most 99 characters
        la      $a0, buffer
        li      $a1, 100
        syscall
        li      $v0, 4
        la      $a0, p_char
        syscall
        li      $v0, 12             # read_char
        syscall
        sb      $v0, target

        lb      $s0, target
        li      $s1, 0              # matches
        li      $s2, 0              # words
        li      $s3, 0              # capitals
        li      $s4, 0              # 1 while inside a word
        li      $t5, ' '
        li      $t6, '*'
        li      $t0, 0              # index
scan:
        lb      $t1, buffer($t0)
        beqz    $t1, done
        beq     $t1, 10, done       # newline ends the line
        bleu    $t1, $t5, gap       # space (or control character)
        bnez    $s4, letters
        addi    $s2, $s2, 1         # first character of a new word
        li      $s4, 1
        b       letters
gap:
        li      $s4, 0
letters:
        addi    $t2, $t1, -65       # capital if (c - 'A') < 26 unsigned
        bltu    $t2, 26, capital
        b       match
capital:
        addi    $s3, $s3, 1
match:
        bne     $t1, $s0, next
        addi    $s1, $s1, 1
        sb      $t6, buffer($t0)
next:
        addi    $t0, $t0, 1
        b       scan

done:
        la      $a0, s_word
        move    $a1, $s2
        jal     print_pair
        la      $a0, s_cap
        move    $a1, $s3
        jal     print_pair
        la      $a0, s_hits
        move    $a1, $s1
        jal     print_pair
        li      $v0, 4
        la      $a0, s_new
        syscall
        la      $a0, buffer
        syscall
        li      $v0, 10
        syscall

# print_pair: print string $a0 followed by integer $a1
print_pair:
        li      $v0, 4
        syscall
        li      $v0, 1
        move    $a0, $a1
        syscall
        jr      $ra
