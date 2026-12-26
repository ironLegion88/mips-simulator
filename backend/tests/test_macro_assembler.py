import pytest
from backend.isa.mips32.assembler import MipsAssembler
from backend.isa.mips32.preprocessor import MipsPreprocessor

def test_macro_preprocessor():
    files = [{
        'filename': 'test.s',
        'content': '''
        %macro add_three(dst, src1, src2, src3)
            add dst, src1, src2
            add dst, dst, src3
        %end_macro
        
        main:
            add_three($t0, $t1, $t2, $t3)
        '''
    }]
    preprocessor = MipsPreprocessor()
    lines = preprocessor.preprocess(files)
    assert not preprocessor.errors
    texts = [l['text'].strip() for l in lines if l['text'].strip()]
    assert texts == ['main:', 'add $t0, $t1, $t2', 'add $t0, $t0, $t3']

def test_macro_assembler():
    assembler = MipsAssembler()
    files = [{
        'filename': 'main.s',
        'content': '''
        %macro push(reg)
            addi $sp, $sp, -4
            sw reg, 0($sp)
        %end_macro
        
        %macro pop(reg)
            lw reg, 0($sp)
            addi $sp, $sp, 4
        %end_macro
        
        main:
            li $t0, 5
            push($t0)
            pop($t1)
        '''
    }]
    res = assembler.assemble(files)
    assert not res['errors']
    assert len(res['machine_code']) == 5 # li expands to 1 (5 fits in 16-bit), push to 2, pop to 2.
    
    # Check that multi file extern/globl resolves fine.
    # main.s calls a function in lib.s
    multi_files = [
        {
            'filename': 'main.s',
            'content': '''
            .extern my_var
            .text
            .globl main
            main:
                la $t0, my_var
                lw $t1, 0($t0)
                jal my_func
            '''
        },
        {
            'filename': 'lib.s',
            'content': '''
            .data
            .globl my_var
            my_var: .word 42
            
            .text
            .globl my_func
            my_func:
                add $v0, $t1, $t1
                jr $ra
            '''
        }
    ]
    res_multi = assembler.assemble(multi_files)
    assert not res_multi['errors']
    assert len(res_multi['data_segment']) == 8 # 42 in a word, padded due to base addresses? wait, base is 0x10010000, 42 is one word, length=4 (wait, hex string is 8 chars).


def test_comments_after_macro_lines_are_not_part_of_them():
    pre = MipsPreprocessor()
    lines = pre.preprocess([{"filename": "main.s", "content": '''
    %macro inc(r)       # adds one to r
        addi r, r, 1
    %end_macro          # inc
    %macro done()
        syscall
    %end_macro
    inc($t0)  # bump (once)
    main: inc($t1)# bump
    inc $t2  # without parentheses
    done     # no arguments
    print("#", $t3)
    '''}])
    assert not pre.errors
    assert [l["text"].strip() for l in lines if l["text"].strip()] == [
        "addi $t0, $t0, 1", "main:", "addi $t1, $t1, 1", "addi $t2, $t2, 1", "syscall", 'print("#", $t3)']


@pytest.mark.parametrize("content, line, message", [
    ("nop\n%macro inc(r)\n addi r, r, 1\n%end_macro\ninc($t0, 5)", 5, "Macro 'inc' expects 1 arguments, got 2"),
    ("nop\n%macro inc(r)\n addi r, r, 1\n", 2, "Unclosed macro definition for 'inc'"),
    ("%macro again()\n again()\n%end_macro\nnop\nagain()", 5, "Maximum macro recursion depth exceeded."),
    ("%macro twice()\n nop\n twice()\n twice()\n%end_macro\ntwice()", 6, "Maximum macro recursion depth exceeded."),
    ("%macro big()\n" + "nop\n" * 1000 + "%end_macro\nnop\n" + "big()\n" * 60, 1054, "The macros of this program expand to more than 50000 lines"),
    ("%macro grow(a)\n grow(a a)\n%end_macro\ngrow($t0)", 4, "The arguments of macro 'grow' grow to more than 100000 characters"),
])
def test_macro_errors_have_their_line_and_file(content, line, message):
    errors = MipsAssembler().assemble([{"filename": "a.s", "content": "nop"}, {"filename": "b.s", "content": content}])["errors"]
    assert (errors[0]["file"], errors[0]["line"], errors[0]["message"]) == ("b.s", line, message)


def test_a_hash_in_a_quoted_macro_argument_is_not_a_comment():
    pre = MipsPreprocessor()
    lines = pre.preprocess([{"filename": "main.s", "content":
                             "%macro put(c)\n li $a0, c\n%end_macro\nput('#')  # a hash"}])
    assert [l["text"].strip() for l in lines if l["text"].strip()] == ["li $a0, '#'"]


# --------------------------------------------------------------------------- .eqv

def eqv_texts(content, filename="main.s"):
    pre = MipsPreprocessor()
    lines = pre.preprocess([{"filename": filename, "content": content}])
    return [l["text"].strip() for l in lines if l["text"].strip()], pre.errors


def test_eqv_substitutes_whole_identifiers_on_later_lines():
    texts, errors = eqv_texts('''
    .eqv SIZE 10
    .eqv A, 5
    .eqv ALIAS A        # one name may refer to another
    .eqv REG $t2
    .eqv ADDR arr+4
    .eqv SIZE 10        # the same value again is allowed
    msg: .asciiz "SIZE"
    li REG, SIZE        # SIZE in a comment stays
    li $t0, ALIAS
    lw $t1, ADDR($t3)
    li $t4, SIZES
    li $t5, 'A'
    ''')
    assert not errors
    assert texts == ['msg: .asciiz "SIZE"', 'li $t2, 10        # SIZE in a comment stays',
                     'li $t0, 5', 'lw $t1, arr+4($t3)', 'li $t4, SIZES', "li $t5, 'A'"]


def test_eqv_names_do_not_carry_into_the_next_file():
    pre = MipsPreprocessor()
    lines = pre.preprocess([{"filename": "a.s", "content": ".eqv N 3\nli $t0, N"},
                            {"filename": "b.s", "content": "li $t1, N"}])
    assert [l["text"] for l in lines if l["text"]] == ["li $t0, 3", "li $t1, N"]


@pytest.mark.parametrize("call, text", [
    (r'text("a\\b")', rb"a\b"), (r'text("a\0b")', b"a\0b"), (r'text("say \"hi\"")', b'say "hi"'),
    ('text("a, b (c)")', b"a, b (c)"), ("text ',', 1", None), ('text("")', b""),
])
def test_macro_arguments_are_put_in_as_written(call, text):
    result = MipsAssembler().assemble("%macro text(s)\n.asciiz s\n%end_macro\n.data\n" + call)
    if text is None:
        assert result["errors"][0]["message"] == "Macro 'text' expects 1 arguments, got 2"
    else:
        assert not result["errors"] and bytes.fromhex(result["data_segment"]) == text + b"\0"


def test_macro_arguments_may_have_the_names_of_parameters():
    lines = MipsPreprocessor().preprocess([{"content": "%macro two(x, y)\nadd $t0, x, y\n%end_macro\ntwo(y, x)"}])
    assert [line["text"] for line in lines] == ["add $t0, y, x"]


@pytest.mark.parametrize("content, line, message", [
    (".eqv X 1\n.eqv X 2", 2, '"X" is already defined'),
    (".eqv Y (Y)", 1, "Cannot substitute Y for itself in .eqv directive"),
    ("nop\n.eqv Z", 2, ".eqv needs a name and a value"),
    (".eqv add 5", 1, "'add' is an instruction, so it cannot be a name in .eqv"),
    (".eqv LI 5", 1, "'LI' is an instruction, so it cannot be a name in .eqv"),
    (".eqv c.eq.s, 5", 1, "'c.eq.s' is an instruction, so it cannot be a name in .eqv"),
    (".eqv a.b 5", 1, "'a.b' cannot be a name in .eqv: use letters, digits and _"),
    (".eqv $r 5", 1, "'$r' cannot be a name in .eqv: use letters, digits and _"),
    (".eqv 5 6", 1, "'5' cannot be a name in .eqv: use letters, digits and _"),
    (".eqv A0 1\n" + "".join(f".eqv A{i} A{i - 1}+A{i - 1}\n" for i in range(1, 31)) + "li $t0, A30", 32,
     "The .eqv names on this line stand for more than 100000 characters"),
    (".eqv P Q\n.eqv Q P\nli $t0, P", 3, "The .eqv names on this line refer to each other without end"),
])
def test_eqv_errors_point_at_their_line(content, line, message):
    errors = MipsAssembler().assemble(content)["errors"]
    assert errors[0]["line"] == line and errors[0]["message"].startswith(message)


def test_eqv_program_assembles_and_runs():
    from backend.isa.mips32.machine import MipsSimulator
    r = MipsAssembler().assemble('''
    .eqv PRINT_INT 1
    .eqv EXIT 10
    .eqv COUNT 3
    .text
    main:
        li $a0, COUNT
        li $v0, PRINT_INT
        syscall
        li $v0, EXIT
        syscall
    ''')
    assert not r["errors"], r["errors"]
    sim = MipsSimulator()
    assert sim.load_program([m["hex"] for m in r["machine_code"]], r["data_segment"])
    state = sim.run()
    assert state["state"] == "finished" and state["output"] == "3"
