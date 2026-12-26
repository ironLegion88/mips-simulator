# sbrk: where the heap starts, rounding up to a word, and asking for all that is left.
        .text
        .globl main
main:   li    $a0, 5
        jal   sbrk                  # 0x10040000
        li    $a0, 0
        jal   sbrk                  # 0x10040008
        li    $a0, 1
        jal   sbrk                  # the same, as 0 bytes take no room
        li    $a0, 0x3bfff0
        jal   sbrk                  # leaves the end of the heap at 0x103ffffc
        lw    $a0, -4($s0)          # the last word handed out
        jal   show
        li    $v0, 10
        syscall

sbrk:   move  $s7, $ra
        li    $v0, 9
        syscall
        addu  $s0, $v0, $a0
        move  $a0, $v0
        jal   show
        jr    $s7

show:                           # prints $a0 and a line feed
        li    $v0, 1
        syscall
        li    $a0, 10
        li    $v0, 11
        syscall
        jr    $ra
