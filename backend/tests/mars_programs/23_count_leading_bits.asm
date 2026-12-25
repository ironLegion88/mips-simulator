# Count leading bits: clz and clo on a table of words, including 0, -1 and
# single bits, then a word's highest set bit found with clz.

        .eqv    PRINT_INT    1
        .eqv    PRINT_STRING 4
        .eqv    PRINT_CHAR   11
        .eqv    EXIT         10

        .data
values:     .word   0, -1, 1, 0x80000000, 0x00010000, 0xFFF0FFFF, 0x7FFFFFFF, 12345
count:      .word   8
heading:    .asciiz "value clz clo\n"
highest:    .asciiz "highest set bit of 12345: "

        .globl  main
        .text
main:
        li      $v0, PRINT_STRING
        la      $a0, heading
        syscall

        la      $s0, values
        lw      $s1, count
loop:
        beqz    $s1, done
        lw      $s2, 0($s0)

        move    $a0, $s2            # value
        li      $v0, PRINT_INT
        syscall
        li      $a0, ' '
        li      $v0, PRINT_CHAR
        syscall

        clz     $a0, $s2            # leading zeros
        li      $v0, PRINT_INT
        syscall
        li      $a0, ' '
        li      $v0, PRINT_CHAR
        syscall

        clo     $a0, $s2            # leading ones
        li      $v0, PRINT_INT
        syscall
        li      $a0, '\n'
        li      $v0, PRINT_CHAR
        syscall

        addiu   $s0, $s0, 4
        addiu   $s1, $s1, -1
        j       loop

done:
        clo     $zero, $s2          # writes to $zero are dropped
        li      $v0, PRINT_STRING
        la      $a0, highest
        syscall
        li      $t0, 12345
        clz     $t1, $t0
        li      $t2, 31
        subu    $a0, $t2, $t1       # 31 - clz is the index of the highest 1
        li      $v0, PRINT_INT
        syscall
        li      $a0, '\n'
        li      $v0, PRINT_CHAR
        syscall
        move    $a0, $zero
        li      $v0, PRINT_INT
        syscall

        li      $v0, EXIT
        syscall
