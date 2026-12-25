"""The records the simulator builds: each effect of each kind of instruction, and nothing left out."""
import json
import re

import pytest

from backend import trace, tracer
from backend.trace import RetireRecord
from backend.tests.test_mars_programs import PROGRAMS, _text
from backend.tests.test_trace import EXAMPLE, SPEC

T = 0x00400000
DATA = 0x10010000
EPC, CAUSE, STATUS, BADVADDR = 14, 13, 12, 8


def records(source, inputs=(), limit=1000, **setup):
    """Runs source (.text assumed) and returns its records and the simulator. setup: r8=.., f2=.. set registers."""
    sim = tracer.load(source if ".text" in source else ".text\nmain:\n" + source)
    for name, value in setup.items():
        (sim.registers if name[0] == "r" else sim.fpu.registers)[int(name[1:])] = value
    return list(tracer.retire(sim, inputs, limit)), sim


def one(source, inputs=(), **setup):
    """The record of a one-instruction program, without its address and word."""
    found, sim = records(source, inputs, **setup)
    assert len(found) == 1
    record = found[0]
    assert record.pc == T and record.insn == sim.instructions[0]
    return record


def effects(record, but=()):
    """The keys that are set, without pc, insn and next_pc."""
    blank = RetireRecord(0, 0, 0)
    return {k: getattr(record, k) for k in RetireRecord.__slots__[3:]
            if getattr(record, k) != getattr(blank, k) and k not in but}


# --- One kind of instruction at a time -----------------------------------------------------------

@pytest.mark.parametrize("source, setup, expected", [
    ("addu $t0, $t1, $t2", {"r9": 5, "r10": 0xFFFFFFFF}, {"gpr": ((8, 4),)}),
    ("addu $t0, $t0, $zero", {"r8": 7}, {"gpr": ((8, 7),)}),                     # a write of the same value
    ("addu $zero, $t0, $t0", {"r8": 7}, {}),
    ("mult $t0, $t1", {"r8": 0xFFFFFFFF, "r9": 2}, {"hi": 0xFFFFFFFF, "lo": 0xFFFFFFFE}),
    ("mult $t0, $t1", {}, {"hi": 0, "lo": 0}),
    ("div $t0, $t1", {"r8": 7}, {}),                                             # by zero: nothing written
    ("div $t0, $t1", {"r8": 0x80000000, "r9": 0xFFFFFFFF}, {"hi": 0, "lo": 0x80000000}),
    ("mthi $t0", {"r8": 3}, {"hi": 3}),
    ("mul $t0, $t1, $t2", {"r9": 0x10000, "r10": 0x10000}, {"gpr": ((8, 0),), "hi": 1, "lo": 0}),
    ("mtc1 $t0, $f3", {"r8": 9}, {"fpr": ((3, 9),)}),
    ("add.d $f2, $f4, $f6", {"f5": 0x3FF00000}, {"fpr": ((2, 0), (3, 0x3FF00000))}),
    ("c.eq.s $f2, $f4", {}, {"fcc": True}),
    ("c.lt.s $f2, $f4", {}, {"fcc": False}),                                     # as it was before
    ("mtc0 $t0, $12", {"r8": 0xFF11}, {"cp0": ((STATUS, 0xFF11),)}),
    ("mtc0 $t0, $9", {"r8": 100}, {"cp0": ((9, 100),)}),
    ("mtc0 $t0, $15", {"r8": 100}, {}),                                          # no such register
    ("mfc0 $t0, $9", {}, {"gpr": ((8, 1),)}),                                    # Count's tick is not a write
])
def test_register_effects(source, setup, expected):
    record = one(source, **setup)
    assert effects(record) == expected and record.next_pc == T + 4


@pytest.mark.parametrize("source, size, is_write, data, written", [
    ("lb $t1, 3($t0)", 1, False, 0x88, {"gpr": ((9, 0xFFFFFF88),)}),
    ("lbu $t1, 3($t0)", 1, False, 0x88, {"gpr": ((9, 0x88),)}),
    ("lh $t1, 2($t0)", 2, False, 0x8877, {"gpr": ((9, 0xFFFF8877),)}),
    ("lhu $t1, 2($t0)", 2, False, 0x8877, {"gpr": ((9, 0x8877),)}),
    ("lw $t1, 0($t0)", 4, False, 0x88776655, {"gpr": ((9, 0x88776655),)}),
    ("lw $zero, 0($t0)", 4, False, 0x88776655, {}),
    ("sb $t2, 3($t0)", 1, True, 0xF3, {}),
    ("sh $t2, 2($t0)", 2, True, 0xF2F3, {}),
    ("sw $t2, 0($t0)", 4, True, 0xF0F1F2F3, {}),
    ("lwc1 $f2, 0($t0)", 4, False, 0x88776655, {"fpr": ((2, 0x88776655),)}),
    ("ldc1 $f2, 0($t0)", 8, False, 0x4433221188776655, {"fpr": ((2, 0x88776655), (3, 0x44332211))}),
    ("swc1 $f4, 0($t0)", 4, True, 0xAABBCCDD, {}),
    ("sdc1 $f4, 0($t0)", 8, True, 0x01020304AABBCCDD, {}),
])
def test_loads_and_stores(source, size, is_write, data, written):
    offset = int(re.search(r"(\d)\(", source)[1])
    found, sim = records(".data\n.word 0x88776655, 0x44332211\n.text\nmain: " + source,
                         r8=DATA, r10=0xF0F1F2F3, f4=0xAABBCCDD, f5=0x01020304)
    assert effects(found[0]) == {"mem": (DATA + offset, size, is_write, data), **written}
    assert bytes(sim.memory[DATA + offset + i] for i in range(size)) == data.to_bytes(size, "little")


@pytest.mark.parametrize("source, setup, next_pc, expected", [
    ("beq $t0, $t1, over\nnop\nover: nop", {}, T + 8, {"taken": True}),
    ("bne $t0, $t1, over\nnop\nover: nop", {}, T + 4, {}),
    ("beq $t0, $t1, over\nover: nop", {}, T + 4, {"taken": True}),               # taken, to the next instruction
    ("bltzal $t0, over\nnop\nover: nop", {}, T + 4, {}),
    ("bgezal $t0, over\nnop\nover: nop", {}, T + 8, {"taken": True, "gpr": ((31, T + 4),)}),
    ("jal over\nnop\nover: nop", {}, T + 8, {"taken": True, "gpr": ((31, T + 4),)}),
    ("jr $t0\nnop", {"r8": T + 4}, T + 4, {"taken": True}),
    ("jalr $zero, $t0\nnop", {"r8": T + 4}, T + 4, {"taken": True}),
    ("jalr $t0, $t0\nnop\nnop", {"r8": T + 8}, T + 8, {"taken": True, "gpr": ((8, T + 4),)}),
    ("bc1f over\nnop\nover: nop", {}, T + 8, {"taken": True}),
    ("eret", {}, 0, {"taken": True, "cp0": ((STATUS, 0xFF11),)}),
])
def test_branches_and_jumps(source, setup, next_pc, expected):
    record = records(source, limit=1, **setup)[0][0]
    assert (record.next_pc, effects(record)) == (next_pc, expected)


# --- Exceptions and errors -----------------------------------------------------------------------

def _taken(code, epc=T, status=0xFF13, **bad):
    return tuple(sorted({STATUS: status, CAUSE: code << 2, EPC: epc, **({BADVADDR: bad["bad"]} if bad else {})}.items()))


@pytest.mark.parametrize("source, setup, code, bad", [
    ("add $t0, $t1, $t1", {"r9": 0x7FFFFFFF}, 12, {}),
    ("lw $t0, 2($zero)", {}, 4, {"bad": 2}),
    ("sw $t0, 0($zero)", {}, 5, {"bad": 0}),
    ("break", {}, 9, {}),
    ("syscall", {"r2": 99}, 8, {}),
])
def test_an_exception_with_no_handler_stops_the_machine(source, setup, code, bad):
    record = one(source, **setup)
    assert record.next_pc == T
    assert effects(record) == {"trap": code, "cp0": _taken(code, **bad), "halt": "error"}


def test_an_exception_with_a_handler_goes_on_there():
    # A program in the kernel text segment, with its handler at 0x80000180
    source = "#! text_base: 0x80000000\n.text\nmain: lw $t0, 1($zero)\n" + "nop\n" * 95 + "mfc0 $k0, $14\naddiu $k0, $k0, 4\nmtc0 $k0, $14\neret"
    sim = tracer.load(source)
    found = list(tracer.retire(sim, limit=6))
    assert effects(found[0]) == {"trap": 4, "cp0": _taken(4, epc=0x80000000, bad=1)}
    assert found[0].next_pc == found[1].pc == 0x80000180
    assert effects(found[4]) == {"taken": True, "cp0": ((STATUS, 0xFF11),)} and found[4].next_pc == found[5].pc == 0x80000004


def test_an_error_that_is_no_exception():
    sim = tracer.load(".text\nmain: nop  #= 0xd5030000")      # ldc1 $f3, 0($t0): no even register
    record, = tracer.retire(sim)
    assert effects(record) == {"halt": "error"} and record.next_pc == T


def test_a_failed_fetch_is_a_record_without_a_word():
    found, sim = records("jr $t0", r8=T + 2)
    assert effects(found[0]) == {"taken": True} and found[0].next_pc == T + 2
    assert (found[1].pc, found[1].insn, found[1].next_pc) == (T + 2, None, T + 2)
    assert effects(found[1]) == {"trap": 4, "cp0": _taken(4, epc=T + 2, bad=T + 2), "halt": "error"}
    assert len(found) == 2 and sim.retired is found[1]


def test_running_off_the_end_retires_nothing():
    found, sim = records("nop")
    assert len(found) == 1 and found[0].halt is None and sim.state == "finished" and sim.retired is None


# --- Syscalls ------------------------------------------------------------------------------------

def syscall(service, inputs=(), data="", **setup):
    found, sim = records(f".data\n{data}\n.text\nmain: syscall", inputs, r2=service, **setup)
    assert len(found) == 1
    return found[0], sim


@pytest.mark.parametrize("service, setup, expected", [
    (1, {"r4": 0xFFFFFFFE}, {"env": {"out": "-2"}}),
    (2, {"f12": 0x3FC00000}, {"env": {"out": "1.5"}}),
    (3, {"f13": 0x3FF80000}, {"env": {"out": "1.5"}}),
    (4, {"r4": DATA}, {"env": {"out": "hi"}}),
    (4, {"r4": DATA + 2}, {}),                                                   # an empty string
    (9, {"r4": 5}, {"env": {"brk": 0x10040008}, "gpr": ((2, 0x10040000),)}),
    (9, {}, {"env": {"brk": 0x10040000}, "gpr": ((2, 0x10040000),)}),
    (9, {"r4": 0xFFFFFFFF}, {"trap": 8, "cp0": _taken(8), "halt": "error"}),
    (10, {}, {"halt": "finished"}),
    (11, {"r4": 0x1E9}, {"env": {"out": "\xe9"}}),
    (13, {"r4": DATA, "r5": 1}, {"gpr": ((2, 3),)}),
    (14, {"r4": 7, "r6": 1}, {"gpr": ((2, 0xFFFFFFFF),)}),
    (15, {"r4": 1, "r5": DATA, "r6": 2}, {"env": {"out": "hi"}, "gpr": ((2, 2),)}),
    (16, {"r4": 3}, {}),
    (17, {"r4": 3}, {"halt": "finished"}),
])
def test_services_without_input(service, setup, expected):
    record, _ = syscall(service, data='.asciiz "hi"', **setup)
    assert effects(record) == expected
    assert record.next_pc == (T if "halt" in expected else T + 4)


@pytest.mark.parametrize("service, inputs, setup, env, written", [
    (5, ["x", "", " 12 "], {}, {"rejected": ["x", ""], "in": " 12 ", "echo": "12\n"}, {"gpr": ((2, 12),)}),
    (6, ["1.5"], {}, {"in": "1.5", "echo": "1.5\n"}, {"fpr": ((0, 0x3FC00000),)}),
    (7, ["1.5"], {}, {"in": "1.5", "echo": "1.5\n"}, {"fpr": ((0, 0), (1, 0x3FF80000))}),
    (8, ["abc"], {"r4": DATA, "r5": 9}, {"in": "abc", "echo": "abc\n", "mem": ((DATA, b"abc\n\0"),)}, {}),
    (8, ["abc"], {"r4": DATA, "r5": 0}, {"in": "abc", "echo": "abc\n"}, {}),
    (12, ["", "xy"], {}, {"rejected": [""], "in": "xy", "echo": "x"}, {"gpr": ((2, ord("x")),)}),
    (14, ["abc"], {"r5": DATA, "r6": 2}, {"in": "abc", "echo": "abc\n", "mem": ((DATA, b"ab"),)}, {"gpr": ((2, 2),)}),
])
def test_services_that_read_a_line(service, inputs, setup, env, written):
    record, sim = syscall(service, inputs, **setup)
    assert effects(record) == {"env": env, **written} and record.next_pc == T + 4
    assert sim.exec_trace == [record]


def test_data_read_from_a_file_is_recorded_but_not_retained():
    sim = tracer.load(".text\nmain: syscall")
    sim.vfs.files["f"] = bytearray(b"abcdef")
    fd = sim.vfs.open("f", 0)
    sim.registers[2], sim.registers[4], sim.registers[5], sim.registers[6] = 14, fd, DATA, 4
    record, = tracer.retire(sim)
    assert effects(record) == {"gpr": ((2, 4),), "env": {"mem": ((DATA, b"abcd"),)}}
    assert sim.exec_trace == [RetireRecord(T, 0x0000000C, T + 4)]


def test_a_string_read_into_a_bad_buffer():
    record, _ = syscall(8, ["abcdef"], r4=0x103FFFFE, r5=9)
    assert effects(record) == {
        "env": {"in": "abcdef", "echo": "abcdef\n", "mem": ((0x103FFFFE, b"ab"),)},
        "trap": 5, "cp0": _taken(5, bad=0x10400000), "halt": "error"}


def test_text_printed_before_an_exception():
    sim = tracer.load(".text\nmain: syscall")
    sim.registers[2], sim.registers[4] = 4, 0x103FFFFE
    sim.memory[0x103FFFFE] = sim.memory[0x103FFFFF] = ord("a")
    record, = tracer.retire(sim)
    assert effects(record) == {"env": {"out": "aa"}, "trap": 4, "cp0": _taken(4, bad=0x10400000), "halt": "error"}


def test_a_pending_read_has_no_record_and_step_back_forgets_it():
    sim = tracer.load(".text\nmain: li $v0, 5\nsyscall")
    assert len(list(tracer.retire(sim))) == 1 and sim.state == "input_wait"
    sim.provide_input("x")
    sim.step_backward()
    assert sim.retired is None and len(sim.exec_trace) == 1
    record, = tracer.retire(sim, ["7"])
    assert record.env == {"in": "7", "echo": "7\n"} and record.gpr == ((2, 7),)


# --- Whole programs ------------------------------------------------------------------------------

class Shadow:
    """The machine state as the header and the records alone describe it."""
    def __init__(self, header):
        image, reset = header["image"], header["reset"]
        self.pc, self.brk = int(image["entry"], 16), int(reset["brk"], 16)
        self.gpr, self.fpr, self.cp0 = [0] * 32, [0] * 32, dict.fromkeys((8, 9, 11, 12, 13, 14), 0)
        self.hi = self.lo = 0
        self.fcc, self.shown = False, ""
        for key in ("gpr", "fpr", "cp0"):
            for number, value in reset.get(key, ()):
                getattr(self, key)[number] = int(value, 16)
        self.memory = {}
        self.store(int(image["data_base"], 16), bytes.fromhex(image["data"]))
        for i, word in enumerate(image["text"]):
            self.store(int(image["text_base"], 16) + 4 * i, int(word, 16).to_bytes(4, "little"))

    def store(self, address, data):
        for i, byte in enumerate(data):
            self.memory[address + i] = byte

    def apply(self, record):
        assert record.pc == self.pc
        if record.insn is not None:
            self.cp0[9] += 1
        if record.mem:
            address, size, is_write, data = record.mem
            data = data.to_bytes(size, "little")
            if is_write:
                self.store(address, data)
            else:
                assert bytes(self.memory.get(address + i, 0) for i in range(size)) == data
        for key in ("gpr", "fpr", "cp0"):
            for number, value in getattr(record, key):
                getattr(self, key)[number] = value
        for key in ("hi", "lo", "fcc"):
            if getattr(record, key) is not None:
                setattr(self, key, getattr(record, key))
        env = record.env or {}
        for address, data in env.get("mem", ()):
            self.store(address, data)
        self.brk = env.get("brk", self.brk)
        self.shown += env.get("out", "") + env.get("echo", "")
        self.pc = record.next_pc

    def check(self, sim):
        assert (self.pc, self.gpr, self.fpr, self.cp0, self.hi, self.lo, self.fcc, self.brk) == (
            sim.pc, sim.registers, sim.fpu.registers, sim.coproc0.registers, sim.hi, sim.lo, sim.fpu.fcc, sim.program_break)

    def check_memory(self, sim):
        assert {a: v for a, v in self.memory.items() if v} == {a: v for a, v in sim.memory.items() if v}
        assert self.shown == sim.persistent_output


@pytest.mark.parametrize("program", sorted(PROGRAMS.glob("*.asm")), ids=lambda p: p.stem)
def test_the_records_account_for_every_change(program):
    given = program.with_suffix(".in")
    sim = tracer.load(_text(program))
    shadow = Shadow(tracer.header(sim))
    for count, record in enumerate(tracer.retire(sim, _text(given).splitlines() if given.exists() else [])):
        shadow.apply(record)
        shadow.check(sim)
        if count % 2000 == 0:
            shadow.check_memory(sim)
    shadow.check_memory(sim)
    assert sim.state == "finished"


def test_the_specification_example_is_what_the_simulator_writes():
    source = re.search(r"```asm\n(.*?)```", SPEC.read_text(encoding="utf-8"), re.S)[1]
    header = json.loads(EXAMPLE[0])
    lines = list(tracer.run(tracer.load(source), header["input"], header["source"]))
    assert lines == EXAMPLE and trace.diff(EXAMPLE, lines, strict=True) is None


def test_a_trace_that_is_cut_short_says_so():
    sim = tracer.load(".text\nmain: b main")
    assert json.loads(list(tracer.run(sim, limit=5))[-1]) == {"end": {"state": "paused", "records": 5}}
    unstarted = list(tracer.run(tracer.load(".text\nmain: nop"), limit=0))
    assert [kind for kind, _ in trace.read(unstarted)] == ["header", "end"]
    sim = tracer.load(".text\nmain: li $v0, 5\nsyscall")
    assert json.loads(list(tracer.run(sim))[-1]) == {"end": {"state": "input_wait", "records": 1}}


def test_a_program_with_errors_is_refused():
    with pytest.raises(ValueError, match="line 2"):
        tracer.load(".text\nfrobnicate $t0")
    with pytest.raises(ValueError, match="line 3: #= needs an instruction"):
        tracer.load(".text\nnop\n#= 0x00000000")
