# backend/tests/test_extended.py
"""Tests for the FPU, CP0, mul, link-address fix, timing model (pipeline + caches),
step_backward exactness, the state JSON contract and the new REST endpoints."""
import json
import re
import threading
import time

import pytest

from backend import machine as run_loop, timing_model
from backend.isa.base import LoadError
from backend.isa.mips32 import MODULE, machine
from backend.isa.mips32.assembler import MipsAssembler
from backend.isa.mips32.disassembler import MipsDisassembler
from backend.isa.mips32.machine import MipsSimulator, TEXT_START, DATA_START
from backend.isa.mips32.fpu import float_to_bits32, double_to_bits64
from backend.timing_model import ConfigError, default_config


def build(src, config=None):
    result = MipsAssembler().assemble(src)
    assert not result["errors"], result["errors"]
    sim = MipsSimulator()
    if config:
        sim.apply_config(config)
    assert sim.load_program([m["hex"] for m in result["machine_code"]], result["data_segment"])
    return sim


def assemble_hex(src):
    result = MipsAssembler().assemble(src)
    assert not result["errors"], result["errors"]
    return [m["hex"] for m in result["machine_code"]]


# --------------------------------------------------------------------------- FPU

def test_fpu_float_directive_li_s_add_s_print_float():
    sim = build("""
    .data
    a: .float 1.5
    .text
    li.s $f1, 2.25
    l.s $f2, a
    add.s $f12, $f1, $f2
    li $v0, 2
    syscall
    """)
    state = sim.run()
    assert state["output"] == "3.75"
    assert state["fpu"]["registers"][12] == float_to_bits32(3.75) == 0x40700000
    assert state["fpu"]["registers"][1] == 0x40100000
    assert state["stats"]["mix"]["fp"] == 2      # mtc1 (from li.s) + add.s
    assert state["stats"]["mix"]["load"] == 1    # lwc1 (from l.s)


# What MARS 4.5 prints for each value: Java's Float.toString and Double.toString
@pytest.mark.parametrize("bits, single, text", [
    (0x4B189680, True, "1.0E7"), (0x4B3C614E, True, "1.2345678E7"), (0x4B18967F, True, "9999999.0"),
    (0x3A83126F, True, "0.001"), (0x3A800000, True, "9.765625E-4"), (0x2EDBE6FF, True, "1.0E-10"),
    (0x7F7FC99E, True, "3.4E38"), (0x3EAAAAAB, True, "0.33333334"), (0xB7D1B717, True, "-2.5E-5"),
    (0x80000000, True, "-0.0"), (0x00000001, True, "1.4E-45"),
    (0x6B000000, True, "1.5474251E26"), (0x0F800000, True, "1.2621775E-29"), (0x6C800000, True, "1.2379401E27"),
    (0x47F1205A, True, "123456.7"),
    (0x416312D000000000, False, "1.0E7"), (0x54B249AD2594C37D, False, "1.0E100"),
    (0x3FD3333333333334, False, "0.30000000000000004"), (0x3EE4F8B588E368F1, False, "1.0E-5"),
    (0x0000000000000001, False, "4.9E-324"), (0xC480F0CF064DD592, False, "-1.0E22"),
])
def test_print_float_and_double_format_as_mars(bits, single, text):
    sim = MipsSimulator()
    words = ([f"{bits:08x}"] if single else [f"{bits & 0xFFFFFFFF:08x}", f"{bits >> 32:08x}"])
    src = ("lui $t0, 0x1001\nlwc1 $f12, 0($t0)\nli $v0, 2\nsyscall" if single
           else "lui $t0, 0x1001\nldc1 $f12, 0($t0)\nli $v0, 3\nsyscall")
    result = MipsAssembler().assemble(src)
    assert sim.load_program([m["hex"] for m in result["machine_code"]], "".join(
        bytes.fromhex(w)[::-1].hex() for w in words))
    state = sim.run()
    assert state["state"] == "finished", state["error"]
    assert state["output"] == text


def test_fpu_double_ops_cvt_compare_and_print_double():
    sim = build("""
    .data
    d1: .double 1.5
    .text
        l.d $f2, d1
        li.d $f4, 2.25
        mul.d $f12, $f2, $f4      # 3.375
        li $v0, 3
        syscall
        li $v0, 11
        li $a0, 32
        syscall
        cvt.s.d $f0, $f12
        cvt.w.s $f6, $f0          # round-to-nearest(3.375) = 3
        mfc1 $a0, $f6
        li $v0, 1
        syscall
        neg.d $f8, $f12
        abs.d $f10, $f8
        c.eq.d $f10, $f12
        bc1t ok
        li $a0, 0
        j done
    ok: li $a0, 1
    done:
        li $v0, 1
        syscall
    """)
    state = sim.run()
    assert state["state"] == "finished"
    assert state["output"] == "3.375 31"
    regs = state["fpu"]["registers"]
    bits = double_to_bits64(-3.375)
    assert regs[8] == bits & 0xFFFFFFFF and regs[9] == bits >> 32
    assert state["fpu"]["fcc"] is True


def test_fpu_single_arith_cvt_and_bc1f():
    sim = build("""
        li.s $f0, 7.0
        li.s $f1, 2.0
        div.s $f2, $f0, $f1      # 3.5
        sub.s $f3, $f0, $f1      # 5.0
        mov.s $f4, $f3
        li $t0, -3
        mtc1 $t0, $f5
        cvt.s.w $f6, $f5         # -3.0
        cvt.d.w $f8, $f5         # -3.0 (double)
        cvt.d.s $f10, $f2        # 3.5 (double)
        cvt.s.d $f12, $f10       # 3.5
        c.lt.s $f0, $f1          # 7 < 2 -> false
        bc1f notless
        li $s0, 1
    notless:
        c.le.s $f1, $f0          # 2 <= 7 -> true
    """)
    state = sim.run()
    regs = state["fpu"]["registers"]
    assert regs[2] == float_to_bits32(3.5)
    assert regs[3] == float_to_bits32(5.0) == regs[4]
    assert regs[6] == float_to_bits32(-3.0)
    assert regs[8] | (regs[9] << 32) == double_to_bits64(-3.0)
    assert regs[10] | (regs[11] << 32) == double_to_bits64(3.5)
    assert regs[12] == float_to_bits32(3.5)
    assert state["registers"][16] == 0           # bc1f was taken over 'li $s0, 1'
    assert state["fpu"]["fcc"] is True


def test_fpu_encodings_and_disassembly():
    words = assemble_hex("""
    add.s $f12, $f1, $f2
    c.lt.s $f1, $f2
    mtc1 $at, $f1
    mfc1 $t2, $f1
    lwc1 $f2, 4($at)
    sdc1 $f10, 16($at)
    cvt.w.s $f0, $f1
    """)
    assert words == ["0x46020b00", "0x4602083c", "0x44810800", "0x440a0800",
                     "0xc4220004", "0xf42a0010", "0x46000824"]
    dis = MipsDisassembler().disassemble(words)["assembly_code"].splitlines()
    assert dis == ["add.s $f12, $f1, $f2", "c.lt.s $f1, $f2", "mtc1 $at, $f1", "mfc1 $t2, $f1",
                   "lwc1 $f2, 4($at)", "sdc1 $f10, 16($at)", "cvt.w.s $f0, $f1"]


def test_fpu_double_requires_even_register():
    result = MipsAssembler().assemble("add.d $f1, $f2, $f4")
    assert any("even" in e["message"] for e in result["errors"])


def test_float_double_directives_are_aligned():
    result = MipsAssembler().assemble("""
    .data
    s: .asciiz "ab"
    f: .float 1.5, 2.5
    d: .double 3.0
    .text
    la $t0, d
    """)
    assert not result["errors"]
    data = bytes.fromhex(result["data_segment"])
    assert data[4:12] == bytes.fromhex("0000c03f00002040")   # .float aligned to 4
    assert data[12:16] == bytes(4)                            # padding
    assert data[16:24] == bytes.fromhex("0000000000000840")  # .double aligned to 8
    # la $t0, d -> lui $at, 0x1001 ; ori $t0, $at, 0x10
    assert [m["hex"] for m in result["machine_code"]] == ["0x3c011001", "0x34280010"]


def test_word_after_string_can_be_loaded():
    sim = build("""
    .data
    s: .asciiz "hi"
    n: .word 5
    .text
    la $t0, n
    lw $t1, 0($t0)
    li $v0, 10
    syscall
    """)
    state = sim.run(step_limit=100)
    assert state["state"] == "finished", state["error"]
    assert state["registers"][9] == 5


def test_print_string_from_a_string_list_with_a_hash():
    sim = build("""
    .data
    greet: .asciiz "Hi #1", "there"   # two strings, each NUL-terminated
    .text
    la $a0, greet
    li $v0, 4
    syscall
    addiu $a0, $a0, 6
    syscall
    li $v0, 10
    syscall
    """)
    state = sim.run(step_limit=100)
    assert state["state"] == "finished", state["error"]
    assert state["output"] == "Hi #1there"


def test_read_float_and_read_double_via_input_wait_and_undo():
    sim = build("""
        li $v0, 6
        syscall
        mov.s $f12, $f0
        li $v0, 7
        syscall
    """)
    sim.step()
    state = sim.step()
    assert state["state"] == "input_wait" and state["input_kind"] == "float"
    assert sim.provide_input("2.5")
    state = sim.get_state()
    assert state["state"] == "paused" and state["input_kind"] is None
    assert state["fpu"]["registers"][0] == float_to_bits32(2.5)
    assert state["last_change"]["fpu"] == [0]
    assert state["pc"] == TEXT_START + 8

    # Undo the syscall (including the provided input)
    state = sim.step_backward()
    assert state["fpu"]["registers"][0] == 0
    assert state["pc"] == TEXT_START + 4 and state["state"] == "paused"
    assert state["input_needed"] is False
    sim.step()
    assert sim.provide_input("2.5")
    sim.step(); sim.step()
    state = sim.step()
    assert state["input_kind"] == "double"
    assert not sim.provide_input("abc")           # invalid -> still waiting
    assert sim.get_state()["state"] == "input_wait"
    assert sim.provide_input("-0.125")
    regs = sim.get_state()["fpu"]["registers"]
    assert regs[0] | (regs[1] << 32) == double_to_bits64(-0.125)


def test_read_int_stays_pending_after_rejected_input_and_retry_completes():
    sim = build("""
        li $v0, 5
        syscall
        move $t0, $v0
    """)
    sim.step()
    state = sim.step()
    assert state["state"] == "input_wait" and state["input_kind"] == "int"

    assert not sim.provide_input("abc")
    state = sim.get_state()
    assert state["state"] == "input_wait" and state["input_kind"] == "int"
    assert state["registers"][2] == 5             # the pending syscall code is untouched
    assert state["error"] == '"abc" is not an integer. Enter an integer.'
    assert state["pc"] == TEXT_START + 4

    assert sim.provide_input("42")
    state = sim.get_state()
    assert state["state"] == "paused" and state["error"] is None
    assert state["registers"][2] == 42
    assert state["pc"] == TEXT_START + 8
    assert sim.step()["registers"][8] == 42

    # Undoing back past the syscall restores $v0 to the syscall code
    sim.step_backward()
    state = sim.step_backward()
    assert state["registers"][2] == 5 and state["pc"] == TEXT_START + 4


@pytest.mark.parametrize("program, value, message", [
    ("li $v0, 5", "4294967296", "4294967296 does not fit in 32 bits. Enter an integer from -2147483648 to 2147483647."),
    ("li $v0, 5", "   ", "Enter an integer."),
    ("li $v0, 6", "1.5.2", '"1.5.2" is not a number. Enter a number.'),
    ("li $v0, 12", "", "Enter a character."),
])
def test_rejected_input_is_described_in_plain_words(program, value, message):
    sim = build(program + "\n syscall")
    sim.step()
    assert sim.step()["state"] == "input_wait"
    assert not sim.provide_input(value)
    state = sim.get_state()
    assert state["state"] == "input_wait" and state["error"] == message


# --------------------------------------------------------------------------- exceptions (MARS model)

def cause_code(state):
    return (state["cp0"]["cause"] >> 2) & 0x1F


def test_div_by_zero_does_not_trap_and_leaves_hi_lo():
    sim = build("""
        li $t0, 7
        mthi $t0
        li $t1, 9
        mtlo $t1
        div $t0, $zero
        divu $t0, $zero
        li $v0, 10
        syscall
    """)
    state = sim.run()
    assert state["state"] == "finished", state["error"]
    assert state["hi"] == 7 and state["lo"] == 9
    assert state["cp0"]["cause"] == 0


@pytest.mark.parametrize("op", ["add $t2, $t0, $t1", "sub $t2, $t0, $t3", "addi $t2, $t0, 1"])
def test_overflow_stops_with_the_mars_message_and_records_cp0(op):
    sim = build(f"""
        li $t0, 0x7fffffff
        li $t1, 1
        li $t3, -1
        {op}
    """)
    state = sim.run()
    at = TEXT_START + 16                                  # li 0x7fffffff is two instructions
    assert state["state"] == "error" and state["error"] == f"Runtime exception at 0x{at:08x}: arithmetic overflow"
    assert state["pc"] == at and state["registers"][10] == 0
    assert cause_code(state) == 12 and state["cp0"]["epc"] == at and state["cp0"]["status"] & 0x2


def test_break_raises_the_breakpoint_exception():
    state = build("break").run()
    assert state["error"] == "Runtime exception at 0x00400000: break instruction executed; no code given."
    assert cause_code(state) == 9
    state = build("break 7").run()
    assert state["error"] == "Runtime exception at 0x00400000: break instruction executed; code = 7."


@pytest.mark.parametrize("line, word", [        # MARS 4.5's words, except the last: it takes 16 bits of the field's 20
    ("break", 0x0000000D), ("break 0", 0x0000000D), ("break 3", 0x000000CD), ("break 0x10", 0x0000040D),
    ("break 010", 0x0000020D), ("break 'a'", 0x0000184D), ("break 65535", 0x003FFFCD), ("break 1048575", 0x03FFFFCD),
])
def test_break_takes_a_code(line, word):
    assert assemble_hex(line) == [f"0x{word:08x}"]


@pytest.mark.parametrize("line, message", [
    ("break 1048576", "Immediate '1048576' out of range for 20-bit unsigned value (0 to 1048575)"),
    ("break -1", "Immediate '-1' out of range for 20-bit unsigned value (0 to 1048575)"),
    ("break $t0", "Invalid immediate value: '$t0'"),
    ("break 1, 2", "Incorrect operand count for 'break'. Expected 0 or 1, got 2."),
])
def test_break_refuses_other_operands(line, message):
    assert [e["message"] for e in MipsAssembler().assemble(line)["errors"]] == [message]


def test_unknown_syscall_raises_the_syscall_exception():
    state = build("li $v0, 99\nsyscall").run()
    assert state["state"] == "error"
    assert state["error"] == "Runtime exception at 0x00400004: invalid or unimplemented syscall service: 99"
    assert cause_code(state) == 8 and state["pc"] == TEXT_START + 4


@pytest.mark.parametrize("src, message, code, bad", [
    ("lw $t0, 0($zero)", "address out of range 0x00000000", 4, 0),
    ("li $t1, 5\nsw $t1, 4($zero)", "address out of range 0x00000004", 5, 4),
    ("li $a0, 0\nli $v0, 4\nsyscall", "address out of range 0x00000000", 4, 0),
    (".data\nw: .word 1, 2\n.text\nla $t0, w\nlw $t1, 1($t0)", "fetch address not aligned on word boundary 0x10010001", 4, 0x10010001),
    (".data\nw: .word 1, 2\n.text\nla $t0, w\nsh $t1, 3($t0)", "store address not aligned on halfword boundary 0x10010003", 5, 0x10010003),
])
def test_address_errors_stop_with_the_mars_message(src, message, code, bad):
    state = build(src).run()
    assert state["state"] == "error" and state["error"].endswith(": " + message), state["error"]
    assert state["error"] == f"Runtime exception at 0x{state['pc']:08x}: {message}"
    assert cause_code(state) == code and state["cp0"]["badvaddr"] == bad


# The edges of MARS 4.5's memory map, each probed with `sw` then `lw` in MARS
@pytest.mark.parametrize("address", [
    0x10000000, 0x103ffffc, 0x7fc00000, 0x7ffffffc, 0x90000000, 0x903ffffc, 0xffff0000, 0xfffffffc])
def test_mapped_addresses_can_be_stored_to_and_loaded_from(address):
    state = build(f"li $t0, {address:#x}\nli $t1, 7\nsw $t1, 0($t0)\nlw $t2, 0($t0)").run()
    assert state["state"] == "finished" and state["registers"][10] == 7


@pytest.mark.parametrize("address", [
    0x003ffffc, 0x00800000, 0x0ffffff0, 0x10400000, 0x7fbffffc, 0x90400000, 0xa0000000, 0xfffe0000])
@pytest.mark.parametrize("op, code", [("lw", 4), ("sw", 5)])
def test_unmapped_addresses_are_out_of_range(address, op, code):
    state = build(f"li $t0, {address:#x}\n{op} $t1, 0($t0)").run()
    assert state["error"] == f"Runtime exception at 0x{state['pc']:08x}: address out of range 0x{address:08x}"
    assert cause_code(state) == code and state["cp0"]["badvaddr"] == address


@pytest.mark.parametrize("op, code, what", [
    ("lb", 4, "read directly from"), ("lw", 4, "read directly from"), ("ldc1", 4, "read directly from"),
    ("sb", 5, "write directly to"), ("sw", 5, "write directly to"), ("sdc1", 5, "write directly to")])
@pytest.mark.parametrize("address", [0x00400000, 0x007ffff8, 0x80000000])
def test_text_segments_can_be_neither_loaded_from_nor_stored_to(op, code, what, address):
    reg = "$f2" if op.endswith("c1") else "$t1"
    sim = build(f"li $t0, {address:#x}\n{op} {reg}, 0($t0)")
    before = dict(sim.memory)
    state = sim.run()
    assert state["error"].endswith(f": Cannot {what} text segment! 0x{address:08x}")
    assert cause_code(state) == code and state["cp0"]["badvaddr"] == address
    assert {a: v for a, v in sim.memory.items() if v} == {a: v for a, v in before.items() if v}


def test_no_device_answers_at_the_receiver_control_register():
    state = build("li $t0, 0xffff0000\nlw $t1, 0($t0)").run()
    assert state["state"] == "finished" and state["registers"][9] == 0


@pytest.mark.parametrize("target, error", [
    (0x007ffffc, None), (0x00800000, "invalid program counter value: 0x00800000"),
    (0x803ffffc, None), (0x80400000, "invalid program counter value: 0x80400000")])
def test_a_jump_past_a_text_segment_is_invalid_and_inside_it_runs_off_the_end(target, error):
    state = build(f"li $t0, {target:#x}\njr $t0").run()
    assert state["error"] == error and state["state"] == ("error" if error else "finished")


def test_jump_outside_the_text_segment_is_an_invalid_program_counter():
    sim = build("jr $ra")                                   # $ra is 0
    state = sim.step()
    assert state["state"] == "paused" and state["pc"] == 0
    state = sim.step()
    assert state["state"] == "error" and state["error"] == "invalid program counter value: 0x00000000"
    assert cause_code(state) == 4 and state["cp0"]["badvaddr"] == 0
    state = sim.step_backward()                             # undoes the jr
    assert state["state"] == "loaded" and state["pc"] == TEXT_START and state["cp0"]["cause"] == 0


def test_running_past_the_last_instruction_is_still_a_normal_finish():
    state = build("li $t0, 1\nj after\nnop\nafter: nop").run()
    assert state["state"] == "finished" and state["termination_reason"] == "Execution ran off the end of the program."


def test_exception_continues_at_the_handler_when_one_is_loaded():
    # Load the program at the exception vector itself, so a handler exists there.
    result = MipsAssembler().assemble("li $t0, 0x7fffffff\naddi $t0, $t0, 1\nnop")
    assert not result["errors"], result["errors"]
    sim = MipsSimulator()
    assert sim.load_program([m["hex"] for m in result["machine_code"]], result["data_segment"], base_text=0x80000180)
    for _ in range(3):
        state = sim.step()
    assert state["state"] == "paused" and state["error"] is None
    assert state["pc"] == 0x80000180
    assert cause_code(state) == 12 and state["cp0"]["epc"] == 0x80000188 and state["cp0"]["status"] & 0x2


# --------------------------------------------------------------------------- CP0, mul, link address

def test_cp0_count_mfc0_mtc0_eret():
    sim = build("""
        la $t0, target
        mtc0 $t0, $14
        mfc0 $t1, $9
        eret
        li $v0, 99
    target:
        li $v0, 10
        syscall
    """)
    state = sim.run()
    assert state["state"] == "finished"
    assert state["registers"][9] == 4                 # Count read by the 4th instruction
    assert state["registers"][2] == 10                # 'li $v0, 99' skipped by eret
    assert state["cp0"]["count"] == state["steps"] == 7
    assert state["cp0"]["epc"] == TEXT_START + 0x18
    assert state["cp0"]["status"] & 0x2 == 0
    assert state["stats"]["mix"]["jump"] == 1         # eret


def test_exception_sets_cp0_registers_and_exl():
    sim = build("""
        li $t1, 0x7fffffff
        addi $t0, $t1, 1
    """)
    state = sim.run()
    assert state["state"] == "error" and state["error"] == "Runtime exception at 0x00400008: arithmetic overflow"
    assert state["pc"] == TEXT_START + 8                 # stays on the addi
    assert (state["cp0"]["cause"] >> 2) & 0x1F == 12
    assert state["cp0"]["epc"] == TEXT_START + 8
    assert state["cp0"]["status"] & 0x2
    state = sim.step_backward()
    assert state["state"] == "paused" and state["error"] is None
    assert state["cp0"]["epc"] == 0 and state["cp0"]["status"] == 0x0000ff11 and state["cp0"]["count"] == 2


def test_mul_special2_assemble_execute_disassemble():
    assert assemble_hex("mul $t2, $t0, $t1") == ["0x71095002"]
    assert MipsDisassembler().disassemble(["0x71095002"])["assembly_code"] == "mul $t2, $t0, $t1"
    sim = build("mul $t2, $t0, $t1")
    sim.registers[8] = (-7) & 0xFFFFFFFF
    sim.registers[9] = 6
    sim.hi, sim.lo = 0x1234, 0x5678
    state = sim.step()
    assert state["registers"][10] == (-42) & 0xFFFFFFFF
    assert state["stats"]["mix"]["muldiv"] == 1


def test_mul_sets_hi_and_lo_like_mars():
    # Values printed by MARS 4.5 for mfhi/mflo after each mul (signed 64-bit product)
    sim = build("""
        li $t0, -7
        li $t1, 6
        mul $t2, $t0, $t1
        li $t3, 0x12345678
        li $t4, 0x9abcdef
        mul $t5, $t3, $t4
    """)
    for _ in range(3):
        state = sim.step()
    assert (state["hi"], state["lo"]) == (0xFFFFFFFF, 0xFFFFFFD6)
    for _ in range(5):
        state = sim.step()
    assert (state["hi"], state["lo"]) == (0x00B00EA4, 0xE242D208)
    assert state["registers"][13] == 0xE242D208
    state = sim.step_backward()
    assert (state["hi"], state["lo"]) == (0xFFFFFFFF, 0xFFFFFFD6)


def test_recursive_factorial_returns_to_instruction_after_jal():
    sim = build("""
    main:
        li $a0, 5
        jal fact
        move $a0, $v0
        li $v0, 1
        syscall
        li $v0, 10
        syscall
    fact:
        addi $sp, $sp, -8
        sw $ra, 4($sp)
        sw $a0, 0($sp)
        slti $t0, $a0, 2
        beq $t0, $zero, recurse
        li $v0, 1
        addi $sp, $sp, 8
        jr $ra
    recurse:
        addi $a0, $a0, -1
        jal fact
        lw $a0, 0($sp)
        lw $ra, 4($sp)
        addi $sp, $sp, 8
        mul $v0, $a0, $v0
        jr $ra
    """)
    state = sim.run()
    assert state["state"] == "finished", state["error"]
    assert state["output"] == "120"
    assert state["exit_code"] == 0


def test_branch_and_link_returns_to_pc_plus_4():
    sim = build("""
        li $t0, 1
        bgezal $t0, target
        nop
    target:
        nop
    """)
    sim.step()
    state = sim.step()
    assert state["registers"][31] == TEXT_START + 8
    assert state["pc"] == TEXT_START + 12


def test_sbrk_returns_word_aligned_addresses():
    sim = build("""
    .data
    b: .byte 1, 2, 3, 4, 5
    .text
    li $a0, 16
    li $v0, 9
    syscall
    move $s0, $v0
    sw $s0, 0($s0)        # a word store into the new block
    li $a0, 3
    li $v0, 9
    syscall
    move $s1, $v0
    li $a0, 4
    li $v0, 9
    syscall
    move $s2, $v0
    li $v0, 10
    syscall
    """)
    state = sim.run(step_limit=100)
    assert state["state"] == "finished", state["error"]
    regs = state["registers"]
    assert regs[16] == 0x10040000                # the heap starts here whatever the data's size
    assert regs[17] == 0x10040000 + 16
    assert regs[18] == 0x10040000 + 16 + 4       # the 3-byte block was rounded up to 4
    assert sim.program_break == 0x10040000 + 16 + 4 + 4


@pytest.mark.parametrize("amount, why", [
    (-8, "is negative heap amount"), (0x3bfffd, "exceeds available heap storage"),
    (0x3c0000, "exceeds available heap storage"),
    (0x7fffffff, "exceeds available heap storage")])    # MARS's 32-bit sum wraps here and lets it through
def test_sbrk_rejects_negative_and_oversized_requests(amount, why):
    sim = build(f"li $a0, {amount}\nli $v0, 9\nsyscall")
    state = sim.run()
    assert state["error"] == f"Runtime exception at 0x{state['pc']:08x}: request ({amount}) {why} (syscall 9)"
    assert cause_code(state) == 8
    assert state["registers"][2] == 9 and sim.program_break == 0x10040000


def test_sbrk_can_hand_out_the_heap_up_to_its_last_word():
    sim = build("li $a0, 0x3bfffc\nli $v0, 9\nsyscall\nsw $a0, 0x3bfff8($v0)")
    state = sim.run()
    assert state["state"] == "finished" and state["registers"][2] == 0x10040000
    assert sim.program_break == 0x103ffffc


def waiting_for(service, before=""):
    sim = build(f"{before}\nli $v0, {service}\nsyscall")
    assert sim.run()["state"] == "input_wait"
    return sim


# Accepted and rejected as MARS 4.5 does (it uses Java's Integer.parseInt and Float.parseFloat)
@pytest.mark.parametrize("text, value", [
    (" 5 ", 5), ("+5", 5), ("-2147483648", 0x80000000), ("007", 7),
    ("1_000", None), ("0x10", None), ("", None), ("5.0", None), ("2147483648", None), ("- 5", None),
    ("\u0661\u0662", 12), ("\x0b42\x1f", 42), ("\u00a042", None), ("\U0001d7cf", None)])
def test_read_int_accepts_what_mars_accepts(text, value):
    sim = waiting_for(5)
    assert sim.provide_input(text) == (value is not None)
    if value is None:
        assert sim.state == "input_wait" and sim.registers[2] == 5
    else:
        assert sim.registers[2] == value


@pytest.mark.parametrize("text, bits", [
    ("2.5", 0x40200000), ("1e3", 0x447a0000), (".5", 0x3f000000), ("5.", 0x40a00000), ("-0", 0x80000000),
    ("1.5f", 0x3fc00000), ("1.5D", 0x3fc00000), ("0x1p3", 0x41000000), ("0x1p9999", 0x7f800000),
    ("NaN", 0x7fc00000), ("-Infinity", 0xff800000), ("1e99", 0x7f800000),
    ("1_0.5", None), ("nan", None), ("inf", None), ("infinity", None), ("NaNf", None), ("0x10", None),
    ("", None), ("f", None), (".", None), ("1e", None),
    ("\t2.5\x1f", 0x40200000), ("\u0661\u0662", None), ("\u00a042", None)])
def test_read_float_accepts_what_mars_accepts(text, bits):
    sim = waiting_for(6)
    assert sim.provide_input(text) == (bits is not None)
    assert sim.state == ("paused" if bits is not None else "input_wait")
    if bits is not None:
        assert sim.fpu.registers[0] == bits


def test_read_string_into_a_bad_buffer_is_an_address_error():
    sim = waiting_for(8, "li $a0, 0\nli $a1, 10")
    at = sim.pc
    assert sim.provide_input("abc")                 # the input is fine; the program's buffer is not
    state = sim.get_state()
    assert state["error"] == f"Runtime exception at 0x{at:08x}: address out of range 0x00000000"
    assert state["state"] == "error" and state["pc"] == at and not state["input_needed"]
    assert cause_code(state) == 5 and state["cp0"]["epc"] == at and state["cp0"]["badvaddr"] == 0
    state = sim.step_backward()                     # undoes the syscall, the input and the exception
    assert state["pc"] == at and cause_code(state) == 0 and state["cp0"]["epc"] == 0


def test_read_string_stores_the_characters_before_the_bad_address():
    sim = waiting_for(8, "li $a0, 0x103ffffe\nli $a1, 10")
    assert sim.provide_input("abc")
    assert sim.state == "error" and sim.coproc0.read_reg(8) == 0x10400000
    assert [sim.memory[a] for a in (0x103ffffe, 0x103fffff)] == [ord("a"), ord("b")]


def test_print_string_has_no_length_limit():
    text = "x" * 5000
    state = build(f'.data\ns: .asciiz "{text}"\n.text\nla $a0, s\nli $v0, 4\nsyscall').run()
    assert state["state"] == "finished" and state["output"] == text


def test_print_string_prints_bytes_above_127():
    state = build(".data\ns: .byte 65, 233, 66, 0\n.text\nla $a0, s\nli $v0, 4\nsyscall").run()
    assert state["state"] == "finished" and state["output"] == "A\u00e9B"


def test_print_string_without_a_nul_prints_up_to_the_end_of_its_segment():
    state = build("""
    li $a0, 0x103ffffe
    li $t0, 65
    sb $t0, 0($a0)
    sb $t0, 1($a0)
    li $v0, 4
    syscall
    """).run()
    assert state["output"] == "AA"
    assert state["error"].endswith(": address out of range 0x10400000")
    assert cause_code(state) == 4 and state["cp0"]["badvaddr"] == 0x10400000


def test_registers_start_with_the_values_mars_gives_them():
    # Probed with MARS 4.5: every other register, HI, LO and Cause start at 0
    sim = build("nop")
    regs = sim.registers
    assert regs[28] == 0x10008000 and regs[29] == 0x7fffeffc
    assert [r for i, r in enumerate(regs) if i not in (28, 29)] == [0] * 30
    cp0 = sim.get_state()["cp0"]
    assert cp0["status"] == 0x0000ff11
    assert cp0["cause"] == cp0["epc"] == cp0["badvaddr"] == 0


def test_div_remainder_has_sign_of_dividend():
    sim = build("div $t0, $t1")
    sim.registers[8] = (-7) & 0xFFFFFFFF
    sim.registers[9] = 2
    state = sim.step()
    assert state["lo"] == (-3) & 0xFFFFFFFF and state["hi"] == (-1) & 0xFFFFFFFF
    assert state["last_change"]["hi"] and state["last_change"]["lo"]


def test_store_negative_word_and_byte():
    sim = build("""
        li $t0, -2
        sw $t0, 0($sp)
        sb $t0, 4($sp)
        lw $t1, 0($sp)
        lbu $t2, 4($sp)
    """)
    state = sim.run()
    assert state["registers"][9] == 0xFFFFFFFE
    assert state["registers"][10] == 0xFE


# --------------------------------------------------------------------------- assembler sizing

def test_program_that_returns_to_text_after_data_runs_to_exit():
    sim = build("""
    .text
    main: li $t0, 1
          j done
    .data
    x:    .word 5
    .text
    done: la $t1, x
          lw $t2, 0($t1)
          li $v0, 10
          syscall
    """)
    state = sim.run(step_limit=100)
    assert state["state"] == "finished", state["error"]
    assert state["registers"][8] == 1     # $t0, set before the jump
    assert state["registers"][10] == 5    # $t2, loaded from x


def test_labels_after_single_instruction_li_and_forward_la():
    # 'li' that fits 16 bits is 1 instruction and 'la' of a forward label is always 2, even with a
    # zero low half; labels after them must not be shifted.
    assert assemble_hex("""
        li $t0, 3
    loop: addi $t0, $t0, -1
        bne $t0, $zero, loop
    """)[2] == "0x1500fffe"
    words = assemble_hex("""
    .text
        la $t1, val
        j end
        nop
    end: nop
    .data
    val: .word 7
    """)
    assert words == ["0x3c011001", "0x34290000", "0x08100004", "0x00000000", "0x00000000"]


# --------------------------------------------------------------------------- timing model

LOAD_USE = """
.data
x: .word 5
.text
    lui $t1, 0x1001
    lw $t0, 0($t1)
    add $t2, $t0, $t0
    nop
"""


def test_load_use_stall_with_forwarding():
    sim = build(LOAD_USE)
    for _ in range(4):
        state = sim.step()
    pipe = state["pipeline"]
    assert pipe["hazard"]["kind"] == "load-use" and pipe["hazard"]["reg"] == 8
    assert pipe["stages"]["ID"]["pc"] == TEXT_START + 8      # add waits in ID
    assert pipe["stages"]["EX"]["pc"] == TEXT_START + 4      # lw in EX
    state = sim.run()
    assert state["stats"]["stalls"] == 1
    add = [t for t in state["pipeline"]["trace"] if t["pc"] == TEXT_START + 8][0]
    assert add["stall"] == 1 and add["ex"] - add["id"] == 2


def test_raw_stalls_without_forwarding():
    sim = build(LOAD_USE, {"forwarding": False})
    state = sim.run()
    # lui -> lw ($t1) stalls 2, lw -> add ($t0) stalls 2
    assert state["stats"]["stalls"] == 4
    assert state["config"]["forwarding"] is False


def test_forwarding_paths_reported():
    sim = build("""
        addi $t0, $zero, 1
        addi $t1, $t0, 1
        nop
        nop
    """)
    for _ in range(4):
        state = sim.step()
    assert state["pipeline"]["cycle"] == 4
    assert state["pipeline"]["forwarding"] == [{"from": "EX/MEM", "to": "A", "reg": 8}]
    sim = build("""
        addi $t0, $zero, 1
        nop
        addi $t1, $t0, 1
        nop
        nop
    """)
    for _ in range(5):
        state = sim.step()
    assert state["pipeline"]["forwarding"] == [{"from": "MEM/WB", "to": "A", "reg": 8}]
    assert state["stats"]["stalls"] == 0


def test_mfhi_after_mul_waits_for_it():
    # mul writes HI and LO, so without forwarding an adjacent mfhi stalls as for any register
    sim = build("""
        mul $t2, $t0, $t1
        mfhi $t3
    """, {"forwarding": False})
    for _ in range(2):
        state = sim.step()
    assert state["stats"]["stalls"] == 2


LOOP3 = """
    li $t0, 3
loop:
    addi $t0, $t0, -1
    bne $t0, $zero, loop
"""


@pytest.mark.parametrize("predictor,mispredicts", [("not-taken", 2), ("taken", 1), ("1bit", 2), ("2bit", 2)])
def test_taken_branch_flush_counts(predictor, mispredicts):
    sim = build(LOOP3, {"predictor": predictor})
    state = sim.run()
    stats = state["stats"]
    assert stats["branches"] == 3 and stats["taken"] == 2
    assert stats["mispredicts"] == mispredicts
    assert stats["flushes"] == mispredicts
    # addi -> bne: the branch compares in ID, so even with forwarding each bne stalls 1 cycle
    assert stats["stalls"] == 3
    flushed = [t for t in state["pipeline"]["trace"] if t["flushed"]]
    assert len(flushed) == mispredicts
    assert all(t["id"] is None and t["wb"] is None for t in flushed)


def test_mispredict_snapshot_shows_flush_bubble():
    sim = build(LOOP3)
    for _ in range(4):
        state = sim.step()
    pipe = state["pipeline"]
    assert pipe["hazard"]["kind"] == "mispredict"
    assert pipe["stages"]["ID"] == {"pc": TEXT_START + 12, "word": 0, "bubble": True, "reason": "flush"}
    assert pipe["stages"]["EX"]["pc"] == TEXT_START + 8
    assert pipe["stages"]["MEM"]["bubble"] is True and pipe["stages"]["MEM"]["reason"] == "stall"
    assert pipe["stages"]["IF"]["pc"] == TEXT_START + 4


def test_jump_always_flushes_one_cycle():
    sim = build("""
        j skip
        nop
    skip:
        nop
    """)
    state = sim.run()
    assert state["stats"]["flushes"] == 1 and state["stats"]["mispredicts"] == 0
    assert state["stats"]["mix"]["jump"] == 1
    assert state["pipeline"]["hazard"]["kind"] == "jump"
    assert [t["flushed"] for t in state["pipeline"]["trace"]] == [False, True, False]
    assert state["stats"]["cycles"] == 7 and state["stats"]["cpi"] == 3.5


CACHE_LOOP = """
.data
arr: .word 1, 2, 3, 4, 5, 6, 7, 8
.text
    lui $t1, 0x1001          # arr
    li $t2, 8
    li $t3, 0
loop:
    lw $t4, 0($t1)
    add $t3, $t3, $t4
    addi $t1, $t1, 4
    addi $t2, $t2, -1
    bne $t2, $zero, loop
"""


def test_cache_hit_miss_counts_for_small_loop():
    sim = build(CACHE_LOOP)
    state = sim.run()
    assert state["registers"][11] == 36
    l1d = state["cache"]["l1d"]
    assert l1d["stats"]["accesses"] == 8
    assert l1d["stats"]["read_misses"] == 2 and l1d["stats"]["read_hits"] == 6
    assert l1d["stats"]["misses"] == 2 and l1d["stats"]["hits"] == 6
    assert l1d["recent"] == [False, True, True, True, False, True, True, True]
    assert [s["index"] for s in l1d["sets"]] == [0, 1]
    assert l1d["last"] == {"addr": DATA_START + 28, "kind": "read", "hit": True, "set": 1,
                           "tag": DATA_START >> 11, "offset": 12, "evicted": False}
    l1i = state["cache"]["l1i"]
    # 43 executed fetches + 7 squashed wrong-path fetches (bne mispredicted as not taken)
    assert l1i["stats"]["accesses"] == 50
    assert l1i["stats"]["misses"] == 3
    assert l1i["last"]["kind"] == "fetch"


def test_cache_write_back_marks_dirty_and_write_through_does_not():
    src = """
        li $t0, 5
        sw $t0, -8($sp)
        sw $t0, -4($sp)
    """
    state = build(src).run()
    l1d = state["cache"]["l1d"]
    assert l1d["stats"]["write_misses"] == 1 and l1d["stats"]["write_hits"] == 1
    way = [w for w in l1d["sets"][0]["ways"] if w["valid"]][0]
    assert way["dirty"] is True and way["lru"] == 0
    state = build(src, {"l1d": {"write_policy": "write-through"}}).run()
    way = [w for w in state["cache"]["l1d"]["sets"][0]["ways"] if w["valid"]][0]
    assert way["dirty"] is False


# --------------------------------------------------------------------------- undo exactness

UNDO_PROG = """
.data
arr: .word 1, 2, 3, 4
f:   .float 0.5
.text
    la $t1, arr
    l.s $f2, f
    li $t2, 4
loop:
    lw $t3, 0($t1)
    sw $t3, 32($t1)
    add.s $f2, $f2, $f2
    mult $t3, $t2
    addi $t1, $t1, 4
    addi $t2, $t2, -1
    bne $t2, $zero, loop
    j end
end:
    li $v0, 10
    syscall
"""


@pytest.mark.parametrize("config", [None, {"forwarding": False, "predictor": "2bit",
                                           "l1d": {"size": 64, "block": 16, "assoc": 1}}])
def test_step_backward_restores_stats_cache_fpu_exactly(config):
    sim = build(UNDO_PROG, config)
    snapshots = [sim.get_state()]
    while sim.state not in ("finished", "error"):
        snapshots.append(sim.step())
    assert sim.state == "finished"
    assert snapshots[-1]["stats"]["instructions"] == len(snapshots) - 1
    # Walk all the way back, comparing the complete state JSON at every point
    for expected in reversed(snapshots[:-1]):
        assert sim.step_backward() == expected
    assert sim.get_state()["history_depth"] == 0
    # ...and forward again reproduces the same states
    for expected in snapshots[1:]:
        assert sim.step() == expected


PRINTS_A_LOT = """
.data
text: .asciiz "0123456789abcdefghi\\n"
.text
      li $s0, 40
loop: la $a0, text
      li $v0, 4
      syscall
      addi $s0, $s0, -1
      bnez $s0, loop
      li $v0, 10
      syscall
"""


def test_the_console_keeps_the_end_of_a_long_output(monkeypatch):
    monkeypatch.setattr(run_loop, "CONSOLE_LIMIT", 200)
    sim = build(PRINTS_A_LOT)
    snapshots, printed = [sim.get_state()], ""
    while sim.state not in ("finished", "error"):
        snapshots.append(sim.step())
        printed += (sim.retired.env or {}).get("out", "")
    text = "0123456789abcdefghi\n" * 40
    assert printed == text          # the trace has all of it
    for state in snapshots:
        shown, dropped = state["output"], state["output_dropped"]
        assert len(shown) <= 200 and text[dropped:].startswith(shown) and (dropped == 0 or len(shown) >= 180)
    assert (len(shown), dropped) == (200, 600)
    for expected in reversed(snapshots[:-1]):
        assert sim.step_backward() == expected


def test_one_text_longer_than_the_console_leaves_its_end(monkeypatch):
    monkeypatch.setattr(run_loop, "CONSOLE_LIMIT", 10)
    sim = build(PRINTS_A_LOT)
    states = [sim.step() for _ in range(5)]
    assert (states[-1]["output"], states[-1]["output_dropped"]) == ("bcdefghi\n", 11)
    assert sim.step_backward()["output"] == "" and sim.get_state()["output_dropped"] == 0
    assert sim.step() == states[-1]


def test_caches_of_decoded_words_are_bounded(monkeypatch):
    caches = machine._SEMANTIC_CACHE, timing_model.decoder(MODULE).cache
    for module, cache in zip((machine, timing_model), caches):
        monkeypatch.setattr(module, "CACHE_LIMIT", 8)
        cache.clear()
    sim = build("\n".join(f"addiu $t0, $t0, {n}" for n in range(50)))
    state = sim.run()
    assert state["registers"][8] == sum(range(50))
    assert all(0 < len(cache) <= 8 for cache in caches)


def test_config_change_replays_trace_and_keeps_undo_consistent():
    target_cfg = {"forwarding": False, "predictor": "1bit", "l1d": {"assoc": 1}, "l1i": {"block": 32}}
    sim = build(UNDO_PROG)
    for _ in range(15):
        sim.step()
    result = sim.apply_config(target_cfg)
    assert result["replayed"] is True
    fresh = build(UNDO_PROG, target_cfg)
    for _ in range(15):
        fresh.step()
    keys = ("pipeline", "stats", "cache", "config")
    assert {k: sim.get_state()[k] for k in keys} == {k: fresh.get_state()[k] for k in keys}
    for _ in range(3):
        a, b = sim.step_backward(), fresh.step_backward()
        assert {k: a[k] for k in keys} == {k: b[k] for k in keys}


def test_config_validation():
    sim = MipsSimulator()
    for bad in ({"l1d": {"size": 3000}}, {"l1d": {"assoc": 3}}, {"l1i": {"block": 2}},
                {"predictor": "oracle"}, {"forwarding": "yes"}, {"bogus": 1},
                {"l1i": {"write_policy": "write-back"}}, {"l1d": {"block": 8192}},
                {"branch_stage": "WB"}, {"branch_stage": None}, {"ex_cycles": 4}, {"ex_cycles": {"add": 2}},
                {"ex_cycles": {"divide": 0}}, {"ex_cycles": {"divide": 101}}, {"ex_cycles": {"multiply": True}},
                {"l1d": {"replacement": "LRU"}}, {"l1i": {"miss_penalty": -1}}, {"l1d": {"miss_penalty": 1001}},
                {"l1d": {"miss_penalty": 2.5}}, {"l1d": None}, {"predictor": []}, [], None):
        with pytest.raises(ConfigError):
            sim.apply_config(bad)
    assert sim.config == default_config()
    sim.apply_config({"ex_cycles": {"divide": 35}, "l1d": {"miss_penalty": 1000, "replacement": "fifo"}})
    assert sim.config["ex_cycles"] == {"multiply": 1, "divide": 35}
    assert sim.config["l1d"]["size"] == 4096 and sim.config["l1i"]["miss_penalty"] == 0


# --------------------------------------------------------------------------- state JSON contract

TOP_KEYS = {"isa", "pc", "registers", "hi", "lo", "state", "error", "exit_code", "output", "input_needed",
            "memory_view", "steps", "history_depth", "input_kind", "last_change", "cp0", "fpu",
            "pipeline", "stats", "cache", "config"}
CACHE_STAT_KEYS = {"accesses", "hits", "misses", "evictions", "read_hits", "read_misses",
                   "write_hits", "write_misses"}


def check_contract(state):
    assert TOP_KEYS <= set(state)
    assert state["isa"] == "mips32"
    json.dumps(state)
    assert set(state["last_change"]) == {"pc_from", "registers", "old_registers", "fpu", "hi", "lo", "memory"}
    assert set(state["cp0"]) == {"status", "cause", "epc", "badvaddr", "count", "compare"}
    assert len(state["fpu"]["registers"]) == 32 and isinstance(state["fpu"]["fcc"], bool)
    pipe = state["pipeline"]
    assert set(pipe) == {"cycle", "stages", "forwarding", "hazard", "trace"}
    assert set(pipe["stages"]) == {"IF", "ID", "EX", "MEM", "WB"}
    for slot in pipe["stages"].values():
        assert slot is None or set(slot) == {"pc", "word", "bubble", "reason"}
    assert set(pipe["hazard"]) == {"kind", "reg", "text"}
    assert pipe["hazard"]["kind"] in (None, "load-use", "raw", "branch", "jump", "mispredict")
    for fw in pipe["forwarding"]:
        assert set(fw) == {"from", "to", "reg"}
    assert len(pipe["trace"]) <= 12
    for t in pipe["trace"]:
        assert set(t) == {"seq", "pc", "word", "flushed", "if", "id", "ex", "mem", "wb", "stall"}
    stats = state["stats"]
    assert set(stats) == {"instructions", "cycles", "cpi", "stalls", "flushes", "branches", "taken",
                          "mispredicts", "mix", "hot"}
    assert set(stats["mix"]) == {"alu", "load", "store", "branch", "jump", "muldiv", "fp", "syscall", "other"}
    assert len(stats["hot"]) <= 10
    for h in stats["hot"]:
        assert set(h) == {"pc", "count", "cycles", "stall"}
    for name in ("l1d", "l1i"):
        cache = state["cache"][name]
        assert set(cache) == {"stats", "sets", "last", "recent"}
        assert set(cache["stats"]) == CACHE_STAT_KEYS
        assert len(cache["sets"]) <= 64 and len(cache["recent"]) <= 64
        for s in cache["sets"]:
            assert set(s) == {"index", "ways"}
            for w in s["ways"]:
                assert set(w) == {"valid", "dirty", "tag", "lru"}
        if cache["last"] is not None:
            assert set(cache["last"]) == {"addr", "kind", "hit", "set", "tag", "offset", "evicted"}
    cfg = state["config"]
    assert set(cfg) == {"forwarding", "predictor", "branch_stage", "ex_cycles", "l1d", "l1i"}
    assert set(cfg["ex_cycles"]) == {"multiply", "divide"}
    assert set(cfg["l1i"]) == {"size", "block", "assoc", "replacement", "miss_penalty"}
    assert set(cfg["l1d"]) == set(cfg["l1i"]) | {"write_policy"}


def test_state_contract_before_load():
    state = MipsSimulator().get_state()
    check_contract(state)
    assert state["state"] == "idle" and state["steps"] == 0 and state["history_depth"] == 0
    assert state["input_kind"] is None
    assert state["last_change"] == {"pc_from": None, "registers": [], "old_registers": {}, "fpu": [],
                                    "hi": False, "lo": False, "memory": []}
    assert state["pipeline"]["cycle"] == 0 and state["pipeline"]["trace"] == []
    assert all(v is None for v in state["pipeline"]["stages"].values())
    assert state["stats"]["cpi"] is None and state["stats"]["instructions"] == 0
    assert state["cache"]["l1d"]["sets"] == [] and state["cache"]["l1d"]["last"] is None


def test_state_contract_after_execution():
    sim = build(UNDO_PROG)
    for _ in range(12):
        state = sim.step()
        check_contract(state)
    assert state["steps"] == 12 and state["history_depth"] == 12
    sim = build("""
        li $t0, 7
        sw $t0, 0($sp)
    """)
    sim.step()
    state = sim.step()
    lc = state["last_change"]
    assert lc["pc_from"] == TEXT_START + 4
    assert lc["memory"] == [{"addr": 0x7FFFEFFC, "size": 4, "old": 0, "new": 7}]
    state = sim.step_backward()
    assert state["last_change"]["registers"] == [8] and state["last_change"]["old_registers"] == {"8": 0}


# --------------------------------------------------------------------------- run streaming

class FakeClock:
    def __init__(self, tick=0.001):
        self.t, self.tick = 0.0, tick

    def __call__(self):
        self.t += self.tick
        return self.t


INFINITE = """
    li $t0, 0
loop:
    addi $t0, $t0, 1
    j loop
"""


def test_throttled_run_emits_at_most_every_interval_and_final_state():
    sim = build(INFINITE)
    states = list(sim.yield_state(5000, min_interval=0.05, clock=FakeClock()))
    # 5000 steps at 1 ms each = 5 s -> at most ~100 intermediate states plus the final one
    assert 50 <= len(states) <= 102
    assert all(s["state"] == "running" for s in states[:-1])
    assert states[-1]["state"] == "paused" and "Maximum simulation steps" in states[-1]["error"]


def test_throttled_run_always_emits_final_state():
    frozen = lambda: 0.0
    sim = build("li $v0, 10\nsyscall")
    assert [s["state"] for s in sim.yield_state(min_interval=0.05, clock=frozen)] == ["finished"]
    sim = build("li $v0, 5\nsyscall")
    states = list(sim.yield_state(min_interval=0.05, clock=frozen))
    assert [s["state"] for s in states] == ["input_wait"] and states[0]["input_kind"] == "int"
    sim = build("li $t0, 1\naddu $t0, $t0, $t0\nbreak")
    assert [s["state"] for s in sim.yield_state(min_interval=0.05, clock=frozen)] == ["error"]


def test_throttled_run_stops_at_breakpoint_and_on_pause():
    sim = build(INFINITE)
    sim.breakpoints = {TEXT_START + 8}
    states = list(sim.yield_state(10000, min_interval=0.05, clock=lambda: 0.0))
    assert len(states) == 1 and states[0]["state"] == "paused" and states[0]["pc"] == TEXT_START + 8
    sim.breakpoints = set()

    sim = build(INFINITE)
    idle = 0
    for state in sim.yield_state(100000, min_interval=10.0, clock=FakeClock(), idle_interval=0.005):
        if state is None:
            idle += 1
            if idle == 3:
                sim.request_pause()
    assert state["state"] == "paused" and state["error"] is None
    assert idle == 3 and sim.steps_executed < 100


def test_step_takes_a_count_and_stops_early():
    sim = build(INFINITE)
    sim.breakpoints = {TEXT_START + 8}
    state = sim.step(7)
    assert state["steps"] == 7 and state["state"] == "paused"       # breakpoints are for runs
    assert build("li $t0, 1\nli $v0, 5\nsyscall\nnop").step(50)["state"] == "input_wait"
    sim = build("li $v0, 10\nsyscall\nnop")
    assert sim.step(50)["state"] == "finished" and sim.steps_executed == 2
    assert sim.step(50)["steps"] == 2                               # nothing runs after the end


# --------------------------------------------------------------------------- REST endpoints

@pytest.fixture
def client():
    from backend import app as app_module
    app_module.simulator.reset()
    app_module.simulator.config = default_config()
    app_module.simulator.reset()
    app_module.simulator.breakpoints = set()
    with app_module.app.test_client() as c:
        yield c
    app_module.simulator.config = default_config()
    app_module.simulator.reset()


def load_via_api(client, src):
    asm = client.post("/api/assemble", json={"assembly": src}).get_json()
    assert not asm["errors"], asm["errors"]
    resp = client.post("/api/simulate/load", json={"machine_code": asm["machine_code"],
                                                    "data_segment": asm["data_segment"]})
    assert resp.status_code == 200
    return resp.get_json()


def test_cors_allows_both_frontend_origins(client):
    for origin in ("http://localhost:3000", "http://127.0.0.1:3000"):
        resp = client.get("/api/ping", headers={"Origin": origin})
        assert resp.headers.get("Access-Control-Allow-Origin") == origin
    resp = client.get("/api/ping", headers={"Origin": "http://example.com"})
    assert "Access-Control-Allow-Origin" not in resp.headers


def test_other_websites_cannot_drive_the_machine(client):
    program = client.post("/api/assemble", json={"assembly": ".text\nmain: li $t0, 1\n li $t0, 2\n"}).get_json()
    client.post("/api/simulate/load", json=program)
    # A browser sends these for any page without asking first, because they have no JSON body
    for route in ("step", "run", "pause", "step_backward", "reset"):
        assert client.post(f"/api/simulate/{route}", headers={"Origin": "http://example.com"}).status_code == 403
    assert client.post("/api/simulate/step", headers={"Origin": "null"}).status_code == 403
    state = client.get("/api/simulate/state").get_json()
    assert (state["state"], state["steps"]) == ("loaded", 0)
    # The app itself, and a client that is not a browser
    assert client.post("/api/simulate/step", headers={"Origin": "http://localhost:3000"}).get_json()["steps"] == 1
    assert client.post("/api/simulate/step").get_json()["steps"] == 2


def test_only_this_machines_names_are_answered(client):
    for host, status in (("localhost:5001", 200), ("127.0.0.1:5001", 200), ("example.com", 400), ("example.com:5001", 400)):
        assert client.get("/api/simulate/state", headers={"Host": host}).status_code == status, host


def test_the_socket_accepts_the_same_origins(client):
    def connect(origin):
        return client.get("/socket.io/?EIO=4&transport=polling", headers={"Origin": origin}).status_code

    assert connect("http://localhost:3000") == connect("http://127.0.0.1:3000") == 200
    assert connect("http://example.com") == 400


def test_config_endpoint_get_post_and_validation(client):
    assert client.get("/api/simulate/config").get_json() == default_config()
    load_via_api(client, LOOP3)
    client.post("/api/simulate/step", json={})
    client.post("/api/simulate/step", json={})
    resp = client.post("/api/simulate/config", json={"predictor": "taken", "l1d": {"assoc": 4}})
    body = resp.get_json()
    assert resp.status_code == 200
    assert body["replayed"] is True and "replayed 2" in body["message"]
    assert body["config"]["predictor"] == "taken" and body["config"]["l1d"]["assoc"] == 4
    assert body["config"]["l1d"]["size"] == 4096           # untouched fields kept
    assert body["stats"]["instructions"] == 2 and body["state"] == "paused"
    assert client.get("/api/simulate/config").get_json()["predictor"] == "taken"
    # wrapped form is accepted too
    resp = client.post("/api/simulate/config", json={"config": {"forwarding": False}})
    assert resp.status_code == 200 and resp.get_json()["config"]["forwarding"] is False
    for bad in ({"l1d": {"size": 1000}}, {"l1i": {"assoc": 3}}, {"predictor": "x"}, {"nope": True},
                {"forwarding": 1}):
        resp = client.post("/api/simulate/config", json=bad)
        assert resp.status_code == 400 and "error" in resp.get_json()
    assert client.get("/api/simulate/config").get_json()["forwarding"] is False


def test_memory_window_endpoint(client):
    load_via_api(client, """
    .data
    w: .word 0x11223344, -1, 7
    .text
    nop
    """)
    body = client.get("/api/simulate/memory?addr=0x10010002&words=3").get_json()
    assert body == {"base": DATA_START, "words": [0x11223344, 0xFFFFFFFF, 7]}
    body = client.get(f"/api/simulate/memory?addr={DATA_START + 4}&words=1").get_json()
    assert body == {"base": DATA_START + 4, "words": [0xFFFFFFFF]}
    assert len(client.get("/api/simulate/memory?addr=0&words=256").get_json()["words"]) == 256
    for query in ("addr=zz&words=4", "addr=0&words=0", "addr=0&words=257", "addr=-4&words=1", "words=4"):
        assert client.get(f"/api/simulate/memory?{query}").status_code == 400


def test_pipeline_endpoint(client):
    assert client.get("/api/simulate/pipeline?cycle=1").status_code == 400
    load_via_api(client, LOOP3)
    shown = client.post("/api/simulate/step", json={"count": 3}).get_json()["pipeline"]
    assert client.get(f"/api/simulate/pipeline?cycle={shown['cycle']}").get_json() == shown
    first = client.get("/api/simulate/pipeline?cycle=1")
    assert first.status_code == 200 and first.get_json()["stages"]["IF"]["pc"] == TEXT_START
    for query in ("", "?cycle=", "?cycle=x", "?cycle=0", "?cycle=99"):
        resp = client.get(f"/api/simulate/pipeline{query}")
        assert resp.status_code == 400 and "cycle" in resp.get_json()["error"].lower()


def test_run_endpoint_streams_throttled_updates_and_final_state(client):
    import time
    from backend import app as app_module
    sock = app_module.socketio.test_client(app_module.app)
    try:
        load_via_api(client, INFINITE)
        sock.get_received()
        start = time.monotonic()
        assert client.post("/api/simulate/run", json={}).status_code == 200
        assert client.get("/api/simulate/state").get_json()["state"] == "running"
        app_module.socketio.sleep(0.6)
        client.post("/api/simulate/pause", json={})
        app_module.socketio.sleep(0.2)
        elapsed = time.monotonic() - start
        updates = [e["args"][0] for e in sock.get_received() if e["name"] == "state_update"]
        assert 2 <= len(updates) <= elapsed / 0.05 + 3
        assert updates[-1]["state"] == "paused" and updates[-1]["steps"] > 0
        assert all(u["state"] == "running" for u in updates[:-1])
        check_contract(updates[-1])
    finally:
        sock.disconnect()


@pytest.fixture
def pushed(client):
    """Waits for the pushed states to stop, then returns those that arrived since the last call."""
    from backend import app as app_module
    sock = app_module.socketio.test_client(app_module.app)

    def states(seconds=0.3):
        app_module.socketio.sleep(seconds)
        return [e["args"][0] for e in sock.get_received() if e["name"] == "state_update"]

    yield states
    sock.disconnect()


def test_loading_during_a_run_leaves_one_loop_stepping(client, pushed):
    load_via_api(client, INFINITE)
    client.post("/api/simulate/run", json={})
    pushed(0.1)
    load_via_api(client, INFINITE)
    client.post("/api/simulate/run", json={"steps": 3000})
    last = pushed(1.0)[-1]
    assert last["state"] == "paused" and last["steps"] == 3000


def test_no_running_state_is_sent_after_pause_has_answered(client, pushed, monkeypatch):
    from backend import app as app_module
    advance, taken = app_module.session.advance, threading.Event()

    def slow_advance(run):      # leaves time for a request between taking a state and sending it
        state = advance(run)
        if state is not None and state["state"] == "running":
            taken.set()
            time.sleep(0.2)
        return state

    monkeypatch.setattr(app_module.session, "advance", slow_advance)
    load_via_api(client, INFINITE)
    client.post("/api/simulate/run", json={})
    assert taken.wait(5)
    assert client.post("/api/simulate/pause", json={}).get_json()["state"] == "paused"
    pushed(0)
    assert "running" not in [state["state"] for state in pushed(0.5)]


def test_pause_replies_with_the_paused_state_and_every_state_names_its_run(client, pushed):
    load_via_api(client, INFINITE)
    run = client.post("/api/simulate/run", json={}).get_json()["run"]
    states = pushed(0.15)
    paused = client.post("/api/simulate/pause", json={}).get_json()
    assert paused["state"] == "paused" and paused["steps"] > 0
    states += pushed()          # the program ran on until the pause, so a running state may come first
    assert states[-1] == paused
    assert all(s["state"] == "running" for s in states[:-1])
    assert run and {s["run"] for s in states} == {run}


def test_a_state_that_cannot_be_sent_ends_the_run(client, pushed, monkeypatch):
    from backend import app as app_module
    emit, failures = app_module.socketio.emit, [OSError("cannot send")]

    def emit_failing_once(*args):
        if failures:
            raise failures.pop()
        emit(*args)

    monkeypatch.setattr(app_module.socketio, "emit", emit_failing_once)
    load_via_api(client, INFINITE)
    client.post("/api/simulate/run", json={})
    states = pushed(0.4)
    assert [s["state"] for s in states] == ["error"] and "cannot send" in states[0]["error"]
    assert client.get("/api/simulate/state").get_json()["state"] == "error"


def test_step_endpoint_takes_a_count(client):
    load_via_api(client, INFINITE)
    assert client.post("/api/simulate/step", json={"count": 25}).get_json()["steps"] == 25
    assert client.post("/api/simulate/step").get_json()["steps"] == 26       # no body: one step
    assert client.post("/api/simulate/step", json={"count": 0}).status_code == 400


def test_state_endpoint_matches_contract(client):
    check_contract(client.get("/api/simulate/state").get_json())
    load_via_api(client, UNDO_PROG)
    for _ in range(5):
        state = client.post("/api/simulate/step", json={}).get_json()
    check_contract(state)
    back = client.post("/api/simulate/step_backward", json={}).get_json()
    assert back["steps"] == 4 and back["history_depth"] == 4


def test_provide_input_endpoint_accepts_a_retry_after_rejected_read_int(client):
    load_via_api(client, """
        li $v0, 5
        syscall
    """)
    client.post("/api/simulate/step")
    assert client.post("/api/simulate/step").get_json()["state"] == "input_wait"

    resp = client.post("/api/simulate/provide_input", json={"input_data": "abc"})
    body = resp.get_json()
    assert body["state"] == "input_wait" and body["registers"][2] == 5
    assert body["error"] == '"abc" is not an integer. Enter an integer.'

    resp = client.post("/api/simulate/provide_input", json={"input_data": "42"})
    body = resp.get_json()
    assert resp.status_code == 200
    assert body["state"] == "paused" and body["error"] is None
    assert body["registers"][2] == 42


HELPER_ABOVE_MAIN = """
    .data
    msg: .asciiz "main ran"
    .text
    .globl main
    helper:
        li $v0, 4
        syscall
        jr $ra
    main:
        la $a0, msg
        jal helper
        li $v0, 10
        syscall
"""


def test_execution_starts_at_a_global_main():
    result = MipsAssembler().assemble(HELPER_ABOVE_MAIN)
    assert not result["errors"], result["errors"]
    main = result["entry_point"]
    assert main == TEXT_START + 12
    sim = MipsSimulator()
    assert sim.load_program([m["hex"] for m in result["machine_code"]], result["data_segment"], entry_point=main)
    assert sim.get_state()["pc"] == main
    state = sim.run()
    assert state["state"] == "finished" and state["output"] == "main ran", state["error"]
    while sim.history:
        state = sim.step_backward()
    assert state["pc"] == main                                  # back at main, not the first instruction


@pytest.mark.parametrize("words, data, entry, message", [
    (["0x24030007", "0x123456789"], "", None, "Word 2 of the machine code is not a 32-bit hex number: '0x123456789'"),
    (["zz"], "", None, "Word 1 of the machine code is not a 32-bit hex number: 'zz'"),
    (["-1"], "", None, "Word 1 of the machine code is not a 32-bit hex number: '-1'"),
    (["0x24030007"], "abc", None, "The data segment is not a string of hex bytes"),
    (["0x24030007"], "", TEXT_START + 4, "Entry point 0x00400004 is not the address of a loaded instruction"),
    (["0x24030007"], "", TEXT_START + 2, "Entry point 0x00400002 is not the address of a loaded instruction"),
    (["0x24030007"], "", TEXT_START - 4, "Entry point 0x003ffffc is not the address of a loaded instruction"),
    ([], "", TEXT_START, "Entry point 0x00400000 is not the address of a loaded instruction"),
])
def test_a_program_that_cannot_be_loaded_leaves_the_machine_as_it_was(words, data, entry, message):
    sim = MipsSimulator()
    assert sim.load_program(["0x24020005", "0x24040001"], "2a000000")
    sim.step()
    before, memory = sim.get_state(), dict(sim.memory)
    with pytest.raises(LoadError, match=re.escape(message)):
        sim.load_program(words, data, entry_point=entry)
    assert sim.get_state() == before and dict(sim.memory) == memory
    assert sim.step()["registers"][4] == 1


@pytest.mark.parametrize("path", ["assemble", "disassemble", "simulate/load", "simulate/provide_input"])
@pytest.mark.parametrize("body, content_type", [("not json", "application/json"), ("", "application/json"), ("{}", "text/plain")])
def test_a_body_that_is_not_json_is_refused(client, path, body, content_type):
    resp = client.post(f"/api/{path}", data=body, content_type=content_type)
    answer = resp.get_json()
    message = answer["error"] if path.startswith("simulate") else answer["errors"][0]["message"]
    assert (resp.status_code, message) == (400, "The request's body must be JSON, sent as application/json.")


@pytest.mark.parametrize("path", ["assemble", "disassemble", "simulate/load", "simulate/provide_input", "simulate/step", "simulate/config"])
def test_a_body_that_is_too_large_is_refused(client, monkeypatch, path):
    monkeypatch.setitem(client.application.config, "MAX_CONTENT_LENGTH", 1 << 20)
    resp = client.post(f"/api/{path}", json={"assembly": " " * (1 << 20)})
    answer = resp.get_json()
    message = answer["errors"][0]["message"] if path.endswith("assemble") else answer["error"]
    assert (resp.status_code, message) == (413, "The request is larger than 1 MB.")


def test_zeros_of_the_data_segment_take_no_memory():
    sim = MipsSimulator()
    sim.load_program(["0x00000000"], "00" * 100_000 + "2a")
    assert len(sim.memory) < 100
    assert sim.read_memory(DATA_START + 99_999, 1) == 0 and sim.read_memory(DATA_START + 100_000, 1) == 42


def test_load_route_starts_at_the_entry_point(client):
    asm = client.post("/api/assemble", json={"assembly": HELPER_ABOVE_MAIN}).get_json()
    assert asm["entry_point"] == TEXT_START + 12
    resp = client.post("/api/simulate/load", json={"machine_code": asm["machine_code"], "data_segment": asm["data_segment"],
                                                    "entry_point": asm["entry_point"]})
    assert resp.status_code == 200 and resp.get_json()["pc"] == TEXT_START + 12
    resp = client.post("/api/simulate/load", json={"machine_code": asm["machine_code"], "data_segment": asm["data_segment"]})
    assert resp.get_json()["pc"] == TEXT_START                    # without it, the first instruction


@pytest.mark.parametrize("imm", ["-1", "0xffff", "65535"])
def test_sltiu_sign_extends_its_immediate_and_compares_unsigned(imm):
    src = f"li $t1, 5\nsltiu $t0, $t1, {imm}\nsltiu $t2, $t1, 3\n"
    assert assemble_hex(src)[1] == "0x2d28ffff"
    assert MipsDisassembler().disassemble(["0x2d28ffff"])["assembly_code"] == "sltiu $t0, $t1, -1"
    sim = build(src)
    sim.run()
    assert sim.registers[8] == 1     # 5 < 0xffffffff unsigned
    assert sim.registers[10] == 0


# --------------------------------------------------------------------------- MARS pseudo-instructions

def branch_taken(branch, t0):
    """Runs one branch with $t0 = t0; the branch's target is 'yes'."""
    state = build(f"li $t0, {t0}\n{branch}\nj done\nyes: li $t1, 1\ndone: nop\n").run()
    assert state["state"] == "finished", state["error"]
    return state["registers"][9] == 1


@pytest.mark.parametrize("branch, t0, taken", [
    ("blt $t0, 0, yes", -1, True), ("bltu $t0, 0, yes", -1, False), ("bltu $t0, -1, yes", 0, True),
    ("bge $t0, 5, yes", 5, True), ("bgeu $t0, -100, yes", -1, True), ("bgeu $t0, -100, yes", 5, False),
    ("bgt $t0, 100000, yes", 100001, True), ("bgt $t0, 100000, yes", 100000, False),
    ("bgt $t0, -100, yes", -99, True), ("bgtu $t0, 100000, yes", -1, True), ("bgtu $t0, -100, yes", 7, False),
    ("ble $t0, 100000, yes", 100000, True), ("ble $t0, 100000, yes", 100001, False),
    ("ble $t0, -100, yes", -100, True), ("ble $t0, -100, yes", -99, False),
    ("bleu $t0, -100, yes", 5, True), ("bleu $t0, 100000, yes", -1, False),
    ("beq $t0, -100, yes", -100, True), ("bne $t0, 100000, yes", 100000, False),
    ("bltu $t0, $zero, yes", 5, False), ("bgeu $t0, $zero, yes", 5, True),
    ("beqz $t0, yes", 0, True), ("beqz $t0, yes", 3, False), ("bnez $t0, yes", 3, True), ("b yes", 0, True),
])
def test_pseudo_branches_compare_like_mars(branch, t0, taken):
    assert branch_taken(branch, t0) == taken


def test_abs_neg_negu_not():
    state = build("""
        li $t3, -5
        abs $t2, $t3
        neg $t4, $t3
        negu $t5, $t3
        not $t6, $t3
        li $t3, 0x80000000
        abs $t7, $t3
        negu $s0, $t3
    """).run()
    r = state["registers"]
    assert state["state"] == "finished", state["error"]
    assert (r[10], r[12], r[13], r[14]) == (5, 5, 5, 4)
    assert r[15] == r[16] == 0x80000000            # abs and negu of the most negative word do not trap


def test_neg_of_the_most_negative_word_overflows():
    state = build("li $t3, 0x80000000\nneg $t2, $t3").run()
    assert state["error"].endswith("arithmetic overflow") and cause_code(state) == 12


def test_three_operand_div_and_rem():
    state = build("""
        li $t3, -7
        li $t4, 2
        div $t2, $t3, $t4
        rem $t5, $t3, $t4
        divu $t6, $t3, 2
        remu $t7, $t3, 2
        div $s0, $t3, 100000
        rem $s1, $t3, 100000
    """).run()
    r = state["registers"]
    assert state["state"] == "finished", state["error"]
    assert r[10] == (-3) & 0xFFFFFFFF and r[13] == (-1) & 0xFFFFFFFF
    assert r[14] == 0x7FFFFFFC and r[15] == 1
    assert r[16] == 0 and r[17] == (-7) & 0xFFFFFFFF


def test_three_operand_div_by_a_zero_register_runs_break():
    state = build("li $t3, 7\ndiv $t2, $t3, $zero\nli $v0, 10\nsyscall").run()
    assert state["error"] == "Runtime exception at 0x00400008: break instruction executed; no code given."
    assert cause_code(state) == 9


# --------------------------------------------------------------------------- address operands

def test_loads_and_stores_through_labels():
    state = build("""
    .data
    value:  .word 41
    array:  .word 1, 2, 3, 4
    bytes:  .byte 7, -8, 9
    single: .float 2.5
    .text
        lw   $t0, value
        addi $t0, $t0, 1
        sw   $t0, value
        lw   $s0, value
        li   $t1, 4
        lw   $s1, array($t1)
        lw   $s2, array+12
        li   $t2, 99
        sw   $t2, array+8($zero)
        lw   $s3, array+8
        li   $t3, 1
        lb   $s4, bytes($t3)
        lbu  $s5, bytes+1
        l.s  $f0, single
        s.s  $f0, array
        lw   $s6, array
        lw   $s7, 0x10010000
    """).run()
    r = state["registers"]
    assert state["state"] == "finished", state["error"]
    assert (r[16], r[17], r[18], r[19]) == (42, 2, 4, 99)
    assert r[20] == (-8) & 0xFFFFFFFF and r[21] == 0xF8
    assert r[22] == float_to_bits32(2.5) and r[23] == 42


def test_forward_referenced_data_label_after_text_keeps_later_labels_right():
    # lw label($reg) is three instructions; the label is only known once .data has been read
    words = assemble_hex("""
    .text
        lw   $t0, later($t1)
        j    end
        nop
    end: nop
    .data
    later: .word 7
    """)
    assert words[:3] == ["0x3c011001", "0x00290821", "0x8c280000"]
    assert words[3] == "0x08100005"                 # j end: end is the sixth word


def test_jump_table_of_labels_dispatches():
    state = build("""
    .data
    table: .word zero, one, two
    .text
        li   $t0, 2
        sll  $t0, $t0, 2
        lw   $t1, table($t0)
        jr   $t1
    zero: li $v1, 10
        j    done
    one:  li $v1, 11
        j    done
    two:  li $v1, 12
    done: nop
    """).run()
    assert state["state"] == "finished", state["error"]
    assert state["registers"][3] == 12


@pytest.mark.parametrize("length, line, stored", [
    (10, "world", b"world\n\0"),     # room for the newline MARS adds
    (6, "world", b"world\0"),        # exactly $a1 - 1 characters: no room for it
    (5, "world", b"worl\0"),
    (10, "", b"\n\0"),
    (1, "world", b"\0"),
    (0, "world", b""),               # nothing is stored
])
def test_read_string_stores_like_mars(length, line, stored):
    sim = build(f"""
    .data
    buf: .word -1, -1, -1
    .text
        li   $v0, 8
        la   $a0, buf
        li   $a1, {length}
        syscall
    """)
    assert sim.run()["state"] == "input_wait"
    assert sim.provide_input(line)
    state = sim.run()
    assert state["state"] == "finished", state["error"]
    assert bytes(sim.memory.get(DATA_START + i, 0) for i in range(12)) == stored + b"\xff" * (12 - len(stored))
    assert state["output"].endswith(line + "\n")      # the console echo ends the line


def test_constant_operands_set_and_rotate_compute_what_mars_does():
    # Expected values are what MARS 4.5 prints for the same program
    state = build("""
        li   $t2, -7
        li   $t3, 0x12345678
        add  $s0, $t2, 1
        addu $s1, $t2, -1
        sub  $s2, $t2, 100000
        subu $s3, $t2, 40000
        mul  $s4, $t2, 4
        mul  $s5, $t2, 100000
        mulu $s6, $t2, 3
        andi $s7, $t3, 0xFFFF0000
        move $t4, $t3
        ori  $t4, 0xFF
        xori $t5, $t3, -1
        addi $t6, $t2, 40000
        subi $t7, $t2, 3
        seq  $t8, $t2, -7
        sne  $t9, $t2, -7
        sge  $a1, $t2, -8
        sgeu $a2, $t2, 5
        sgt  $a3, $t2, $t3
        sgtu $v1, $t2, $t3
        sle  $k0, $t2, -7
        sleu $k1, $t3, 0x12345678
        rol  $gp, $t3, 4
        li   $t0, 8
        ror  $fp, $t3, $t0
    """).run()
    assert state["state"] == "finished", state["error"]
    regs = [16, 17, 18, 19, 20, 21, 22, 23, 12, 13, 14, 15, 24, 25, 5, 6, 7, 3, 26, 27, 28, 30]
    got = [state["registers"][r] - (1 << 32) if state["registers"][r] & 0x80000000 else state["registers"][r] for r in regs]
    assert got == [-6, -8, -100007, -40007, -28, -700000, -21, 305397760, 305420031, -305419897, 39993, -10,
                   1, 0, 1, 1, 0, 1, 1, 1, 591751041, 2014458966]


# Operand bits, high word first for doubles, and the NaN MARS 4.5 stores for each result
@pytest.mark.parametrize("operation, a, b", [
    ("sub", "inf", "inf"), ("mul", "inf", "zero"), ("div", "zero", "zero"), ("add", "payload", "one"),
    ("add", "one", "payload"), ("mul", "negative", "one"), ("cvt", "payload", None), ("cvt", "negative", None),
])
def test_a_computed_nan_is_the_canonical_one(operation, a, b):
    singles = {"inf": 0x7f800000, "zero": 0, "one": 0x3f800000, "payload": 0x7fc12345, "negative": 0xffc00000}
    doubles = {"inf": 0x7ff00000, "zero": 0, "one": 0x3ff00000, "payload": 0x7ff81234, "negative": 0xfff80000}

    def result(source, setup, registers):
        sim = MipsSimulator()
        built = MipsAssembler().assemble(".text\nmain: " + source)
        assert not built["errors"], built["errors"]
        sim.load_program([m["hex"] for m in built["machine_code"]], built["data_segment"])
        for register, bits in setup.items():
            sim.fpu.registers[register] = bits
        sim.step()
        return [sim.fpu.registers[r] for r in registers]

    operands = "$f2" if operation == "cvt" else "$f2, $f4"
    to_single, to_double = ("cvt.s.d", "cvt.d.s") if operation == "cvt" else (f"{operation}.s", f"{operation}.d")
    single = {2: singles[a], 4: singles.get(b, 0)}
    double = {2: 0x56789abc if a == "payload" else 0, 3: doubles[a], 4: 0, 5: doubles.get(b, 0)}
    if operation == "cvt":
        single, double = double, single
    assert result(f"{to_single} $f6, {operands}", single, [6]) == [0x7fc00000]
    assert result(f"{to_double} $f6, {operands}", double, [7, 6]) == [0x7ff80000, 0]
