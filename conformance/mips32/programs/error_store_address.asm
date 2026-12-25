# A store to the text segment with no handler: exception 5.
        .text
        .globl main
main:   la    $t0, main
        sw    $t0, 0($t0)
