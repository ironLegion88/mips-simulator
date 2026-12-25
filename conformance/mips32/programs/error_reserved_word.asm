#! mars: cannot put a word it does not know into a program
# A word that is no instruction, with no handler: exception 10.
        .text
        .globl main
main:   nop   #= 0xfc000000
