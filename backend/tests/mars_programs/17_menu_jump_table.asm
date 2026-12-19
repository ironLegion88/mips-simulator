# A calculator menu driven by a jump table of code addresses. Choice 0 quits;
# one unsigned compare rejects choices past the table and negative ones too.

        .globl  main
        .eqv    PRINT_INT  1
        .eqv    PRINT_STR  4
        .eqv    READ_INT   5
        .eqv    EXIT       10
        .eqv    CHOICES    5

        .data
menu:   .ascii  "\n1) add  2) subtract  3) multiply  4) divide  0) quit\n"
        .asciiz "choice: "
table:  .word   quit, do_add, do_sub, do_mul, do_div
p_a:    .asciiz "a = "
p_b:    .asciiz "b = "
s_res:  .asciiz "result: "
s_bad:  .asciiz "invalid choice"
s_zero: .asciiz "cannot divide by zero"
s_bye:  .asciiz "bye"

        .text
main:
        li      $v0, PRINT_STR
        la      $a0, menu
        syscall
        li      $v0, READ_INT
        syscall
        bgeu    $v0, CHOICES, bad_choice
        sll     $t0, $v0, 2
        lw      $t1, table($t0)
        jr      $t1
do_add:
        jal     read_two
        add     $s2, $s0, $s1
        b       show
do_sub:
        jal     read_two
        sub     $s2, $s0, $s1
        b       show
do_mul:
        jal     read_two
        mul     $s2, $s0, $s1
        b       show
do_div:
        jal     read_two
        beqz    $s1, div_zero
        div     $s0, $s1
        mflo    $s2
show:
        li      $v0, PRINT_STR
        la      $a0, s_res
        syscall
        li      $v0, PRINT_INT
        move    $a0, $s2
        syscall
        b       main
bad_choice:
        la      $a0, s_bad
        b       message
div_zero:
        la      $a0, s_zero
message:
        li      $v0, PRINT_STR
        syscall
        b       main
quit:
        li      $v0, PRINT_STR
        la      $a0, s_bye
        syscall
        li      $v0, EXIT
        syscall

# read_two: prompt for and read the operands into $s0 and $s1
read_two:
        li      $v0, PRINT_STR
        la      $a0, p_a
        syscall
        li      $v0, READ_INT
        syscall
        move    $s0, $v0
        li      $v0, PRINT_STR
        la      $a0, p_b
        syscall
        li      $v0, READ_INT
        syscall
        move    $s1, $v0
        jr      $ra
