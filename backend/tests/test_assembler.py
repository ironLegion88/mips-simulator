# backend/tests/test_assembler.py
import pytest
# Import relative to the project root, assuming pytest runs from there
from backend.isa.mips32.assembler import MipsAssembler

@pytest.fixture
def assembler():
    """Provides a new MipsAssembler instance for each test."""
    return MipsAssembler()

# --- Basic Instruction Tests ---

def test_assemble_addi(assembler):
    code = "addi $t0, $zero, 100"
    result = assembler.assemble(code)
    print(result) # Debugging output
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert len(result["machine_code"]) == 1
    # addi: opcode=8, rs=0, rt=8, imm=100 (0x64) -> 0x20080064
    assert result["machine_code"][0]["hex"] == "0x20080064"

def test_assemble_add(assembler):
    code = "add $s0, $t1, $t2"
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert len(result["machine_code"]) == 1
    # add: opcode=0, rs=9, rt=10, rd=16, shamt=0, funct=0x20 -> 0x012a8020
    assert result["machine_code"][0]["hex"] == "0x012a8020"

def test_assemble_sll(assembler):
    code = "sll $t2, $t1, 4"
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert len(result["machine_code"]) == 1
    # sll: opcode=0, rs=0, rt=9, rd=10, shamt=4, funct=0x00 -> 0x00095100
    assert result["machine_code"][0]["hex"] == "0x00095100"

def test_assemble_mult(assembler):
    code = "mult $t0, $t1"
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert len(result["machine_code"]) == 1
    # mult: opcode=0, rs=8, rt=9, rd=0, shamt=0, funct=0x18 -> 0x01090018
    assert result["machine_code"][0]["hex"] == "0x01090018"

def test_assemble_lb(assembler):
    code = "lb $s0, -4($sp)"
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert len(result["machine_code"]) == 1
    # lb: opcode=0x20, rs=29($sp), rt=16($s0), imm=-4 (0xfffc) -> 0x83b0fffc
    assert result["machine_code"][0]["hex"] == "0x83b0fffc"

def test_assemble_sw(assembler):
    code = "sw $a0, 16($gp)"
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert len(result["machine_code"]) == 1
    # sw: opcode=0x2b, rs=28($gp), rt=4($a0), imm=16 (0x10) -> 0xaf840010
    # --- FIX: Update expected value ---
    assert result["machine_code"][0]["hex"] == "0xaf840010"

def test_assemble_beq(assembler):
    code = """
    loop: beq $t0, $t1, end
          addi $t0, $t0, 1
          j loop
    end:  add $s0, $zero, $zero
    """
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert len(result["machine_code"]) == 4
    # beq: pc=0x400000, target='end'=0x40000c. offset = (0xc - (0+4))/4 = 8/4 = 2
    # opcode=4, rs=8, rt=9, imm=2 -> 0x11090002
    assert result["machine_code"][0]["hex"] == "0x11090002"
    # addi: 0x21080001
    assert result["machine_code"][1]["hex"] == "0x21080001"
    # j loop: pc=0x400008, target='loop'=0x400000. addr_part = (0x400000 >> 2) = 0x100000
    # opcode=2 -> 0x08100000
    assert result["machine_code"][2]["hex"] == "0x08100000"
    # add: 0x00008020
    assert result["machine_code"][3]["hex"] == "0x00008020"


def test_assemble_bgez(assembler):
    code = "loop: bgez $a0, loop"
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert len(result["machine_code"]) == 1
    # bgez: pc=0x400000, target='loop'=0x400000. offset = (0x0 - (0+4))/4 = -1 (0xffff)
    # opcode=1, rs=4($a0), rt(variant)=1, imm=0xffff -> 0x0481ffff
    assert result["machine_code"][0]["hex"] == "0x0481ffff"

def test_assemble_j(assembler):
    code = """
    start: j end
           addiu $t0, $t0, 1 # Some instruction
    end:   addiu $t1, $t1, 1
    """
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert len(result["machine_code"]) == 3
    # j: pc=0x400000, target='end'=0x400008. addr_part = (0x400008 >> 2) = 0x100002
    # opcode=2 -> 0x08100002
    assert result["machine_code"][0]["hex"] == "0x08100002"

def test_assemble_jalr_default_rd(assembler):
    code = "jalr $t1" # rd defaults to $ra
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert len(result["machine_code"]) == 1
    # jalr: opcode=0, rs=9, rt=0, rd=31, shamt=0, funct=9 -> 0x0120f809
    assert result["machine_code"][0]["hex"] == "0x0120f809"

def test_assemble_jalr_explicit_rd(assembler):
    code = "jalr $t0, $t1" # rd=$t0 (8)
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert len(result["machine_code"]) == 1
    # jalr: opcode=0, rs=9, rt=0, rd=8, shamt=0, funct=9 -> 0x01204009
    assert result["machine_code"][0]["hex"] == "0x01204009"

# --- Pseudo-Instruction Tests ---

def test_assemble_li(assembler):
     code = "li $t0, 65537" # Requires lui/ori expansion (0x10001)
     result = assembler.assemble(code)
     assert not result["errors"], f"Expected no errors, got: {result['errors']}"
     assert len(result["machine_code"]) == 2
     # Expected:
     # lui $at, 1      (0x3c010001)
     # ori $t0, $at, 1 (0x34280001)
     assert result["machine_code"][0]["hex"] == "0x3c010001"
     assert result["machine_code"][1]["hex"] == "0x34280001"

def test_assemble_li_small_immediate(assembler):
     code = "li $t0, 100" # Should use addiu
     result = assembler.assemble(code)
     assert not result["errors"], f"Expected no errors, got: {result['errors']}"
     assert len(result["machine_code"]) == 1
     # Expected: addiu $t0, $zero, 100 (0x24080064)
     assert result["machine_code"][0]["hex"] == "0x24080064"

def test_assemble_la(assembler):
    code = """
    .data
    myvar: .word 5
    .text
    la $t1, myvar
    """
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    # Always lui + ori, as in MARS, even though the low half of 0x10010000 is zero
    assert [m["hex"] for m in result["machine_code"]] == ["0x3c011001", "0x34290000"]

def test_assemble_la_nonzero_lower(assembler):
    code = """
    .data
           .space 4 # Force next address to 0x10010004
    myvar: .word 5
    .text
    la $t1, myvar
    """
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert len(result["machine_code"]) == 2 # Requires lui/ori
    # Expected:
    # lui $at, 0x1001 (0x3c011001)
    # ori $t1, $at, 4 (0x34290004)
    assert result["machine_code"][0]["hex"] == "0x3c011001"
    assert result["machine_code"][1]["hex"] == "0x34290004"


def test_assemble_nop(assembler):
    code = "nop"
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert len(result["machine_code"]) == 1
    # nop -> sll $zero, $zero, 0 -> 0x00000000
    assert result["machine_code"][0]["hex"] == "0x00000000"


def test_assemble_branch_pseudo(assembler):
    code = """
    start: blt $t0, $t1, target # 0x00, 0x04
           bgt $t0, $t1, target # 0x08, 0x0c
           ble $t0, $t1, target # 0x10, 0x14
           bge $t0, $t1, target # 0x18, 0x1c
    target: nop                 # 0x20
    """
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert len(result["machine_code"]) == (2 * 4) + 1 # 9 instructions total

    # --- FIX: Update expected branch codes based on correct offsets ---
    # blt $t0, $t1, target -> slt $at, $t0, $t1; bne $at, $zero, target
    # Inst Addr=0x04, PC+4=0x08, Target=0x20. Offset = (0x20 - 0x08) / 4 = 0x18 / 4 = 6
    assert result["machine_code"][0]["hex"] == "0x0109082a" # slt $at, $t0, $t1 (@ 0x00)
    assert result["machine_code"][1]["hex"] == "0x14200006" # bne $at, $zero, offset=6 (@ 0x04)

    # bgt $t0, $t1, target -> slt $at, $t1, $t0; bne $at, $zero, target
    # Inst Addr=0x0c, PC+4=0x10, Target=0x20. Offset = (0x20 - 0x10) / 4 = 0x10 / 4 = 4
    assert result["machine_code"][2]["hex"] == "0x0128082a" # slt $at, $t1, $t0 (@ 0x08)
    assert result["machine_code"][3]["hex"] == "0x14200004" # bne $at, $zero, offset=4 (@ 0x0c)

    # ble $t0, $t1, target -> slt $at, $t1, $t0; beq $at, $zero, target
    # Inst Addr=0x14, PC+4=0x18, Target=0x20. Offset = (0x20 - 0x18) / 4 = 0x8 / 4 = 2
    assert result["machine_code"][4]["hex"] == "0x0128082a" # slt $at, $t1, $t0 (@ 0x10)
    assert result["machine_code"][5]["hex"] == "0x10200002" # beq $at, $zero, offset=2 (@ 0x14)

    # bge $t0, $t1, target -> slt $at, $t0, $t1; beq $at, $zero, target
    # Inst Addr=0x1c, PC+4=0x20, Target=0x20. Offset = (0x20 - 0x20) / 4 = 0 / 4 = 0
    assert result["machine_code"][6]["hex"] == "0x0109082a" # slt $at, $t0, $t1 (@ 0x18)
    assert result["machine_code"][7]["hex"] == "0x10200000" # beq $at, $zero, offset=0 (@ 0x1c)

    # nop (@ 0x20)
    assert result["machine_code"][8]["hex"] == "0x00000000"


# --- Directive Tests ---

def test_assemble_data_directives(assembler):
    code = """
    .data
    valB: .byte 10, -2, 0xa # Multiple byte values
    valH: .half 0x100, -1   # Half words
    valA: .asciiz "Hi!"     # Null-terminated string
    valS: .ascii "OK"       # Non-null-terminated
    .align 2                # Align to 4-byte boundary
    valW: .word 0xdeadbeef   # Word
    bigS: .space 5          # Reserve 5 bytes
    cont: .word 0x12345678
    """
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert not result["machine_code"] # No instructions generated

    # Expected data segment content (little-endian), with .half and .word aligned as in MARS:
    # valB: byte 10=0a, byte -2=fe, byte 0xa=0a (offsets 0-2)
    # valH: aligned to 2 -> 1 byte of padding, then half 0x100=00 01, half -1=ff ff (offsets 4-7)
    # valA: asciiz "Hi!" = 48 69 21 00 (offsets 8-11)
    # valS: ascii "OK" = 4f 4b (offsets 12-13)
    # align 2: 2 bytes of padding (14 -> 16)
    # valW: word 0xdeadbeef = ef be ad de (offsets 16-19)
    # bigS: space 5 = 00 00 00 00 00 (offsets 20-24)
    # cont: aligned to 4 -> 3 bytes of padding, then word 0x12345678 = 78 56 34 12 (offsets 28-31)
    expected_data_hex = (
        "0afe0a" + "00" + "0001ffff" + "48692100" + "4f4b" + "0000"
        + "efbeadde" + "0000000000" + "000000" + "78563412"
    )
    assert result["data_segment"] == expected_data_hex
    assert assembler.symbol_table["valH"] == 0x10010004
    assert assembler.symbol_table["cont"] == 0x1001001C


# --- Error Condition Tests ---

def test_invalid_register(assembler):
    code = "addi $t10, $zero, 1" # $t10 is invalid
    result = assembler.assemble(code)
    assert len(result["errors"]) >= 1 # Expect at least one error
    # Check if the specific error message is present
    assert any("Invalid register name: '$t10'" in e["message"] for e in result["errors"])


def test_undefined_label_branch(assembler):
    code = "beq $zero, $zero, missing_label"
    result = assembler.assemble(code)
    assert len(result["errors"]) >= 1
    assert any("Undefined label: 'missing_label'" in e["message"] for e in result["errors"])


def test_operand_count_error(assembler):
    code = "add $t0, $t1" # Missing one operand
    result = assembler.assemble(code)
    assert len(result["errors"]) >= 1
    assert any("Incorrect operand count for 'add'" in e["message"] for e in result["errors"])


def test_immediate_out_of_range(assembler):
    code = "slti $t0, $zero, 32768" # Max signed 16-bit is 32767; addi would expand through $at
    result = assembler.assemble(code)
    assert len(result["errors"]) >= 1
    assert any("out of range for 16-bit signed" in e["message"] for e in result["errors"])


def test_branch_too_far(assembler):
    # Test the assembler's ability to detect when a branch target is out of range.
    # NOTE: Directly creating a huge gap in .text with instructions is cumbersome.
    # This test now verifies the error reported when .space is misused in .text,
    # which prevents the branch offset calculation in this specific invalid code.
    # Testing the offset calculation itself might require a more direct unit test
    # on the _encode_i_type function if desired.

    # This code is INVALID because .space is used outside .data
    code_fail = "beq $zero, $zero, target\n" + ".space 0x40000\n" + "target: nop"
    result_fail = assembler.assemble(code_fail)

    assert len(result_fail["errors"]) >= 1, "Expected at least one error"

    # --- FIX: Assert the CORRECT error message for this input ---
    expected_msg_part = "Directive '.space' only allowed in .data segment"
    assert any(expected_msg_part in e["message"] for e in result_fail["errors"]), \
           f"Expected error containing '{expected_msg_part}', got errors: {result_fail['errors']}"
    # --- END FIX ---

    # You could add a separate test case that *is* valid but has a large offset,
    # though generating 32k+ nops is impractical. Example structure (won't run well):
    # large_nop_count = 32768 # Aim for offset just out of range
    # code_valid_far = "beq $zero, $zero, target\n"
    # code_valid_far += "nop\n" * large_nop_count
    # code_valid_far += "target: nop"
    # result_valid_far = assembler.assemble(code_valid_far)
    # assert len(result_valid_far["errors"]) >= 1
    # assert any("Branch target 'target' (...) too far" in e["message"] for e in result_valid_far["errors"])


def test_duplicate_label(assembler):
    code = """
    label1: nop
    label1: addi $t0, $t0, 1
    """
    result = assembler.assemble(code)
    assert len(result["errors"]) >= 1
    assert any("Duplicate label definition: label1" in e["message"] for e in result["errors"])

# --- Sections ---

def test_reentering_text_continues_its_address_counter(assembler):
    code = """.text
main: li $t0, 1
      j done
.data
x:    .word 5
.text
done: li $v0, 10
      syscall
"""
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert assembler.symbol_table["main"] == 0x00400000
    assert assembler.symbol_table["done"] == 0x00400008
    assert assembler.symbol_table["x"] == 0x10010000
    # j done -> opcode 2, target 0x00400008 >> 2
    assert result["machine_code"][1]["hex"] == "0x08100002"
    # Every instruction keeps its own address -> source line entry
    assert result["address_map"] == {
        0x00400000: 2, 0x00400004: 3, 0x00400008: 7, 0x0040000C: 8,
    }


def test_errors_and_addresses_of_several_files_name_the_file(assembler):
    a = {"filename": "a.s", "content": ".text\nmain:\n    bogus $t0\n    jal f\n"}
    b = {"filename": "b.s", "content": ".text\nf:\n    bogus $t0\n    li $t0\n"}
    result = assembler.assemble([a, b])
    assert [(e["file"], e["line"], e["message"]) for e in result["errors"]] == [
        ("a.s", 3, "Unknown instruction: 'bogus'"), ("b.s", 3, "Unknown instruction: 'bogus'"),
        ("b.s", 4, "Invalid operands for pseudo-instruction 'li'")]

    a["content"], b["content"] = ".text\nmain:\n    nop\n    jal f\n", ".text\nf:\n    la $t0, main\n    jr $ra\n"
    result = assembler.assemble([a, b])
    assert not result["errors"]
    places = [(result["file_map"][address], line) for address, line in result["address_map"].items()]
    assert places == [("a.s", 3), ("a.s", 4), ("b.s", 3), ("b.s", 3), ("b.s", 4)]

    b["content"] = "f:\n    sll $t0, $t0, 40\n"        # found only when the word is encoded
    assert [(e["file"], e["line"]) for e in assembler.assemble([a, b])["errors"]] == [("b.s", 2)]


def test_every_file_starts_in_text(assembler):
    a = {"filename": "a.s", "content": ".text\nmain:\n    jal f\n.data\nx: .word 1\n"}
    b = {"filename": "b.s", "content": "f:  la $a0, y\n    jr $ra\n.data\ny: .word 2\n"}
    result = assembler.assemble([a, b])
    assert not result["errors"], result["errors"]
    assert assembler.symbol_table == {"main": 0x00400000, "x": 0x10010000, "f": 0x00400004, "y": 0x10010004}
    assert result["data_segment"] == "0100000002000000"

    b["content"] = "y: .word 2\n"
    assert [(e["file"], e["message"]) for e in assembler.assemble([a, b])["errors"]] == [
        ("b.s", "Directive '.word' only allowed in .data segment")]


def test_a_program_given_as_text_has_no_file_names(assembler):
    assert "file_map" not in assembler.assemble("main: nop")
    assert assembler.assemble("nop\nbogus $t0")["errors"] == [
        {"line": 2, "message": "Unknown instruction: 'bogus'", "text": "bogus $t0"}]
    assert assembler.assemble(".eqv A")["errors"] == [
        {"line": 1, "message": ".eqv needs a name and a value, as in '.eqv SIZE 10'", "text": ".eqv A"}]


def test_reentering_data_continues_its_address_counter(assembler):
    code = """.data
a: .word 1
.text
nop
.data
b: .word 2
"""
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert assembler.symbol_table["a"] == 0x10010000
    assert assembler.symbol_table["b"] == 0x10010004
    assert result["data_segment"] == "0100000002000000"


# --- Data alignment ---

def test_word_after_string_is_aligned_to_4(assembler):
    code = """.data
s: .asciiz "hi"
n: .word 5
"""
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert assembler.symbol_table["n"] == 0x10010004
    # "hi\0", one byte of padding, then the word
    assert result["data_segment"] == "68690000" + "05000000"


def test_half_after_byte_is_aligned_to_2(assembler):
    code = """.data
b: .byte 1
h: .half 0x0302
"""
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert assembler.symbol_table["h"] == 0x10010002
    assert result["data_segment"] == "01000203"


def test_labels_at_the_unaligned_address_move_with_the_alignment(assembler):
    code = """.data
s:  .asciiz "ab"
w:
    .word 7
t:  .byte 1
al: .align 3
d:  .word 9
"""
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    symbols = assembler.symbol_table
    assert symbols["s"] == 0x10010000
    assert symbols["w"] == 0x10010004     # label on its own line moves to the aligned .word
    assert symbols["t"] == 0x10010008
    assert symbols["al"] == 0x10010010    # label on .align moves to the aligned address
    assert symbols["d"] == 0x10010010
    assert result["data_segment"] == (
        "61620000" + "07000000" + "01" + "00" * 7 + "09000000"
    )


def test_align_0_turns_off_automatic_alignment_until_next_data(assembler):
    code = """.data
.align 0
b: .byte 1
w: .word 2
.data
c: .byte 3
v: .word 4
"""
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert assembler.symbol_table["w"] == 0x10010001
    assert assembler.symbol_table["c"] == 0x10010005
    assert assembler.symbol_table["v"] == 0x10010008


# --- String directives ---

def test_asciiz_with_comma_separated_strings_terminates_each(assembler):
    code = """.data
s: .asciiz "ab", "cd"
t: .byte 7
"""
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert bytes.fromhex(result["data_segment"]) == b"ab\0cd\0\x07"
    assert assembler.symbol_table["t"] == 0x10010006


def test_ascii_with_comma_separated_strings(assembler):
    code = """.data
s: .ascii "ab", "c,d" ,"e"
"""
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert bytes.fromhex(result["data_segment"]) == b"abc,de"


def test_hash_inside_a_string_does_not_start_a_comment(assembler):
    code = r""".data
s: .asciiz "a#b"            # a real comment
q: .asciiz "say \"#1\"", "#"
"""
    result = assembler.assemble(code)
    assert not result["errors"], f"Expected no errors, got: {result['errors']}"
    assert bytes.fromhex(result["data_segment"]) == b'a#b\0say "#1"\0#\0'


def test_string_list_rejects_an_unquoted_item(assembler):
    result = assembler.assemble('.data\ns: .asciiz "ab", cd\n')
    assert any("string" in e["message"] for e in result["errors"]), result["errors"]


def test_entry_point_is_a_global_main(assembler):
    result = assembler.assemble(".text\n.globl main\nhelper: jr $ra\nmain: jal helper\nli $v0, 10\nsyscall\n")
    assert not result["errors"], result["errors"]
    assert result["entry_point"] == 0x00400004


@pytest.mark.parametrize("code", [
    "helper: jr $ra\nmain: li $v0, 10\nsyscall\n",                          # main is not global
    ".globl main\nli $v0, 10\nsyscall\n",                                   # no main label
    ".globl main\n.data\nmain: .word 1\n.text\nli $v0, 10\nsyscall\n",       # main is data
])
def test_entry_point_is_none_unless_main_is_a_global_instruction_label(assembler, code):
    result = assembler.assemble(code)
    assert not result["errors"], result["errors"]
    assert result["entry_point"] is None


# What MARS 4.5 prints for `li $a0, N` and `lw $a0, x` with `x: .word N`
MARS_NUMBERS = [("010", 8), ("0010", 8), ("+010", 8), ("-010", -8), ("017777777777", 0x7FFFFFFF), ("08", 8), ("0778", 778),
                ("00", 0), ("-0", 0), ("0X1f", 31), ("-0x10", -16), ("0x010", 16), ("+4", 4)]


@pytest.mark.parametrize("text, value", MARS_NUMBERS)
def test_numbers_are_read_as_mars_reads_them(assembler, text, value):
    source = "li $a0, {0}\naddi $a0, $a0, 1\nlw $a0, x+4\n.data\nx: .word {0}, 5:3"
    result, expected = assembler.assemble(source.format(text)), MipsAssembler().assemble(source.format(value))
    assert not result["errors"] and result["machine_code"] == expected["machine_code"]
    assert result["data_segment"] == expected["data_segment"] == (value & 0xFFFFFFFF).to_bytes(4, "little").hex() + 3 * "05000000"


@pytest.mark.parametrize("text", ["0b11", "0o17", "1_000", "-08", "+09", "0x", "0x1_0", "--5", "5 5", "\u0665"])
def test_what_mars_does_not_read_as_a_number_is_an_error(assembler, text):
    for line in (f"li $a0, {text}", f"addi $a0, $a0, {text}", f".data\n.word {text}", f".data\n.byte {text}"):
        assert errors_of(assembler, line), line


def test_leading_zeros_in_offsets_and_counts(assembler):
    given = ".data\na: .word 1:010\nb: .float 010, 08\n.text\nmain: lw $t0, 010($sp)\nlw $t0, a+010\nsll $t0, $t0, 010\nmfc0 $t0, 014"
    plain = ".data\na: .word 1:8\nb: .float 10, 8\n.text\nmain: lw $t0, 8($sp)\nlw $t0, a+8\nsll $t0, $t0, 8\nmfc0 $t0, 12"
    assert assembler.assemble(given) == MipsAssembler().assemble(plain)
    assert errors_of(assembler, ".data\n.float 1_0") == ["Invalid value for .float: '1_0'"]


@pytest.mark.parametrize("line, address", [      # where MARS 4.5 puts b
    (".space 0x10", 0x10010011), (".space 010", 0x10010009), (".space 0", 0x10010001), (".space +4", 0x10010005),
    (".space 'a'", 0x10010062), (".align 0x2", 0x10010004), (".align 0x0", 0x10010001), (".align 3", 0x10010008),
])
def test_space_and_align_take_any_number(assembler, line, address):
    result = assembler.assemble(f".data\na: .byte 1\n{line}\nb: .byte 7")
    assert not result["errors"] and assembler.symbol_table["b"] == address
    assert bytes.fromhex(result["data_segment"]) == b"\1".ljust(address - 0x10010000, b"\0") + b"\7"


@pytest.mark.parametrize("line, message", [
    (".space -4", "Invalid size for .space: -4"), (".space n", "Invalid size for .space: n"),
    (".space", ".space expects one argument (size in bytes)"),
    (".space 4, 5", ".space expects one argument (size in bytes)"),
    (".align -1", "Invalid alignment value for .align: -1 (must be 0-14)"),
])
def test_space_and_align_refuse_other_operands(assembler, line, message):
    assert errors_of(assembler, f".data\na: .byte 1\n{line}\nb: .byte 7") == [message]


@pytest.mark.parametrize("lines", [".space 4128764\nb: .word 7", ".space 4128767\nb: .byte 7", ".word 0:1032191\nb: .word 7", ".byte 1\n.data 0x103ffffc\nb: .word 7"])
def test_static_data_may_fill_the_data_segment(assembler, lines):
    result = assembler.assemble(f".data\na: {lines}")
    assert not result["errors"] and len(result["data_segment"]) == 2 * (0x10400000 - 0x10010000)


@pytest.mark.parametrize("lines, directive", [       # MARS 4.5 refuses the .word lines too
    (".space 4128768\nb: .word 7", ".word"), (".space 4128764\n.asciiz \"abcd\"\nb: .byte 1", ".asciiz"),
    (".space 20000000\nb: .byte 7", ".space"), (".byte 0:99999999999999999999\nb: .byte 7", ".byte"),
])
def test_static_data_past_the_data_segment_is_an_error(assembler, lines, directive):
    assert errors_of(assembler, f".data\na: {lines}") == [f"This {directive} goes past the end of the data segment (0x103fffff)"]


def test_data_continues_at_the_address_given(assembler):
    # MARS 4.5 stores the same words at the same addresses
    result = assembler.assemble(""".data 0x10010100
v: .word 9
.text
main: la $a0, v
.data 0x10010000
u: .word 4
.data 0x10010104
z: .half 5
.data
w: .byte 6
.data 0x10010101
b: .byte 7
""")
    assert not result["errors"], result["errors"]
    assert {n: a - 0x10010000 for n, a in assembler.symbol_table.items() if n != "main"} == {
        "v": 0x100, "u": 0, "z": 0x104, "w": 0x106, "b": 0x101}
    data = bytes.fromhex(result["data_segment"])
    assert data == b"\4".ljust(0x100, b"\0") + bytes([9, 7, 0, 0, 5, 0, 6])


def test_text_can_only_continue_where_it_is(assembler):
    result = assembler.assemble(".text 0x00400000\nmain: nop\n.data\nx: .word 1\n.text 0x00400004\nnop")
    assert not result["errors"] and len(result["machine_code"]) == 2
    assert errors_of(assembler, ".text\nmain: nop\n.text 0x00400040\nnop") == [
        ".text cannot continue at 0x00400040: instructions are kept in one piece, and the next one is at 0x00400004"]


@pytest.mark.parametrize("line, message", [
    (".data 0x10000000", ".data cannot continue at 0x10000000: static data lies between 0x10010000 and 0x103fffff"),
    (".data 0x10400000", ".data cannot continue at 0x10400000: static data lies between 0x10010000 and 0x103fffff"),
    (".data -4", ".data cannot continue at 0xfffffffc: static data lies between 0x10010000 and 0x103fffff"),
    (".data here", ".data takes nothing or one address, not 'here'"),
    (".data 0x10010000, 4", ".data takes nothing or one address, not '0x10010000, 4'"),
])
def test_addresses_that_data_cannot_have(assembler, line, message):
    assert errors_of(assembler, f"{line}\nx: .word 1\n.text\nmain: nop") == [message]


def test_character_literals_are_immediates_and_data(assembler):
    code = r"""
    .data
    chars: .byte 'A', '\n', ','
    word:  .word 'z'
    .text
    li   $t0, 'a'
    li   $t1, ','
    addi $t2, $zero, '\''
    ori  $t3, $zero, '#'   # a quoted hash is not a comment
    """
    result = assembler.assemble(code)
    assert not result["errors"], result["errors"]
    assert [m["hex"] for m in result["machine_code"]] == [
        "0x24080061", "0x2409002c", "0x200a0027", "0x340b0023"]
    assert result["data_segment"] == "410a2c00" + "7a000000"


@pytest.mark.parametrize("literal", ["'ab'", "''", "'\\q'"])
def test_malformed_character_literal_is_an_error(assembler, literal):
    result = assembler.assemble(f"addi $t0, $zero, {literal}")
    assert result["errors"]


# Each form followed by "end: nop", with the words MARS 4.5 assembles it to.
MARS_PSEUDO_ENCODINGS = [
    ("b end", "04010000"),
    ("beqz $t0, end", "11000000"),
    ("bnez $t1, end", "15200000"),
    ("blt $t0, $t1, end", "0109082a 14200000"),
    ("blt $t0, -100, end", "2901ff9c 14200000"),
    ("blt $t0, 100000, end", "3c010001 342186a0 0101082a 14200000"),
    ("bltu $t0, $t1, end", "0109082b 14200000"),
    ("bltu $t0, -100, end", "2d01ff9c 14200000"),
    ("bltu $t0, 100000, end", "3c010001 342186a0 0101082b 14200000"),
    ("bge $t0, $t1, end", "0109082a 10200000"),
    ("bge $t0, -100, end", "2901ff9c 10200000"),
    ("bge $t0, 100000, end", "3c010001 342186a0 0101082a 10200000"),
    ("bgeu $t0, $t1, end", "0109082b 10200000"),
    ("bgeu $t0, -100, end", "2d01ff9c 10200000"),
    ("bgeu $t0, 100000, end", "3c010001 342186a0 0101082b 10200000"),
    ("bgt $t0, $t1, end", "0128082a 14200000"),
    ("bgt $t0, -100, end", "2001ff9c 0028082a 14200000"),
    ("bgt $t0, 100000, end", "3c010001 342186a1 0101082a 10200000"),
    ("bgtu $t0, $t1, end", "0128082b 14200000"),
    ("bgtu $t0, -100, end", "2001ff9c 0028082b 14200000"),
    ("bgtu $t0, 100000, end", "3c010001 342186a0 0028082b 14200000"),
    ("ble $t0, $t1, end", "0128082a 10200000"),
    ("ble $t0, -100, end", "2101ffff 2821ff9c 14200000"),
    ("ble $t0, 100000, end", "3c010001 342186a1 0101082a 14200000"),
    ("bleu $t0, $t1, end", "0128082b 10200000"),
    ("bleu $t0, -100, end", "2001ff9c 0028082b 10200000"),
    ("bleu $t0, 100000, end", "3c010001 342186a0 0028082b 10200000"),
    ("beq $t0, $t1, end", "11090000"),
    ("beq $t0, -100, end", "2001ff9c 10280000"),
    ("beq $t0, 100000, end", "3c010001 342186a0 10280000"),
    ("bne $t0, $t1, end", "15090000"),
    ("bne $t0, -100, end", "2001ff9c 14280000"),
    ("bne $t0, 100000, end", "3c010001 342186a0 14280000"),
    ("neg $t2, $t3", "000b5022"),
    ("negu $t2, $t3", "000b5023"),
    ("not $t2, $t3", "01605027"),
    ("abs $t2, $t3", "000b0fc3 002b5026 01415023"),
    ("move $t2, $t3", "000b5021"),
    ("div $t2, $t3", "014b001a"),
    ("divu $t2, $t3", "014b001b"),
    ("div $t2, $t3, $t4", "15800001 0000000d 016c001a 00005012"),
    ("div $t2, $t3, -7", "2001fff9 0161001a 00005012"),
    ("div $t2, $t3, 100000", "3c010001 342186a0 0161001a 00005012"),
    ("divu $t2, $t3, $t4", "15800001 0000000d 016c001b 00005012"),
    ("divu $t2, $t3, 7", "20010007 0161001b 00005012"),
    ("rem $t2, $t3, $t4", "15800001 0000000d 016c001a 00005010"),
    ("rem $t2, $t3, 7", "20010007 0161001a 00005010"),
    ("rem $t2, $t3, 100000", "3c010001 342186a0 0161001a 00005010"),
    ("remu $t2, $t3, $t4", "15800001 0000000d 016c001b 00005010"),
    ("remu $t2, $t3, 7", "20010007 0161001b 00005010"),
]


@pytest.mark.parametrize("source, words", MARS_PSEUDO_ENCODINGS)
def test_pseudo_instruction_assembles_to_the_same_words_as_mars(assembler, source, words):
    result = assembler.assemble(f"{source}\nend: nop")
    assert not result["errors"], result["errors"]
    assert [m["hex"][2:] for m in result["machine_code"][:-1]] == words.split()


@pytest.mark.parametrize("source", ["rem $t0, $t1", "neg $t0", "b", "beqz $t0", "blt $t0, x, end", "div $t0, $t1, x"])
def test_malformed_pseudo_instruction_is_an_error(assembler, source):
    assert assembler.assemble(f"{source}\nend: nop")["errors"]


# With "myvar: .word 5" at 0x10010000, the words MARS 4.5 assembles each to.
MARS_LOAD_ENCODINGS = [
    ("li $t0, 0x10000", "3c010001 34280000"),
    ("li $t0, -32769", "3c01ffff 34287fff"),
    ("li $t0, 0xffffffff", "2408ffff"),
    ("li $t0, 40000", "34089c40"),
    ("la $t1, myvar", "3c011001 34290000"),
    ("la $t1, myvar+4", "3c011001 34290004"),
    ("la $t1, 100", "24090064"),
    ("la $t1, -100", "2409ff9c"),
    ("la $t1, 0x10010008", "3c011001 34290008"),
]


@pytest.mark.parametrize("source, words", MARS_LOAD_ENCODINGS)
def test_li_and_la_assemble_to_the_same_words_as_mars(assembler, source, words):
    result = assembler.assemble(f".data\nmyvar: .word 5\n.text\n{source}")
    assert not result["errors"], result["errors"]
    assert [m["hex"][2:] for m in result["machine_code"]] == words.split()


# MARS reads 0x80000000 to 0xffffffff, written in hex or decimal, as negative 32-bit values.
MARS_HIGH_CONSTANT_ENCODINGS = [
    ("blt $t0, 0xffffffff, end", "2901ffff 14200000"),
    ("bgt $t0, 0xffffff9c, end", "2001ff9c 0028082a 14200000"),
    ("div $t2, $t3, 0xfffffff9", "2001fff9 0161001a 00005012"),
    ("li $t0, 0x80000000", "3c018000 34280000"),
    ("li $t0, 0xffff8000", "24088000"),
    ("beq $t0, 0xffff, end", "3c010000 3421ffff 10280000"),
    ("li $t0, 4294967295", "2408ffff"),
]


@pytest.mark.parametrize("source, words", MARS_HIGH_CONSTANT_ENCODINGS)
def test_constants_with_the_top_bit_set_are_negative_as_in_mars(assembler, source, words):
    result = assembler.assemble(f"{source}\nend: nop")
    assert not result["errors"], result["errors"]
    assert [m["hex"][2:] for m in result["machine_code"][:-1]] == words.split()


@pytest.mark.parametrize("source", ["li $t0, 0x100000000", "li $t0, -2147483649", "blt $t0, 0x100000000, end"])
def test_constant_wider_than_32_bits_is_an_error(assembler, source):
    assert assembler.assemble(f"{source}\nend: nop")["errors"]


# After "myvar: .word 5" at 0x10010000 and "main:" at 0x00400000, the words MARS 4.5
# assembles each address form to.
MARS_ADDRESS_ENCODINGS = [
    ("lw $t0, 4($t1)", "8d280004"),
    ("lw $t0, ($t1)", "8d280000"),
    ("lw $t0, 100000($t1)", "3c010002 00290821 8c2886a0"),
    ("lw $t0, -100000($t1)", "3c01fffe 00290821 8c287960"),
    ("lw $t0, myvar", "3c011001 8c280000"),
    ("lw $t0, myvar+8", "3c011001 8c280008"),
    ("lw $t0, myvar($t1)", "3c011001 00290821 8c280000"),
    ("lw $t0, myvar+8($t1)", "3c011001 00290821 8c280008"),
    ("lw $t0, 100", "8c080064"),
    ("lw $t0, -100", "8c08ff9c"),
    ("lw $t0, 100000", "3c010002 8c2886a0"),
    ("lw $t0, 0x1001fffc", "3c011002 8c28fffc"),
    ("sw $t0, myvar", "3c011001 ac280000"),
    ("sw $t0, myvar($t1)", "3c011001 00290821 ac280000"),
    ("lb $t0, myvar+1", "3c011001 80280001"),
    ("lbu $t0, myvar($t1)", "3c011001 00290821 90280000"),
    ("lh $t0, myvar", "3c011001 84280000"),
    ("lhu $t0, myvar", "3c011001 94280000"),
    ("sb $t0, myvar", "3c011001 a0280000"),
    ("sh $t0, myvar+2", "3c011001 a4280002"),
    ("lwc1 $f1, myvar", "3c011001 c4210000"),
    ("l.s $f1, 4($t0)", "3c010000 00280821 c4210004"),
    ("l.s $f1, ($t0)", "c5010000"),
    ("s.s $f1, 4($t0)", "3c010000 00280821 e4210004"),
    ("l.d $f2, 8($t0)", "3c010000 00280821 d4220008"),
    ("s.d $f2, -8($t0)", "3c010000 00280821 f422fff8"),
    ("l.s $f1, myvar($t0)", "3c011001 00280821 c4210000"),
    ("l.s $f1, myvar+4", "3c011001 c4210004"),
    ("lwc1 $f1, 4($t0)", "c5010004"),
    ("ldc1 $f2, myvar", "3c011001 d4220000"),
    ("lw $t0, 32767($t1)", "8d287fff"),
    ("lw $t0, 32768($t1)", "34018000 00290821 8c280000"),
    ("lw $t0, 0($t1)", "8d280000"),
    ("la $t1, ($t2)", "21490000"),
    ("la $t1, 100($t2)", "34010064 01414820"),
    ("la $t1, -100($t2)", "3c01ffff 3421ff9c 01414820"),
    ("la $t1, 0($t2)", "34010000 01414820"),
    ("la $t1, 100000($t2)", "3c010001 342186a0 01414820"),
    ("la $t1, myvar($t2)", "3c011001 34210000 01414820"),
    ("la $t1, myvar+4($t2)", "3c011001 34210004 01414820"),
    ("la $t1, 40000", "34099c40"),
    ("la $t1, myvar", "3c011001 34290000"),
    ("la $t1, main", "3c010040 34290000"),
]


@pytest.mark.parametrize("source, words", MARS_ADDRESS_ENCODINGS)
def test_address_operands_assemble_to_the_same_words_as_mars(assembler, source, words):
    result = assembler.assemble(f".data\nmyvar: .word 5\n.text\nmain:\n{source}")
    assert not result["errors"], result["errors"]
    assert [m["hex"][2:] for m in result["machine_code"]] == words.split()


@pytest.mark.parametrize("source, message", [
    ("lw $t0, nowhere", "Undefined label: 'nowhere'"),
    ("sw $t0, nowhere+4($t1)", "Undefined label: 'nowhere'"),
    ("lw $t0, 4(t1)", "Invalid memory operand format: '4(t1)'"),
    ("lw $t0, 0x100000000", "does not fit in 32 bits"),
    ("la $t0, nowhere", "Undefined label: 'nowhere'"),
    ("lw $t0", "Incorrect operand count for 'lw'. Expected 2, got 1."),
    ("l.s $f0, 4($t0), 8", "Incorrect operand count for 'l.s'. Expected 2, got 3."),
])
def test_bad_address_operand_is_described(assembler, source, message):
    errors = assembler.assemble(source)["errors"]
    assert errors and message in errors[0]["message"]


def data_words(result, count):
    data = bytes.fromhex(result["data_segment"]) + bytes(4 * count)
    return [int.from_bytes(data[i:i + 4], "little") for i in range(0, 4 * count, 4)]


def test_word_stores_the_address_of_a_label(assembler):
    result = assembler.assemble("""
    .text
    main: nop
    .data
    table: .word main, later, later+4
    later: .word 1, 2
    """)
    assert not result["errors"], result["errors"]
    assert data_words(result, 3) == [0x00400000, 0x1001000C, 0x10010010]


@pytest.mark.parametrize("directive, words", [
    (".word 7:3", [7, 7, 7]),
    (".word -1:2", [0xFFFFFFFF, 0xFFFFFFFF]),
    (".half 5:2", [0x00050005]),
    (".byte 9:3", [0x00090909]),
    (".byte ' ':4", [0x20202020]),
    (".float 1.5:2", [0x3FC00000, 0x3FC00000]),
])
def test_value_count_repeats_a_data_value(assembler, directive, words):
    result = assembler.assemble(f".data\nfirst: {directive}\nlater: .word 1")
    assert not result["errors"], result["errors"]
    assert data_words(result, len(words) + 1) == words + [1]
    assert assembler.symbol_table["later"] == 0x10010000 + 4 * len(words)


@pytest.mark.parametrize("directive, word", [
    (".byte 255", 0xFF), (".byte 0xff, -1", 0xFFFF), (".half 65535", 0xFFFF), (".half -32768", 0x8000),
])
def test_byte_and_half_take_unsigned_values(assembler, directive, word):
    result = assembler.assemble(f".data\n{directive}")
    assert not result["errors"], result["errors"]
    assert data_words(result, 1) == [word]


@pytest.mark.parametrize("directive, message", [
    (".byte 256", "Value '256' out of range for .byte"),
    (".half -32769", "Value '-32769' out of range for .half"),
    (".word 0x100000000", "Value '0x100000000' out of range for .word"),
    (".word nowhere", "Undefined label: 'nowhere'"),
    (".half later", "Invalid value for .half: 'later'"),
])
def test_bad_data_values_are_errors(assembler, directive, message):
    errors = assembler.assemble(f".data\n{directive}\nlater: .word 1")["errors"]
    assert errors and errors[0]["message"] == message


# The words MARS 4.5 assembles each arithmetic, logic, set, rotate and count-leading-bits form to.
MARS_ALU_ENCODINGS = [
    ("add $t1, $t2, 1", "21490001"),
    ("add $t1, $t2, -1", "2149ffff"),
    ("add $t1, $t2, 40000", "3c010000 34219c40 01414820"),
    ("add $t1, $t2, -40000", "3c01ffff 342163c0 01414820"),
    ("add $t1, $t2, 100000", "3c010001 342186a0 01414820"),
    ("addu $t1, $t2, 1", "3c010000 34210001 01414821"),
    ("addu $t1, $t2, -1", "3c01ffff 3421ffff 01414821"),
    ("addu $t1, $t2, 40000", "3c010000 34219c40 01414821"),
    ("addu $t1, $t2, -40000", "3c01ffff 342163c0 01414821"),
    ("addu $t1, $t2, 100000", "3c010001 342186a0 01414821"),
    ("sub $t1, $t2, 1", "20010001 01414822"),
    ("sub $t1, $t2, -1", "2001ffff 01414822"),
    ("sub $t1, $t2, 40000", "3c010000 34219c40 01414822"),
    ("sub $t1, $t2, -40000", "3c01ffff 342163c0 01414822"),
    ("sub $t1, $t2, 100000", "3c010001 342186a0 01414822"),
    ("subu $t1, $t2, 1", "3c010000 34210001 01414823"),
    ("subu $t1, $t2, -1", "3c01ffff 3421ffff 01414823"),
    ("subu $t1, $t2, 40000", "3c010000 34219c40 01414823"),
    ("subu $t1, $t2, -40000", "3c01ffff 342163c0 01414823"),
    ("subu $t1, $t2, 100000", "3c010001 342186a0 01414823"),
    ("and $t1, $t2, 1", "31490001"),
    ("and $t1, $t2, 40000", "31499c40"),
    ("or $t1, $t2, 1", "35490001"),
    ("or $t1, $t2, 40000", "35499c40"),
    ("xor $t1, $t2, 1", "39490001"),
    ("xor $t1, $t2, 40000", "39499c40"),
    ("mul $t1, $t2, 1", "20010001 71414802"),
    ("mul $t1, $t2, -1", "2001ffff 71414802"),
    ("mul $t1, $t2, 40000", "3c010000 34219c40 71414802"),
    ("mul $t1, $t2, -40000", "3c01ffff 342163c0 71414802"),
    ("mul $t1, $t2, 100000", "3c010001 342186a0 71414802"),
    ("mulu $t1, $t2, 1", "20010001 01410019 00004812"),
    ("mulu $t1, $t2, -1", "2001ffff 01410019 00004812"),
    ("mulu $t1, $t2, 40000", "3c010000 34219c40 01410019 00004812"),
    ("mulu $t1, $t2, -40000", "3c01ffff 342163c0 01410019 00004812"),
    ("mulu $t1, $t2, 100000", "3c010001 342186a0 01410019 00004812"),
    ("addi $t1, $t2, 1", "21490001"),
    ("addi $t1, $t2, -1", "2149ffff"),
    ("addi $t1, $t2, 40000", "3c010000 34219c40 01414820"),
    ("addi $t1, $t2, -40000", "3c01ffff 342163c0 01414820"),
    ("addi $t1, $t2, 100000", "3c010001 342186a0 01414820"),
    ("addiu $t1, $t2, 1", "25490001"),
    ("addiu $t1, $t2, -1", "2549ffff"),
    ("addiu $t1, $t2, 40000", "3c010000 34219c40 01414821"),
    ("addiu $t1, $t2, -40000", "3c01ffff 342163c0 01414821"),
    ("addiu $t1, $t2, 100000", "3c010001 342186a0 01414821"),
    ("andi $t1, $t2, 1", "31490001"),
    ("andi $t1, $t2, -1", "3c01ffff 3421ffff 01414824"),
    ("andi $t1, $t2, 40000", "31499c40"),
    ("andi $t1, $t2, -40000", "3c01ffff 342163c0 01414824"),
    ("andi $t1, $t2, 100000", "3c010001 342186a0 01414824"),
    ("ori $t1, $t2, 1", "35490001"),
    ("ori $t1, $t2, -1", "3c01ffff 3421ffff 01414825"),
    ("ori $t1, $t2, 40000", "35499c40"),
    ("ori $t1, $t2, -40000", "3c01ffff 342163c0 01414825"),
    ("ori $t1, $t2, 100000", "3c010001 342186a0 01414825"),
    ("xori $t1, $t2, 1", "39490001"),
    ("xori $t1, $t2, -1", "3c01ffff 3421ffff 01414826"),
    ("xori $t1, $t2, 40000", "39499c40"),
    ("xori $t1, $t2, -40000", "3c01ffff 342163c0 01414826"),
    ("xori $t1, $t2, 100000", "3c010001 342186a0 01414826"),
    ("subi $t1, $t2, 1", "20010001 01414822"),
    ("subi $t1, $t2, -1", "2001ffff 01414822"),
    ("subi $t1, $t2, 40000", "3c010000 34219c40 01414822"),
    ("subi $t1, $t2, -40000", "3c01ffff 342163c0 01414822"),
    ("subi $t1, $t2, 100000", "3c010001 342186a0 01414822"),
    ("subiu $t1, $t2, 1", "3c010000 34210001 01414823"),
    ("subiu $t1, $t2, -1", "3c01ffff 3421ffff 01414823"),
    ("subiu $t1, $t2, 40000", "3c010000 34219c40 01414823"),
    ("subiu $t1, $t2, -40000", "3c01ffff 342163c0 01414823"),
    ("subiu $t1, $t2, 100000", "3c010001 342186a0 01414823"),
    ("seq $t1, $t2, 1", "20010001 01414823 34010001 0121482b"),
    ("seq $t1, $t2, -1", "2001ffff 01414823 34010001 0121482b"),
    ("seq $t1, $t2, 40000", "3c010000 34219c40 01414823 34010001 0121482b"),
    ("seq $t1, $t2, -40000", "3c01ffff 342163c0 01414823 34010001 0121482b"),
    ("seq $t1, $t2, 100000", "3c010001 342186a0 01414823 34010001 0121482b"),
    ("sne $t1, $t2, 1", "20010001 01414823 0009482b"),
    ("sne $t1, $t2, -1", "2001ffff 01414823 0009482b"),
    ("sne $t1, $t2, 40000", "3c010000 34219c40 01414823 0009482b"),
    ("sne $t1, $t2, -40000", "3c01ffff 342163c0 01414823 0009482b"),
    ("sne $t1, $t2, 100000", "3c010001 342186a0 01414823 0009482b"),
    ("sge $t1, $t2, 1", "20010001 0141482a 34010001 00294823"),
    ("sge $t1, $t2, -1", "2001ffff 0141482a 34010001 00294823"),
    ("sge $t1, $t2, 40000", "3c010000 34219c40 0141482a 34010001 00294823"),
    ("sge $t1, $t2, -40000", "3c01ffff 342163c0 0141482a 34010001 00294823"),
    ("sge $t1, $t2, 100000", "3c010001 342186a0 0141482a 34010001 00294823"),
    ("sgeu $t1, $t2, 1", "20010001 0141482b 34010001 00294823"),
    ("sgeu $t1, $t2, -1", "2001ffff 0141482b 34010001 00294823"),
    ("sgeu $t1, $t2, 40000", "3c010000 34219c40 0141482b 34010001 00294823"),
    ("sgeu $t1, $t2, -40000", "3c01ffff 342163c0 0141482b 34010001 00294823"),
    ("sgeu $t1, $t2, 100000", "3c010001 342186a0 0141482b 34010001 00294823"),
    ("sgt $t1, $t2, 1", "20010001 002a482a"),
    ("sgt $t1, $t2, -1", "2001ffff 002a482a"),
    ("sgt $t1, $t2, 40000", "3c010000 34219c40 002a482a"),
    ("sgt $t1, $t2, -40000", "3c01ffff 342163c0 002a482a"),
    ("sgt $t1, $t2, 100000", "3c010001 342186a0 002a482a"),
    ("sgtu $t1, $t2, 1", "20010001 002a482b"),
    ("sgtu $t1, $t2, -1", "2001ffff 002a482b"),
    ("sgtu $t1, $t2, 40000", "3c010000 34219c40 002a482b"),
    ("sgtu $t1, $t2, -40000", "3c01ffff 342163c0 002a482b"),
    ("sgtu $t1, $t2, 100000", "3c010001 342186a0 002a482b"),
    ("sle $t1, $t2, 1", "20010001 002a482a 34010001 00294823"),
    ("sle $t1, $t2, -1", "2001ffff 002a482a 34010001 00294823"),
    ("sle $t1, $t2, 40000", "3c010000 34219c40 002a482a 34010001 00294823"),
    ("sle $t1, $t2, -40000", "3c01ffff 342163c0 002a482a 34010001 00294823"),
    ("sle $t1, $t2, 100000", "3c010001 342186a0 002a482a 34010001 00294823"),
    ("sleu $t1, $t2, 1", "20010001 002a482b 34010001 00294823"),
    ("sleu $t1, $t2, -1", "2001ffff 002a482b 34010001 00294823"),
    ("sleu $t1, $t2, 40000", "3c010000 34219c40 002a482b 34010001 00294823"),
    ("sleu $t1, $t2, -40000", "3c01ffff 342163c0 002a482b 34010001 00294823"),
    ("sleu $t1, $t2, 100000", "3c010001 342186a0 002a482b 34010001 00294823"),
    ("and $t1, 1", "31290001"),
    ("and $t1, 40000", "31299c40"),
    ("or $t1, 1", "35290001"),
    ("or $t1, 40000", "35299c40"),
    ("xor $t1, 1", "39290001"),
    ("xor $t1, 40000", "39299c40"),
    ("andi $t1, 1", "31290001"),
    ("andi $t1, -1", "3c01ffff 3421ffff 01214824"),
    ("andi $t1, 40000", "31299c40"),
    ("andi $t1, 100000", "3c010001 342186a0 01214824"),
    ("ori $t1, 1", "35290001"),
    ("ori $t1, -1", "3c01ffff 3421ffff 01214825"),
    ("ori $t1, 40000", "35299c40"),
    ("ori $t1, 100000", "3c010001 342186a0 01214825"),
    ("xori $t1, 1", "39290001"),
    ("xori $t1, -1", "3c01ffff 3421ffff 01214826"),
    ("xori $t1, 40000", "39299c40"),
    ("xori $t1, 100000", "3c010001 342186a0 01214826"),
    ("seq $t1, $t2, $t3", "014b4823 34010001 0121482b"),
    ("sne $t1, $t2, $t3", "014b4823 0009482b"),
    ("sge $t1, $t2, $t3", "014b482a 34010001 00294823"),
    ("sgeu $t1, $t2, $t3", "014b482b 34010001 00294823"),
    ("sgt $t1, $t2, $t3", "016a482a"),
    ("sgtu $t1, $t2, $t3", "016a482b"),
    ("sle $t1, $t2, $t3", "016a482a 34010001 00294823"),
    ("sleu $t1, $t2, $t3", "016a482b 34010001 00294823"),
    ("mulu $t1, $t2, $t3", "014b0019 00004812"),
    ("rol $t1, $t2, $t3", "000b0823 002a0806 016a4804 01214825"),
    ("ror $t1, $t2, $t3", "000b0823 002a0804 016a4806 01214825"),
    ("rol $t1, $t2, 0", "000a0802 000a4800 01214825"),
    ("ror $t1, $t2, 0", "000a0800 000a4802 01214825"),
    ("rol $t1, $t2, 1", "000a0fc2 000a4840 01214825"),
    ("ror $t1, $t2, 1", "000a0fc0 000a4842 01214825"),
    ("rol $t1, $t2, 31", "000a0842 000a4fc0 01214825"),
    ("ror $t1, $t2, 31", "000a0840 000a4fc2 01214825"),
    ("clz $t0, $t1", "71204020"),
    ("clo $s2, $a0", "70809021"),
    ("clz $v0, $ra", "73e01020"),
    ("clo $zero, $t9", "73200021"),
    ("clz $ra, $zero", "7000f820"),
    ("clo $k1, $s7", "72e0d821"),
]


@pytest.mark.parametrize("source, words", MARS_ALU_ENCODINGS)
def test_alu_forms_assemble_to_the_same_words_as_mars(assembler, source, words):
    result = assembler.assemble(source)
    assert not result["errors"], result["errors"]
    assert [m["hex"][2:] for m in result["machine_code"]] == words.split()


# Forms MARS rejects too
@pytest.mark.parametrize("source", ['nor $t1, $t2, 1', 'nor $t1, $t2, -1', 'nor $t1, $t2, 40000', 'nor $t1, $t2, -40000', 'nor $t1, $t2, 100000', 'slt $t1, $t2, 1', 'slt $t1, $t2, -1', 'slt $t1, $t2, 40000', 'slt $t1, $t2, -40000', 'slt $t1, $t2, 100000', 'sltu $t1, $t2, 1', 'sltu $t1, $t2, -1', 'sltu $t1, $t2, 40000', 'sltu $t1, $t2, -40000', 'sltu $t1, $t2, 100000', 'slti $t1, $t2, 40000', 'slti $t1, $t2, -40000', 'slti $t1, $t2, 100000', 'add $t1, 1', 'add $t1, 100000', 'nor $t1, 1', 'nor $t1, -1', 'nor $t1, 40000', 'nor $t1, 100000', 'slt $t1, 1', 'slt $t1, -1', 'slt $t1, 40000', 'slt $t1, 100000', 'mul $t1, 1', 'mul $t1, 100000', 'rol $t1, $t2, 32'])
def test_alu_forms_mars_rejects_are_errors(assembler, source):
    assert assembler.assemble(source)["errors"]


# --- Encoding from the instruction table ---------------------------------------------------------

from backend.isa import codec  # noqa: E402
from backend.isa.mips32 import _table as ISA  # noqa: E402

# An operand of each type, and the field value it encodes to
_SAMPLE_OPERANDS = {
    "gpr": ("$t1", 9), "fpr": ("$f3", 3), "fprd": ("$f6", 6), "cp0": ("$14", 14),
    "simm16": ("-2", 0xFFFE), "uimm16": ("0xbeef", 0xBEEF), "imm16": ("-3", 0xFFFD), "shamt5": ("7", 7),
    "code20": ("70000", 70000),
}


def _sample_line(entry):
    """A line using every operand of entry, the field values it should encode, and its source."""
    ops, expected = [], {}
    for name, type_name, field in entry["operands"]:
        if type_name == "pcrel16":
            ops.append("target")
            expected[field] = 2                     # target is 3 words on: offset 2 from PC+4
        elif type_name == "abs26":
            ops.append("target")
            expected[field] = (0x00400000 + 12) >> 2
        else:
            text, value = _SAMPLE_OPERANDS[type_name]
            ops.append(text)
            expected[field] = value
    if "(" in entry["syntax"]:                      # rt, offset(rs)
        line = f"{entry['name']} {ops[0]}, {ops[1]}({ops[2]})"
    else:
        line = f"{entry['name']} {', '.join(ops)}".strip()
    return line, expected, f"{line}\nnop\nnop\ntarget: nop\n"


@pytest.mark.parametrize("entry", [e for e in ISA.INSTRUCTIONS if e["kind"] == "real"], ids=lambda e: e["name"])
def test_every_instruction_in_the_table_assembles(assembler, entry):
    line, expected, source = _sample_line(entry)
    result = assembler.assemble(source)
    assert not result["errors"], result["errors"]
    word = int(result["machine_code"][0]["hex"], 16)
    assert codec.lookup(ISA.DECODE, word) == ISA.REAL[entry["name"]], line
    fields = ISA.FORMATS[entry["format"]]["fields"]
    assert {f: codec.extract(word, fields[f]) for f in expected} == expected, line
    # Every bit outside the operand fields comes from the table
    operand_bits = 0
    for f in expected:
        operand_bits |= codec.mask(fields[f])
    assert word & ~operand_bits & 0xFFFFFFFF == entry["base"] & ~operand_bits & 0xFFFFFFFF, line


def errors_of(assembler, source):
    return [e["message"] for e in assembler.assemble(source)["errors"]]


def test_jalr_reports_both_bad_operands(assembler):
    assert errors_of(assembler, "jalr $foo, $bar") == ["Invalid register name: '$foo'", "Invalid register name: '$bar'"]
    assert errors_of(assembler, "jalr $t0, $t1, $t2") == ["Incorrect operand count for 'jalr'. Expected 1 or 2, got 3."]


def test_other_instructions_stop_at_the_first_bad_operand(assembler):
    assert errors_of(assembler, "sllv $foo, $bar, $baz") == ["Invalid register name: '$foo'"]


def test_misaligned_branch_targets_are_reported(assembler):
    data = ".data\n.byte 1\nodd: .byte 2\n.text\n"
    for branch in ("beq $t0, $t1, odd", "bltzal $t0, odd", "bc1t odd", "bc1f odd"):
        assert errors_of(assembler, data + branch) == [
            "Branch target address 0x10010001 for label 'odd' is not word-aligned relative to PC+4 (0x00400004)"], branch


def test_branch_target_too_far(assembler):
    data = ".data\nfar: .word 1\n.text\n"
    assert errors_of(assembler, data + "bne $t0, $t1, far") == [
        "Branch target 'far' (offset 66076671) too far for 16-bit signed relative offset."]


def test_fp_condition_code_operand(assembler):
    plain = assembler.assemble("c.eq.s $f0, $f2\nbc1t done\ndone: nop")["machine_code"]
    with_cc = MipsAssembler().assemble("c.eq.s 0, $f0, $f2\nbc1t $fcc0, done\ndone: nop")["machine_code"]
    assert [m["hex"] for m in with_cc] == [m["hex"] for m in plain]
    assert errors_of(assembler, "c.lt.d 1, $f0, $f2") == ["Only FP condition code 0 is supported for 'c.lt.d'"]
    assert errors_of(assembler, "bc1f $fcc1, x\nx: nop") == ["Only FP condition code 0 is supported for 'bc1f'"]


def test_branch_target_must_be_a_label(assembler):
    assert errors_of(assembler, "beq $t0, $t1, 8") == ["Undefined label: '8'"]


@pytest.mark.parametrize("source, word", [
    ("j 0x00400010", "0x08100004"),
    ("j -4", "0x0bffffff"),            # the low 28 bits of the address, as for any target
    ("jal 0x10010000", "0x0c004000"),
])
def test_jump_to_an_address(assembler, source, word):
    result = assembler.assemble(source)
    assert not result["errors"], result["errors"]
    assert result["machine_code"][0]["hex"] == word


def test_bad_jump_targets(assembler):
    assert errors_of(assembler, "j 0x00400002") == ["Jump target address 0x00400002 is not word-aligned."]
    assert errors_of(assembler, "j nowhere") == [
        "Invalid jump target: 'nowhere' is not a defined label or a valid address."]


@pytest.mark.parametrize("imm", ["-1", "0xffff", "65535"])
def test_sltiu_takes_a_signed_value_or_the_raw_pattern(assembler, imm):
    result = assembler.assemble(f"sltiu $t0, $t1, {imm}")
    assert result["machine_code"][0]["hex"] == "0x2d28ffff"


def test_sltiu_range(assembler):
    assert errors_of(assembler, "sltiu $t0, $t1, 65536") == [
        "Immediate '65536' out of range for 16-bit signed value (-32768 to 32767)"]
    assert errors_of(assembler, "sltiu $t0, $t1, x") == ["Invalid immediate value: 'x'"]


@pytest.mark.parametrize("source, message", [
    ("mfc0 $t0, $32", "Invalid CP0 register: '$32'"),
    ("add.d $f0, $f3, $f4", "Double-precision operand '$f3' must be an even-numbered FP register"),
    ("cvt.d.s $f1, $f3", "Double-precision operand '$f1' must be an even-numbered FP register"),
    ("ldc1 $f5, 0($t0)", "Double-precision operand '$f5' must be an even-numbered FP register"),
    ("mtc1 $t0, $f32", "Invalid FP register name: '$f32' (expected $f0-$f31)"),
    ("sll $t0, $t1, 32", "Immediate '32' out of range for 5-bit unsigned value (0 to 31)"),
    ("eret $t0", "Incorrect operand count for 'eret'. Expected 0, got 1."),
    ("syscall 1", "Incorrect operand count for 'syscall'. Expected 0, got 1."),
])
def test_operand_errors(assembler, source, message):
    assert errors_of(assembler, source) == [message]
