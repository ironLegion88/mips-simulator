# Linear search in an unsorted array and binary search in a sorted one.
# Every key in the keys table is looked up both ways (-1 means not found).

        .globl  main

        .data
unsorted: .word 42, 17, 8, 99, 23, 4, 16, 15
sorted:   .word 2, 5, 8, 12, 16, 23, 38, 56, 72, 91
keys:     .word 23, 8, 50, 91, 2, 42
nkeys:    .word 6
s_key:    .asciiz "key "
s_lin:    .asciiz ": linear -> "
s_bin:    .asciiz ", binary -> "

        .text
main:
        li      $s0, 0              # key index
        lw      $s1, nkeys
key_loop:
        sll     $t0, $s0, 2
        lw      $s2, keys($t0)      # current key
        la      $a0, s_key
        move    $a1, $s2
        jal     print_pair
        move    $a0, $s2
        jal     linear
        la      $a0, s_lin
        move    $a1, $v0
        jal     print_pair
        move    $a0, $s2
        jal     binary
        la      $a0, s_bin
        move    $a1, $v0
        jal     print_pair
        li      $v0, 11
        li      $a0, 10             # newline
        syscall
        addi    $s0, $s0, 1
        blt     $s0, $s1, key_loop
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

# linear: return the index of $a0 in unsorted (8 words), or -1
linear:
        li      $v0, 0              # index
lin_loop:
        sll     $t1, $v0, 2
        lw      $t2, unsorted($t1)
        beq     $t2, $a0, lin_done
        addi    $v0, $v0, 1
        blt     $v0, 8, lin_loop
        li      $v0, -1
lin_done:
        jr      $ra

# binary: return the index of $a0 in sorted (10 words), or -1
binary:
        li      $v0, -1             # assume not found
        li      $t0, 0              # low
        li      $t1, 9              # high
bin_loop:
        bgt     $t0, $t1, bin_done
        add     $t2, $t0, $t1
        sra     $t2, $t2, 1         # mid = (low + high) / 2
        sll     $t3, $t2, 2
        lw      $t4, sorted($t3)
        beq     $t4, $a0, bin_hit
        blt     $t4, $a0, go_right
        addi    $t1, $t2, -1        # key is in the left half
        b       bin_loop
go_right:
        addi    $t0, $t2, 1         # key is in the right half
        b       bin_loop
bin_hit:
        move    $v0, $t2
bin_done:
        jr      $ra
