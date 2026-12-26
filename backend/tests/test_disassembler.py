# backend/tests/test_disassembler.py
"""What the disassembler prints for each instruction, for words that match no instruction, and
for the cases where the text depends on the PC or on a default operand."""
from pathlib import Path

import pytest

from backend.isa.mips32 import _table as ISA
from backend.isa.mips32.assembler import MipsAssembler
from backend.isa.mips32.disassembler import MipsDisassembler

# One word per real instruction, disassembled at PC 0x00400010
EVERY_INSTRUCTION = [
    ("015f4820", "add $t1, $t2, $ra"),
    ("015f4821", "addu $t1, $t2, $ra"),
    ("2149fffe", "addi $t1, $t2, -2"),
    ("2549fffe", "addiu $t1, $t2, -2"),
    ("015f4822", "sub $t1, $t2, $ra"),
    ("015f4823", "subu $t1, $t2, $ra"),
    ("015f4824", "and $t1, $t2, $ra"),
    ("3149beef", "andi $t1, $t2, 0xbeef"),
    ("015f4825", "or $t1, $t2, $ra"),
    ("3549beef", "ori $t1, $t2, 0xbeef"),
    ("015f4826", "xor $t1, $t2, $ra"),
    ("3949beef", "xori $t1, $t2, 0xbeef"),
    ("015f4827", "nor $t1, $t2, $ra"),
    ("000a49c0", "sll $t1, $t2, 7"),
    ("000a49c2", "srl $t1, $t2, 7"),
    ("000a49c3", "sra $t1, $t2, 7"),
    ("03ea4804", "sllv $t1, $t2, $ra"),
    ("03ea4806", "srlv $t1, $t2, $ra"),
    ("03ea4807", "srav $t1, $t2, $ra"),
    ("3c09beef", "lui $t1, 0xbeef"),
    ("71404820", "clz $t1, $t2"),
    ("71404821", "clo $t1, $t2"),
    ("015f482a", "slt $t1, $t2, $ra"),
    ("015f482b", "sltu $t1, $t2, $ra"),
    ("2949fffe", "slti $t1, $t2, -2"),
    ("2d49fffd", "sltiu $t1, $t2, -3"),
    ("8d49fffe", "lw $t1, -2($t2)"),
    ("8549fffe", "lh $t1, -2($t2)"),
    ("8149fffe", "lb $t1, -2($t2)"),
    ("9149fffe", "lbu $t1, -2($t2)"),
    ("9549fffe", "lhu $t1, -2($t2)"),
    ("ad49fffe", "sw $t1, -2($t2)"),
    ("a549fffe", "sh $t1, -2($t2)"),
    ("a149fffe", "sb $t1, -2($t2)"),
    ("112afffd", "beq $t1, $t2, 0x00400008"),
    ("152afffd", "bne $t1, $t2, 0x00400008"),
    ("1920fffd", "blez $t1, 0x00400008"),
    ("1d20fffd", "bgtz $t1, 0x00400008"),
    ("0520fffd", "bltz $t1, 0x00400008"),
    ("0521fffd", "bgez $t1, 0x00400008"),
    ("0530fffd", "bltzal $t1, 0x00400008"),
    ("0531fffd", "bgezal $t1, 0x00400008"),
    ("08100003", "j 0x0040000c"),
    ("0c100003", "jal 0x0040000c"),
    ("01200008", "jr $t1"),
    ("01404809", "jalr $t1, $t2"),
    ("012a0018", "mult $t1, $t2"),
    ("012a0019", "multu $t1, $t2"),
    ("012a001a", "div $t1, $t2"),
    ("012a001b", "divu $t1, $t2"),
    ("715f4802", "mul $t1, $t2, $ra"),
    ("00004810", "mfhi $t1"),
    ("00004812", "mflo $t1"),
    ("01200011", "mthi $t1"),
    ("01200013", "mtlo $t1"),
    ("c523fffe", "lwc1 $f3, -2($t1)"),
    ("e523fffe", "swc1 $f3, -2($t1)"),
    ("d526fffe", "ldc1 $f6, -2($t1)"),
    ("f526fffe", "sdc1 $f6, -2($t1)"),
    ("460728c0", "add.s $f3, $f5, $f7"),
    ("460728c1", "sub.s $f3, $f5, $f7"),
    ("460728c2", "mul.s $f3, $f5, $f7"),
    ("460728c3", "div.s $f3, $f5, $f7"),
    ("460028c5", "abs.s $f3, $f5"),
    ("460028c6", "mov.s $f3, $f5"),
    ("460028c7", "neg.s $f3, $f5"),
    ("462a4180", "add.d $f6, $f8, $f10"),
    ("462a4181", "sub.d $f6, $f8, $f10"),
    ("462a4182", "mul.d $f6, $f8, $f10"),
    ("462a4183", "div.d $f6, $f8, $f10"),
    ("46204185", "abs.d $f6, $f8"),
    ("46204186", "mov.d $f6, $f8"),
    ("46204187", "neg.d $f6, $f8"),
    ("46051832", "c.eq.s $f3, $f5"),
    ("4605183c", "c.lt.s $f3, $f5"),
    ("4605183e", "c.le.s $f3, $f5"),
    ("46283032", "c.eq.d $f6, $f8"),
    ("4628303c", "c.lt.d $f6, $f8"),
    ("4628303e", "c.le.d $f6, $f8"),
    ("4501fffd", "bc1t 0x00400008"),
    ("4500fffd", "bc1f 0x00400008"),
    ("44891800", "mtc1 $t1, $f3"),
    ("44091800", "mfc1 $t1, $f3"),
    ("468028e0", "cvt.s.w $f3, $f5"),
    ("462030e0", "cvt.s.d $f3, $f6"),
    ("468019a1", "cvt.d.w $f6, $f3"),
    ("460019a1", "cvt.d.s $f6, $f3"),
    ("460028e4", "cvt.w.s $f3, $f5"),
    ("462030e4", "cvt.w.d $f3, $f6"),
    ("0000000c", "syscall"),
    ("000000cd", "break 3"),
    ("40097000", "mfc0 $t1, $14"),
    ("40897000", "mtc0 $t1, $14"),
    ("42000018", "eret"),
]

UNKNOWN_WORDS = [
    ("0000003f", "Unknown R-type (funct=0x3f)"),
    ("7000003f", "Unknown SPECIAL2 instruction (funct=0x3f)"),
    ("46a00000", "Unknown COP1 instruction (fmt=0x15, funct=0x00)"),
    ("4600003f", "Unknown COP1 instruction (fmt=0x10, funct=0x3f)"),
    ("42800000", "Unknown COP0 instruction (rs=0x14)"),
    ("041f0000", "Unknown REGIMM instruction (opcode=0x1, rt=31)"),
    ("fc000000", "Unknown Instruction (opcode=0x3f)"),
    ("4c000000", "Unknown Instruction (opcode=0x13)"),
    ("46000004", "Unknown COP1 instruction (fmt=0x10, funct=0x04)"),
]

AT_PC = [
    ("0000000d", 0x00400000, "break"),
    ("03ffffcd", 0x00400000, "break 1048575"),
    ("0120f809", 0x00400010, "jalr $t1"),
    ("01204009", 0x00400010, "jalr $t0, $t1"),
    ("00000000", 0x00000000, "nop"),
    ("08100004", 0xf0000010, "j 0xf0400010"),
    ("1000fffe", 0x00000000, "beq $zero, $zero, 0xfffffffc"),
    ("45000000", 0x00400010, "bc1f 0x00400014"),
    ("45010001", 0x00400010, "bc1t 0x00400018"),
    ("01095141", 0x00400010, "Unknown R-type (funct=0x01)"),
]


def test_every_real_instruction_is_listed():
    names = [text.split()[0] for _, text in EVERY_INSTRUCTION]
    assert sorted(names) == sorted(e["name"] for e in ISA.INSTRUCTIONS if e["kind"] == "real")


@pytest.mark.parametrize("word, text", EVERY_INSTRUCTION + UNKNOWN_WORDS)
def test_disassembly(word, text):
    assert MipsDisassembler().disassemble_instruction(int(word, 16), 0x00400010) == text


@pytest.mark.parametrize("word, pc, text", AT_PC)
def test_disassembly_at_pc(word, pc, text):
    assert MipsDisassembler().disassemble_instruction(int(word, 16), pc) == text


def test_disassemble_lists_follow_the_pc():
    result = MipsDisassembler().disassemble(["0x1000ffff", "0x08100000", "zz", "c"])
    assert result["assembly_code"].splitlines() == [
        "L_00400000: beq $zero, $zero, L_00400000", "j L_00400000", "Error line 3: Invalid hex input", "syscall"]


def test_branch_and_jump_targets_in_the_listing_have_labels():
    # beq to the last word, j to the first, bne past the end, jal and bgez outside the program
    text = MipsDisassembler().disassemble(["11090003", "08100000", "15000003", "0c140000", "0501fff0", "00000000"])["assembly_code"]
    assert text.splitlines() == [
        "L_00400000: beq $t0, $t1, L_00400010", "j L_00400000", "bne $t0, $zero, L_00400018", "jal 0x00500000",
        "L_00400010: bgez $t0, 0x003fffd4", "nop", "L_00400018:"]


PROGRAMS = sorted((Path(__file__).parent / "mars_programs").glob("*.asm"))


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: p.stem)
def test_disassembly_assembles_to_the_same_words(path):
    built = MipsAssembler().assemble(path.read_text(encoding="utf-8"))
    words = [w["hex"] for w in built["machine_code"]]
    again = MipsAssembler().assemble(MipsDisassembler().disassemble(words)["assembly_code"])
    assert words and not again["errors"] and [w["hex"] for w in again["machine_code"]] == words


def test_every_instruction_assembles_again():
    words = [f"0x{int(word, 16):08x}" for word, _ in EVERY_INSTRUCTION]
    result = MipsAssembler().assemble(MipsDisassembler().disassemble(words)["assembly_code"])
    assert not result["errors"] and [w["hex"] for w in result["machine_code"]] == words


def test_every_bad_line_is_an_error_with_its_number():
    result = MipsDisassembler().disassemble(["zzzz", "0x00000000", "", " 0x123456789 ", 12, "0x", "0xffffffff"])
    assert result["errors"] == [
        {"line": 1, "message": "Not a hexadecimal number: 'zzzz'", "text": "zzzz"},
        {"line": 4, "message": "Too long for a 32-bit word (at most 8 hex digits): '0x123456789'", "text": " 0x123456789 "},
        {"line": 5, "message": "Expected a string of hex digits, got 12", "text": "12"},
        {"line": 6, "message": "Not a hexadecimal number: '0x'", "text": "0x"}]
    assert result["assembly_code"].splitlines() == [
        "Error line 1: Invalid hex input", "nop", "Error line 4: Invalid hex input",
        "Error line 5: Invalid hex input", "Error line 6: Invalid hex input", "Unknown Instruction (opcode=0x3f)"]


def test_a_list_without_bad_lines_has_no_errors():
    assert MipsDisassembler().disassemble(["C", "0X24020005"]) == {
        "assembly_code": "syscall\naddiu $v0, $zero, 5", "errors": []}
