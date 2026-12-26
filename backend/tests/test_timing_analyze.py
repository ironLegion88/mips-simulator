# backend/tests/test_timing_analyze.py
"""How the timing model decodes each instruction: its class, the registers it reads (with the ALU
input each one feeds) and writes, and whether it loads, stores, branches, jumps or resolves in ID.

Register ids: general registers 0-31, FP registers 32-63, HI 64, LO 65, the FP condition flag 66.
Flags: L load, S store, B branch, J jump, I operands needed in ID."""
import pytest

from backend.isa.mips32 import MODULE, _table as ISA
from backend.timing_model import decoder

analyze = decoder(MODULE).analyze

DECODED = [
    ("015f4820", "add", "alu", [(10, 'A'), (31, 'B')], [9], ""),
    ("015f4821", "addu", "alu", [(10, 'A'), (31, 'B')], [9], ""),
    ("2149fffe", "addi", "alu", [(10, 'A')], [9], ""),
    ("2549fffe", "addiu", "alu", [(10, 'A')], [9], ""),
    ("015f4822", "sub", "alu", [(10, 'A'), (31, 'B')], [9], ""),
    ("015f4823", "subu", "alu", [(10, 'A'), (31, 'B')], [9], ""),
    ("015f4824", "and", "alu", [(10, 'A'), (31, 'B')], [9], ""),
    ("3149beef", "andi", "alu", [(10, 'A')], [9], ""),
    ("015f4825", "or", "alu", [(10, 'A'), (31, 'B')], [9], ""),
    ("3549beef", "ori", "alu", [(10, 'A')], [9], ""),
    ("015f4826", "xor", "alu", [(10, 'A'), (31, 'B')], [9], ""),
    ("3949beef", "xori", "alu", [(10, 'A')], [9], ""),
    ("015f4827", "nor", "alu", [(10, 'A'), (31, 'B')], [9], ""),
    ("000a49c0", "sll", "alu", [(10, 'B')], [9], ""),
    ("000a49c2", "srl", "alu", [(10, 'B')], [9], ""),
    ("000a49c3", "sra", "alu", [(10, 'B')], [9], ""),
    ("03ea4804", "sllv", "alu", [(31, 'A'), (10, 'B')], [9], ""),
    ("03ea4806", "srlv", "alu", [(31, 'A'), (10, 'B')], [9], ""),
    ("03ea4807", "srav", "alu", [(31, 'A'), (10, 'B')], [9], ""),
    ("3c09beef", "lui", "alu", [], [9], ""),
    ("71404820", "clz", "alu", [(10, 'A')], [9], ""),
    ("71404821", "clo", "alu", [(10, 'A')], [9], ""),
    ("015f482a", "slt", "alu", [(10, 'A'), (31, 'B')], [9], ""),
    ("015f482b", "sltu", "alu", [(10, 'A'), (31, 'B')], [9], ""),
    ("2949fffe", "slti", "alu", [(10, 'A')], [9], ""),
    ("2d49fffd", "sltiu", "alu", [(10, 'A')], [9], ""),
    ("8d49fffe", "lw", "load", [(10, 'A')], [9], "L"),
    ("8549fffe", "lh", "load", [(10, 'A')], [9], "L"),
    ("8149fffe", "lb", "load", [(10, 'A')], [9], "L"),
    ("9149fffe", "lbu", "load", [(10, 'A')], [9], "L"),
    ("9549fffe", "lhu", "load", [(10, 'A')], [9], "L"),
    ("ad49fffe", "sw", "store", [(10, 'A'), (9, 'B')], [], "S"),
    ("a549fffe", "sh", "store", [(10, 'A'), (9, 'B')], [], "S"),
    ("a149fffe", "sb", "store", [(10, 'A'), (9, 'B')], [], "S"),
    ("112afffd", "beq", "branch", [(9, 'A'), (10, 'B')], [], "BI"),
    ("152afffd", "bne", "branch", [(9, 'A'), (10, 'B')], [], "BI"),
    ("1920fffd", "blez", "branch", [(9, 'A')], [], "BI"),
    ("1d20fffd", "bgtz", "branch", [(9, 'A')], [], "BI"),
    ("0520fffd", "bltz", "branch", [(9, 'A')], [], "BI"),
    ("0521fffd", "bgez", "branch", [(9, 'A')], [], "BI"),
    ("0530fffd", "bltzal", "branch", [(9, 'A')], [31], "BI"),
    ("0531fffd", "bgezal", "branch", [(9, 'A')], [31], "BI"),
    ("08100003", "j", "jump", [], [], "J"),
    ("0c100003", "jal", "jump", [], [31], "J"),
    ("01200008", "jr", "jump", [(9, 'A')], [], "JI"),
    ("01404809", "jalr", "jump", [(10, 'A')], [9], "JI"),
    ("012a0018", "mult", "muldiv", [(9, 'A'), (10, 'B')], [64, 65], ""),
    ("012a0019", "multu", "muldiv", [(9, 'A'), (10, 'B')], [64, 65], ""),
    ("012a001a", "div", "muldiv", [(9, 'A'), (10, 'B')], [64, 65], ""),
    ("012a001b", "divu", "muldiv", [(9, 'A'), (10, 'B')], [64, 65], ""),
    ("715f4802", "mul", "muldiv", [(10, 'A'), (31, 'B')], [9, 64, 65], ""),
    ("00004810", "mfhi", "muldiv", [(64, 'A')], [9], ""),
    ("00004812", "mflo", "muldiv", [(65, 'A')], [9], ""),
    ("01200011", "mthi", "muldiv", [(9, 'A')], [64], ""),
    ("01200013", "mtlo", "muldiv", [(9, 'A')], [65], ""),
    ("c523fffe", "lwc1", "load", [(9, 'A')], [35], "L"),
    ("e523fffe", "swc1", "store", [(9, 'A'), (35, 'B')], [], "S"),
    ("d526fffe", "ldc1", "load", [(9, 'A')], [38, 39], "L"),
    ("f526fffe", "sdc1", "store", [(9, 'A'), (38, 'B'), (39, 'B')], [], "S"),
    ("460728c0", "add.s", "fp", [(37, 'A'), (39, 'B')], [35], ""),
    ("460728c1", "sub.s", "fp", [(37, 'A'), (39, 'B')], [35], ""),
    ("460728c2", "mul.s", "fp", [(37, 'A'), (39, 'B')], [35], ""),
    ("460728c3", "div.s", "fp", [(37, 'A'), (39, 'B')], [35], ""),
    ("460028c5", "abs.s", "fp", [(37, 'A')], [35], ""),
    ("460028c6", "mov.s", "fp", [(37, 'A')], [35], ""),
    ("460028c7", "neg.s", "fp", [(37, 'A')], [35], ""),
    ("462a4180", "add.d", "fp", [(40, 'A'), (41, 'A'), (42, 'B'), (43, 'B')], [38, 39], ""),
    ("462a4181", "sub.d", "fp", [(40, 'A'), (41, 'A'), (42, 'B'), (43, 'B')], [38, 39], ""),
    ("462a4182", "mul.d", "fp", [(40, 'A'), (41, 'A'), (42, 'B'), (43, 'B')], [38, 39], ""),
    ("462a4183", "div.d", "fp", [(40, 'A'), (41, 'A'), (42, 'B'), (43, 'B')], [38, 39], ""),
    ("46204185", "abs.d", "fp", [(40, 'A'), (41, 'A')], [38, 39], ""),
    ("46204186", "mov.d", "fp", [(40, 'A'), (41, 'A')], [38, 39], ""),
    ("46204187", "neg.d", "fp", [(40, 'A'), (41, 'A')], [38, 39], ""),
    ("46051832", "c.eq.s", "fp", [(35, 'A'), (37, 'B')], [66], ""),
    ("4605183c", "c.lt.s", "fp", [(35, 'A'), (37, 'B')], [66], ""),
    ("4605183e", "c.le.s", "fp", [(35, 'A'), (37, 'B')], [66], ""),
    ("46283032", "c.eq.d", "fp", [(38, 'A'), (39, 'A'), (40, 'B'), (41, 'B')], [66], ""),
    ("4628303c", "c.lt.d", "fp", [(38, 'A'), (39, 'A'), (40, 'B'), (41, 'B')], [66], ""),
    ("4628303e", "c.le.d", "fp", [(38, 'A'), (39, 'A'), (40, 'B'), (41, 'B')], [66], ""),
    ("4501fffd", "bc1t", "branch", [(66, 'A')], [], "BI"),
    ("4500fffd", "bc1f", "branch", [(66, 'A')], [], "BI"),
    ("44891800", "mtc1", "fp", [(9, 'A')], [35], ""),
    ("44091800", "mfc1", "fp", [(35, 'A')], [9], ""),
    ("468028e0", "cvt.s.w", "fp", [(37, 'A')], [35], ""),
    ("462030e0", "cvt.s.d", "fp", [(38, 'A'), (39, 'A')], [35], ""),
    ("468019a1", "cvt.d.w", "fp", [(35, 'A')], [38, 39], ""),
    ("460019a1", "cvt.d.s", "fp", [(35, 'A')], [38, 39], ""),
    ("460028e4", "cvt.w.s", "fp", [(37, 'A')], [35], ""),
    ("462030e4", "cvt.w.d", "fp", [(38, 'A'), (39, 'A')], [35], ""),
    ("0000000c", "syscall", "syscall", [(2, 'A'), (4, 'B'), (5, 'B'), (6, 'B'), (44, 'B'), (45, 'B')], [2], ""),
    ("0000000d", "break", "other", [], [], ""),
    ("000000cd", "break", "other", [], [], ""),
    ("40097000", "mfc0", "other", [], [9], ""),
    ("40897000", "mtc0", "other", [(9, 'A')], [], ""),
    ("42000018", "eret", "jump", [], [], "J"),
    ("00000000", "nop", "other", [], [], ""),
    ("0000f809", "jalr", "jump", [], [31], "JI"),
    ("0100f809", "jalr", "jump", [(8, 'A')], [31], "JI"),
    ("03e00009", "jalr", "jump", [(31, 'A')], [], "JI"),
    ("000a0820", "add", "alu", [(10, 'B')], [1], ""),
    ("3c000005", "lui", "alu", [], [], ""),
    ("44800000", "mtc1", "fp", [], [32], ""),
    ("4600003f", "cop1", "fp", [], [], ""),
    ("42800000", "cop0", "other", [], [], ""),
    ("fc000000", "unknown", "other", [], [], ""),
    ("041f0000", "unknown", "other", [], [], ""),
]


def flags(info):
    return "".join(c for c, f in (("L", info.is_load), ("S", info.is_store), ("B", info.is_branch),
                                  ("J", info.is_jump), ("I", info.id_resolve)) if f)


@pytest.mark.parametrize("word, mnemonic, kind, srcs, dests, expected_flags", DECODED)
def test_analyze(word, mnemonic, kind, srcs, dests, expected_flags):
    info = analyze(int(word, 16))
    assert (info.mnemonic, info.kind) == (mnemonic, kind)
    assert list(info.srcs) == srcs
    assert list(info.dests) == dests
    assert flags(info) == expected_flags


def test_every_real_instruction_is_covered():
    names = {row[1] for row in DECODED}
    assert {e["name"] for e in ISA.INSTRUCTIONS if e["kind"] == "real"} <= names


@pytest.mark.parametrize("word, target", [
    (0x1000FFFE, 0x0040000C),       # beq $zero, $zero, -2: counted in words, from the instruction after the branch
    (0x04107FFF, 0x00420010),       # bltzal $zero, 32767
    (0x45018000, 0x003E0014),       # bc1t -32768
])
def test_branch_target(word, target):
    assert analyze(word).branch_target(0x00400010) == target
