# backend/tests/test_semantics.py
"""Execution through the semantic functions: every instruction in the table has one, operands are
read before results are written, and the error paths keep their messages."""
import pytest

from backend.isa.mips32 import _table as ISA
from backend.isa.mips32.semantics import DISPATCH, SEMANTICS
from backend.isa.mips32.disassembler import MipsDisassembler
from backend.isa.mips32.machine import MipsSimulator

DATA = 0x10010000


def run_words(words, **registers):
    """Loads the words at 0x00400000, sets general registers by number, and runs one step."""
    sim = MipsSimulator()
    sim.load_program([f"0x{w:08x}" for w in words], "00" * 64)
    for number, value in registers.items():
        sim.registers[int(number[1:])] = value
    sim.step()
    return sim


def test_every_instruction_in_the_table_has_a_semantic_function():
    for i, entry in enumerate(ISA.INSTRUCTIONS):
        if entry["base"] is not None:
            assert callable(DISPATCH[i]), entry["name"]
    assert set(SEMANTICS) <= {e["name"] for e in ISA.INSTRUCTIONS}


# Words that differ from an implemented instruction only in a field that makes them another one
@pytest.mark.parametrize("word", [
    0x00294842,     # rotr $t1, $t1, 1
    0x01494846,     # rotrv $t1, $t1, $t2
    0x45020002,     # bc1fl +2
    0x45030002,     # bc1tl +2
    0x45050002,     # bc1t 1, +2
    0x46041132,     # c.eq.s 1, $f2, $f4
    0x4624113c,     # c.lt.d 1, $f2, $f4
])
def test_words_of_unimplemented_variants_are_reserved(word):
    sim = run_words([word, 0, 0, 0], r9=0x80000001, r10=1)
    assert sim.state == "error" and sim.coproc0.read_reg(13) >> 2 & 0x1F == 10
    assert sim.registers[9] == 0x80000001 and not sim.fpu.fcc and sim.pc == 0x00400000
    result = MipsDisassembler().disassemble([f"{word:08x}"])
    assert "nknown" in str(result)


def test_jalr_writes_the_link_before_reading_its_target():
    sim = run_words([0x01004009, 0, 0, 0], r8=0x0040000C)     # jalr $t0, $t0
    assert sim.pc == 0x00400004             # MARS 4.5 goes on at the next instruction too
    assert sim.registers[8] == 0x00400004


def test_jalr_with_rd_zero_throws_the_link_away():
    sim = run_words([0x01000009, 0, 0], r8=0x00400008)         # jalr $zero, $t0
    assert sim.pc == 0x00400008
    assert sim.registers[31] == 0           # MARS leaves $ra alone too
    assert sim.registers[0] == 0


def test_bltzal_tests_ra_before_linking():
    sim = run_words([0x07F00002, 0, 0, 0], r31=0x80000000)     # bltzal $ra, +2
    assert sim.pc == 0x0040000C
    assert sim.registers[31] == 0x00400004


@pytest.mark.parametrize("word, message", [
    (0x0000003F, "unimplemented R-Type instruction 0x0000003f (funct=0x3f)"),
    (0x7000003F, "unimplemented SPECIAL2 instruction 0x7000003f (funct=0x3f)"),
    (0x041F0000, "unimplemented REGIMM instruction 0x041f0000 (rt=0x1f)"),
    (0x46A00000, "unimplemented COP1 instruction 0x46a00000 (rs=0x15)"),
    (0x4600003F, "unimplemented COP1 instruction 0x4600003f (fmt=0x10, funct=0x3f)"),
    (0x42800000, "unimplemented COP0 instruction 0x42800000 (rs=0x14)"),
    (0xFC000000, "unimplemented I/J-Type instruction 0xfc000000 (opcode=0x3f)"),
])
def test_words_that_match_no_instruction(word, message):
    sim = run_words([word])
    assert sim.error_message == f"Runtime exception at 0x00400000: {message}"
    assert sim.coproc0.registers[13] == 10 << 2               # Cause.ExcCode = reserved instruction


@pytest.mark.parametrize("word, message", [
    (0x4624083C, "'c.lt.d' needs even-numbered FP registers (got $f1)"),           # fs field odd
    (0x460010E1, "'cvt.d.s' needs an even-numbered destination register (got $f3)"),
])
def test_double_precision_register_checks(word, message):
    assert run_words([word]).error_message == message


def test_double_load_needs_an_even_register():
    sim = run_words([0xD5030000], r8=DATA)                     # ldc1 $f3, 0($t0)
    assert sim.error_message == "Double-precision access needs an even FP register, got $f3"


def test_double_store_needs_doubleword_alignment():
    sim = run_words([0xF5020004], r8=DATA)                     # sdc1 $f2, 4($t0)
    assert sim.error_message == ("Runtime exception at 0x00400000: address not aligned on "
                                 "doubleword boundary 0x10010004")
    assert sim.coproc0.registers[8] == DATA + 4                # BadVAddr


def test_load_records_its_access_and_step_back_restores():
    sim = MipsSimulator()
    sim.load_program(["0x8d090004"], "00000000" + "78563412")  # lw $t1, 4($t0)
    sim.registers[8] = DATA
    sim.step()
    assert sim.registers[9] == 0x12345678
    assert sim._last_mem == (DATA + 4, 4, False, 0x12345678)
    sim.step_backward()
    assert sim.registers[9] == 0 and sim.pc == 0x00400000


# The values MARS 4.5 prints for the same inputs (mars_programs/23_count_leading_bits)
@pytest.mark.parametrize("word, value, expected", [
    (0x71204020, 0x00000000, 32),                              # clz $t0, $t1
    (0x71204020, 0xFFFFFFFF, 0),
    (0x71204020, 0x00010000, 15),
    (0x71204020, 0x00000001, 31),
    (0x71204021, 0xFFFFFFFF, 32),                              # clo $t0, $t1
    (0x71204021, 0x00000000, 0),
    (0x71204021, 0xFFF0FFFF, 12),
    (0x71204021, 0x80000000, 1),
])
def test_count_leading_bits(word, value, expected):
    assert run_words([word], r9=value).registers[8] == expected


def test_count_leading_bits_leaves_zero_alone_and_steps_back():
    assert run_words([0x73200021], r25=0xFFFFFFFF).registers[0] == 0   # clo $zero, $t9
    sim = run_words([0x71204020], r8=7)                                # clz $t0, $t1
    assert sim.registers[8] == 32
    sim.step_backward()
    assert sim.registers[8] == 7 and sim.pc == 0x00400000
