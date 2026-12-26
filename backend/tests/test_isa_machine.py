# backend/tests/test_isa_machine.py
"""The registers and the environment of MIPS32 (isa/mips32/registers.toml, environment.toml): the generated
data and the simulator agree with the values in fixtures/mips32_machine.json, which are written out there."""
import json
import os

import pytest

from backend.isa.mips32 import MODULE
from backend.isa.mips32._table import ENVIRONMENT, INSTRUCTIONS, OPCODE_NAMES, REGISTERS, UNMATCHED_CLASSES
from backend.isa.mips32.assembler import MipsAssembler
from backend.isa.mips32.disassembler import MipsDisassembler
from backend.isa.mips32.machine import MipsSimulator
from backend.timing_model import decoder

with open(os.path.join(os.path.dirname(__file__), "fixtures", "mips32_machine.json"), encoding="utf-8") as f:
    EXPECTED = json.load(f)
SYSCALL = "0000000c"
DECODER = decoder(MODULE)


def by_number(table):
    return {int(k): v for k, v in table.items()}


def start_values(when):
    """{file: {number: value}} of the registers that are not 0 in a "new", "loaded" or "reset" machine."""
    return {file: {int(n): int(v, 16) for n, v in values.items()} for file, values in EXPECTED[when].items()}


def loaded(words):
    sim = MipsSimulator()
    sim.load_program(words, "")
    return sim


# --- Registers -------------------------------------------------------------------------------------------

def test_register_names():
    assert list(REGISTERS) == ["gpr", "fpr", "hilo", "fcc", "cp0"]
    assert REGISTERS["gpr"]["names"] == dict(enumerate(EXPECTED["names"]["gpr"]))
    assert REGISTERS["fpr"]["names"] == dict(enumerate(EXPECTED["names"]["fpr"]))
    assert REGISTERS["cp0"]["names"] == by_number(EXPECTED["names"]["cp0"])
    assert [REGISTERS["gpr"]["roles"][n] for n in range(32)] == EXPECTED["roles"]


@pytest.mark.parametrize("file", ["gpr", "fpr"])
def test_names_accepted_in_assembly(file):
    """A register's name, and for general registers its number after a $; the case does not matter."""
    spec = REGISTERS[file]
    accepted = {name: n for n, name in spec["names"].items()}
    if spec["numeric"] is not None:
        accepted.update({f"{spec['numeric']}{n}": n for n in spec["names"]})
    assert accepted == EXPECTED["accepted"][file]

    line, shift = ("addu {}, $zero, $zero", 11) if file == "gpr" else ("mov.s {}, $f0", 6)
    names = [*accepted, *(name.upper() for name in accepted)]
    built = MipsAssembler().assemble("\n".join([".text", *(line.format(name) for name in names)]))
    assert built["errors"] == []
    numbers = [(int(word["hex"], 16) >> shift) & 31 for word in built["machine_code"]]
    assert numbers == [accepted[name.lower()] for name in names]


@pytest.mark.parametrize("name", ["$s8", "$32", "$00", "$-1", "$pc", "t0", "8", "$f0", "$", "$hi"])
def test_names_refused_in_assembly(name):
    assert MipsAssembler().assemble(f".text\naddu {name}, $zero, $zero")["errors"]


def test_names_in_disassembly():
    words = [MipsDisassembler().disassemble_instruction(0x21 | n << 11) for n in range(32)]  # addu $n, $zero, $zero
    names = [text.split()[1].rstrip(",") for text in words]
    assert names == EXPECTED["names"]["gpr"]


def test_pipeline_register_numbers():
    names, captions = {}, {}
    for spec in REGISTERS.values():
        if spec["timing_base"] is not None:
            for n, name in spec["names"].items():
                names[spec["timing_base"] + n] = name
                captions[spec["timing_base"] + n] = spec["captions"].get(n, name)
    assert [names[n] for n in range(67)] == EXPECTED["pipeline"] == [DECODER.register_name(n) for n in range(67)]
    assert [captions[n] for n in range(67)] == EXPECTED["captions"]
    assert len(names) == 67


def test_registers_that_instructions_use_without_naming_them():
    """The table gives them as "file.number", and the timing model knows each by its pipeline number."""
    implicit = {item for e in INSTRUCTIONS for item in (*e["reads"], *e["writes"]) if "." in item}
    assert {"gpr.31", "hilo.0", "hilo.1", "fcc.0", "cp0.14"} <= implicit
    for item in implicit:
        file, number = item.split(".")
        base = REGISTERS[file]["timing_base"]
        assert DECODER._implicit_ids(item) == ([] if base is None else [base + int(number)])


def test_start_values():
    """$gp and $sp are set when a program is loaded; Status has its value from the start."""
    def machine(sim):
        return {"gpr": {n: v for n, v in enumerate(sim.registers) if v},
                "cp0": {n: v for n, v in sim.coproc0.registers.items() if v}}

    sim = MipsSimulator()
    assert machine(sim) == start_values("new")
    sim.load_program(["00000000"], "")
    assert machine(sim) == start_values("loaded")
    sim.reset()
    assert machine(sim) == start_values("reset")

    at_reset = {file: REGISTERS[file]["at_reset"] for file in ("gpr", "cp0")}
    at_load = {file: {**REGISTERS[file]["at_reset"], **REGISTERS[file]["at_load"]} for file in ("gpr", "cp0")}
    assert at_reset == start_values("new") == start_values("reset")
    assert at_load == start_values("loaded")
    assert not any(REGISTERS[file][key] for file in ("fpr", "hilo", "fcc") for key in ("at_reset", "at_load"))


def test_other_register_facts():
    gpr = REGISTERS["gpr"]
    assert gpr["zero"] == 0
    assert {k: gpr["names"][n] for k, n in gpr["pointers"].items()} == {"global": "$gp", "stack": "$sp", "frame": "$fp"}
    assert [(f["count"], f["width"]) for f in REGISTERS.values()] == [(32, 32), (32, 32), (2, 32), (1, 1), (32, 32)]
    assert set(MipsSimulator().coproc0.registers) == set(REGISTERS["cp0"]["names"])


# --- Memory ----------------------------------------------------------------------------------------------

def allowed(address):
    """What the segments allow at an address."""
    return [what for s in ENVIRONMENT["segments"] if s["first"] <= address <= s["last"] for what in s["access"]]


@pytest.mark.parametrize("address, access", EXPECTED["access"].items())
def test_memory_map(address, access):
    """At the edges of every segment, the data and the machine allow the same."""
    address = int(address, 16)
    assert allowed(address) == access

    # lb and sb at the address, and a jump to the word it is in. In a segment that holds instructions the program
    # runs off its end there; elsewhere the fetch raises an exception.
    for what, word in (("load", "81090000"), ("store", "a1090000")):
        sim = loaded([word])
        sim.registers[8] = address
        sim.step()
        assert (sim.state != "error") == (what in access), what
    sim = loaded(["01000008", "00000000"])
    sim.registers[8] = address & ~3
    sim.step()
    if address & ~3 != 0x00400000:
        sim.step()
    assert (sim.state != "error") == ("fetch" in allowed(address & ~3))


def test_start_addresses():
    start = {k: int(v, 16) for k, v in EXPECTED["start"].items()}
    assert ENVIRONMENT["start"] == start
    built = MipsAssembler().assemble(".data\nx: .word 7\n.text\nmain: la $t0, x\nlw $t1, 0($t0)\nli $a0, 4\nli $v0, 9\nsyscall")
    assert built["errors"] == []
    sim = loaded([word["hex"] for word in built["machine_code"]])
    assert sim.pc == start["text"]
    while sim.state not in ("finished", "error"):
        sim.step()
    assert sim.registers[8] == start["data"]
    assert sim.registers[2] == start["heap"]


def test_regions():
    """The names that the pages give to addresses; the pages' own code is tested in TypeScript."""
    for address, label in EXPECTED["regions"].items():
        region = next(r for r in ENVIRONMENT["regions"] if r["first"] <= int(address, 16))
        assert region["label"] == label, address
    shown = [{"id": r["id"], "name": r["name"], "base": f"0x{r['base']:08x}", "note": r["note"]}
             for r in ENVIRONMENT["regions"] if r["name"]]
    assert shown == EXPECTED["shown"]
    assert {r["id"]: r["pointer"] for r in ENVIRONMENT["regions"] if r["pointer"]} == {
        "stack": "gpr.29", "data": "gpr.28", "text": "pc"}


# --- Exceptions and system calls -------------------------------------------------------------------------

def test_exceptions():
    causes = {c["code"]: c for c in ENVIRONMENT["exception_causes"]}
    assert {code: c["text"] for code, c in causes.items()} == by_number(EXPECTED["causes"])
    assert [code for code, c in causes.items() if c["raised"]] == EXPECTED["raised"]
    assert ENVIRONMENT["exception_vector"] == int(EXPECTED["vector"], 16)


@pytest.mark.parametrize("name, words", [
    ("AdEL", ["8c080000"]), ("AdES", ["ac080000"]), ("Sys", [SYSCALL]), ("Bp", ["0000000d"]), ("RI", ["fc000000"]),
    ("Ov", ["3c087fff", "3508ffff", "21080001"]),
])
def test_causes_the_simulator_raises(name, words):
    """lw and sw at address 0, syscall 0, break, a word that is no instruction, and 0x7fffffff + 1."""
    cause = next(c for c in ENVIRONMENT["exception_causes"] if c["name"] == name)
    sim = loaded(words)
    for _ in words:
        sim.step()
    assert (sim.coproc0.registers[13] >> 2) & 31 == cause["code"]
    assert cause["raised"]


def test_syscalls():
    assert [{"code": s["number"], "name": s["name"], "args": s["args"], "result": s["result"], "input": s["input"]}
            for s in ENVIRONMENT["syscalls"]] == EXPECTED["syscalls"]
    assert ENVIRONMENT["syscall_number"] == "gpr.2"


def test_syscalls_the_simulator_has():
    """Exactly those in the table, and each waits for the input that the table says."""
    table = {s["number"]: s for s in ENVIRONMENT["syscalls"]}
    for number in [*range(64), 0xffffffff]:
        sim = loaded([SYSCALL])
        sim.registers[2] = number
        sim.registers[4] = 0 if number == 14 else 0x10010000    # a descriptor, or an address
        sim.registers[6] = 1
        sim.step()
        assert ("invalid or unimplemented" in (sim.error_message or "")) == (number not in table), number
        assert sim.get_state()["input_kind"] == (table[number]["input"] if number in table else None), number
    assert [s["name"] for s in table.values() if s["input_when"]] == ["read"]


def test_words_that_match_no_instruction():
    """Named after their opcode's group where the table gives it a class."""
    assert UNMATCHED_CLASSES == {0x10: "other", 0x11: "fp"}
    for opcode in range(64):
        info = DECODER.analyze(opcode << 26 | 0x03ffffff)
        if info.mnemonic in {e["name"] for e in INSTRUCTIONS}:
            continue
        expected = (OPCODE_NAMES[opcode].lower(), UNMATCHED_CLASSES[opcode]) if opcode in UNMATCHED_CLASSES else ("unknown", "other")
        assert (info.mnemonic, info.kind) == expected, hex(opcode)
