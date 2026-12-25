"""Runs a program in the simulator and yields its retirement trace (docs/spec/trace-v1.md).

Two comments in a program let it do what the assembler has no notation for:

    #! text_base: 0x80000000        on a line of its own: the program is loaded there. In the kernel
                                    text segment, word 96 is where exception handlers start. The code
                                    cannot use absolute text addresses (j, jal, or la of a text label)
    nop   #= 0x00294842  rotr       the word after #= takes the place of the instruction on this line
"""
import re

from backend import trace
from backend.mips_assembler import MipsAssembler
from backend.mips_simulator import DATA_START, TEXT_START, MipsSimulator

STEP_LIMIT = 1_000_000


_TEXT_BASE = re.compile(r"^#! text_base: (0x[0-9a-fA-F]{8})\s*$", re.M)
_WORD = re.compile(r"#=\s*(0x[0-9a-fA-F]{8})\b")


def load(source):
    """A simulator with the assembled program loaded. Raises ValueError if it has errors."""
    built = MipsAssembler().assemble(source)
    if built["errors"]:
        first = built["errors"][0]
        raise ValueError(f"line {first['line']}: {first['message']}")
    words = [m["hex"] for m in built["machine_code"]]
    places = {line: (address - TEXT_START) // 4 for address, line in built["address_map"].items()}
    for number, line in enumerate(source.splitlines(), 1):
        given = _WORD.search(line)
        if given:
            if number not in places:
                raise ValueError(f"line {number}: #= needs an instruction to replace")
            words[places[number]] = given[1]
    base = _TEXT_BASE.search(source)
    text_base = int(base[1], 16) if base else TEXT_START
    entry = built["entry_point"]
    if entry is not None:
        entry += text_base - TEXT_START
    sim = MipsSimulator()
    if not sim.load_program(words, built["data_segment"], base_text=text_base, base_data=DATA_START, entry_point=entry):
        raise ValueError(sim.error_message)
    return sim


def header(sim, inputs=(), source=None):
    """The header line's object for a simulator that has just loaded a program."""
    def nonzero(registers):
        return [[number, trace.word(value)] for number, value in registers if value]

    obj = {
        "trace": trace.FORMAT, "version": trace.VERSION, "isa": "mips32",
        "machine": {"byte_order": "little", "delay_slots": False},
        "image": {"entry": trace.word(sim.pc), "text_base": trace.word(sim.text_base),
                  "text": [trace.word(insn) for insn in sim.instructions],
                  "data_base": trace.word(sim.data_base), "data": sim.data_segment.hex()},
        "reset": {"brk": trace.word(sim.program_break)},
    }
    for key, registers in (("gpr", enumerate(sim.registers)), ("fpr", enumerate(sim.fpu.registers)),
                           ("cp0", sorted(sim.coproc0.registers.items()))):
        start = nonzero(registers)
        if start:
            obj["reset"][key] = start
    if inputs:
        obj["input"] = list(inputs)
    if source is not None:
        obj["source"] = source
    return obj


def retire(sim, inputs=(), limit=STEP_LIMIT):
    """Steps the simulator, answering its reads with inputs, and yields each RetireRecord once it is
    complete. Stops when the program does, when the inputs run out, or after limit records."""
    inputs, count = iter(inputs), 0
    while count < limit and sim.state in ("loaded", "paused", "input_wait"):
        if sim.state == "input_wait":
            line = next(inputs, None)
            if line is None:
                return
            sim.provide_input(line)
        else:
            sim._step_internal()
        if sim.retired is not None and sim.state != "input_wait":
            count += 1
            yield sim.retired


def run(sim, inputs=(), source=None, limit=STEP_LIMIT):
    """Yields the lines of the trace of a program that load() has just loaded."""
    inputs = list(inputs)
    yield trace.canonical(header(sim, inputs, source))
    count = 0
    for record in retire(sim, inputs, limit):
        yield trace.canonical(trace.to_json(record, count))
        count += 1
    end = {"state": "paused" if sim.state == "loaded" else sim.state, "records": count}
    if sim.exit_code is not None:
        end["exit_code"] = sim.exit_code
    message = sim.termination_reason or sim.error_message
    if message:
        end["message"] = message
    yield trace.canonical({"end": end})
