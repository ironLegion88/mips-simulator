"""Runs a program in the simulator and yields its retirement trace (docs/spec/trace-v1.md)."""
from backend import trace
from backend.mips_assembler import MipsAssembler
from backend.mips_simulator import DATA_START, TEXT_START, MipsSimulator

STEP_LIMIT = 1_000_000


def load(source, text_base=TEXT_START):
    """A simulator with the assembled program loaded. Raises ValueError if it has errors.
    Another text_base places the program there, in the kernel text segment say; its code must then not
    hold absolute text addresses, which the assembler works out for the usual base."""
    built = MipsAssembler().assemble(source)
    if built["errors"]:
        first = built["errors"][0]
        raise ValueError(f"line {first['line']}: {first['message']}")
    sim = MipsSimulator()
    entry = built["entry_point"]
    if entry is not None:
        entry += text_base - TEXT_START
    if not sim.load_program([m["hex"] for m in built["machine_code"]], built["data_segment"],
                            base_text=text_base, base_data=DATA_START, entry_point=entry):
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
