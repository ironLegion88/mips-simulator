"""Whole programs run through the assembler and simulator, compared with MARS 4.5.

Each program in mars_programs/ has the console output MARS printed for it (.out) and,
if it reads input, the lines it was given (.in). MARS runs from the command line here,
with 'sm' (start at a global main) and without echoing input, so the test leaves out
the simulator's console echo of each input line. regenerate.py recaptures the .out files.
"""
import pathlib

import pytest

from backend.isa.mips32.assembler import MipsAssembler
from backend.isa.mips32.machine import MipsSimulator

PROGRAMS = pathlib.Path(__file__).parent / "mars_programs"


def _text(path):
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def run_like_mars(source, input_lines):
    """The console output of source with input_lines typed in turn, as MARS prints it."""
    result = MipsAssembler().assemble(source)
    assert not result["errors"], result["errors"]
    sim = MipsSimulator()
    assert sim.load_program([m["hex"] for m in result["machine_code"]], result["data_segment"],
                            entry_point=result["entry_point"]), sim.error_message
    lines = list(input_lines)
    output, seen = "", 0
    while True:
        state = sim.run(step_limit=1_000_000)
        output += state["output"][seen:]
        seen = len(state["output"])
        if state["state"] != "input_wait":
            break
        assert lines, "the program asked for more input than its .in file holds"
        assert sim.provide_input(lines.pop(0)), sim.get_state()["error"]
        seen = len(sim.get_state()["output"])          # skip the echo of the typed line
    assert state["state"] == "finished", state["error"]
    return output


@pytest.mark.parametrize("program", sorted(PROGRAMS.glob("*.asm")), ids=lambda p: p.stem)
def test_program_prints_what_mars_prints(program):
    given = program.with_suffix(".in")
    output = run_like_mars(_text(program), _text(given).splitlines() if given.exists() else [])
    assert output == _text(program.with_suffix(".out"))
