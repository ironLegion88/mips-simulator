# Hello, strings: prints a greeting, a multi-line banner made of several
# .ascii pieces, and a name spelled out with print_char.

        .eqv    PRINT_STRING 4
        .eqv    PRINT_CHAR   11
        .eqv    EXIT         10

        .data
greeting:   .asciiz "Hello, MIPS world!\n"
banner:     .ascii  "Computer Organization\n"
            .ascii  "---------------------\n"
            .asciiz "Lab 1: strings and characters\n"
name:       .asciiz "MARS"
newline:    .byte   10
bang:       .byte   33              # '!'

        .globl  main
        .text
main:
        li      $v0, PRINT_STRING
        la      $a0, greeting
        syscall

        li      $v0, PRINT_STRING   # the three pieces print as one string
        la      $a0, banner
        syscall

        # "Hi, MARS!" built from single characters and a string
        li      $v0, PRINT_CHAR
        li      $a0, 72             # 'H'
        syscall
        li      $a0, 105            # 'i'
        syscall
        li      $a0, 44             # ','
        syscall
        li      $a0, 32             # ' '
        syscall
        li      $v0, PRINT_STRING
        la      $a0, name
        syscall
        li      $v0, PRINT_CHAR
        lb      $a0, bang
        syscall
        lb      $a0, newline
        syscall

        # spell the name vertically, one character per line
        la      $t0, name
spell:
        lb      $t1, 0($t0)
        beqz    $t1, done
        move    $a0, $t1
        li      $v0, PRINT_CHAR
        syscall
        lb      $a0, newline
        syscall
        addi    $t0, $t0, 1
        b       spell

done:
        li      $v0, PRINT_STRING
        la      $a0, greeting       # say it once more, without the newline
        addi    $a0, $a0, 7         # skip "Hello, "
        syscall
        li      $v0, EXIT
        syscall
