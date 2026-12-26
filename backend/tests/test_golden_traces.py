"""Every program does exactly what its reference trace says (conformance/mips32/traces).

A failure names the first instruction that differs. After an intended change, run
`python tools/traces.py update`, read the diff of the traces, and commit them with the change.
"""
import collections
import json
import re
import shutil

import pytest

from backend import trace
from backend.isa.mips32 import machine
from backend.isa.mips32._table import INSTRUCTIONS
from backend.tests.test_trace import SPEC
from tools import traces

PROGRAMS = traces.programs()


@pytest.mark.parametrize("name", PROGRAMS)
def test_program_matches_its_reference_trace(name):
    lines, timing = traces.record(PROGRAMS[name])
    problem = traces.problems(name, lines, timing)
    assert problem is None, f"{name}: {problem}"
    printed = PROGRAMS[name].with_suffix(".out")
    if printed.exists():                    # what MARS printed, which has no echo of the input
        records = [obj for kind, obj in trace.read(lines) if kind == "record"]
        assert "".join(obj.get("env", {}).get("out", "") for obj in records) == traces.text(printed)
    else:
        assert re.search("^#! mars: ", traces.text(PROGRAMS[name]), re.M), "no .out file, and no line saying how MARS differs"
    error = PROGRAMS[name].with_suffix(".error")
    end = json.loads(lines[-1])["end"]
    if error.exists():                      # MARS's message, spacing aside
        assert "".join(end["message"].split()) == "".join(traces.text(error).split())
    elif printed.exists():
        assert end["state"] == "finished"


def test_every_reference_trace_has_a_program():
    assert traces.strays() == []


# --- What the programs cover ----------------------------------------------------------------------

@pytest.fixture(scope="module")
def covered():
    """What happens somewhere in the reference traces."""
    seen = collections.defaultdict(set)
    for name in PROGRAMS:
        service = 0                         # $v0
        for kind, obj in trace.read(traces.text(traces.reference_files(name)[0]).splitlines()):
            if kind == "end":
                seen["states"].add(obj["end"]["state"])
            if kind != "record":
                continue
            done = obj.get("name")
            seen["names"].add(done)
            seen["branches"].add((done, obj.get("taken", False)))
            seen["next taken"].add(obj.get("taken", False) and int(obj["next_pc"], 16) == int(obj["pc"], 16) + 4)
            if done == "syscall":
                seen["services"].add(service)
            if "trap" in obj:
                seen["traps"].add((obj["trap"]["exc"], "insn" in obj, obj.get("halt")))
            seen["env"].update(obj.get("env", ()))
            service = next((int(value, 16) for number, value in obj.get("gpr", ()) if number == 2), service)
    return seen


def test_every_instruction_is_executed(covered):
    assert {e["name"] for e in INSTRUCTIONS if e["kind"] == "real"} - covered["names"] == set()


def test_every_branch_is_taken_and_passed_over(covered):
    branches = {e["name"] for e in INSTRUCTIONS if e["kind"] == "real" and e["class"] == "branch"}
    assert {(name, taken) for name in branches for taken in (True, False)} <= covered["branches"]
    assert True in covered["next taken"]


def test_every_exception_is_raised_with_and_without_a_handler(covered):
    assert covered["traps"] == {(code, True, halt) for code in (4, 5, 8, 9, 10, 12) for halt in (None, "error")} | {(4, False, "error")}


def test_every_syscall_and_every_kind_of_console_effect_appears(covered):
    assert set(range(1, 18)) <= covered["services"]
    assert covered["env"] == {"out", "in", "rejected", "echo", "mem", "brk"}
    assert covered["states"] == {"finished", "error"}


def test_every_machine_choice_in_the_specification_names_its_programs():
    tables = SPEC.read_text(encoding="utf-8").split("## What this machine does")[1]
    rows = [line for line in tables.splitlines() if line.startswith("| ") and not line.startswith("| Case")]
    assert len(rows) > 40
    for row in rows:
        named = re.findall(r"`(\w+)`", row.rsplit("|", 2)[1])
        assert named and set(named) <= set(PROGRAMS), row


# --- The check itself ----------------------------------------------------------------------------

@pytest.fixture
def broken(monkeypatch):
    """Replaces the semantic function of an instruction."""
    def replace(name, function):
        index = next(i for i, e in enumerate(INSTRUCTIONS) if e["name"] == name)
        table = list(machine.DISPATCH)
        table[index] = function
        monkeypatch.setattr(machine, "DISPATCH", tuple(table))
        monkeypatch.setattr(machine, "_SEMANTIC_CACHE", {})
    return replace


def test_a_wrong_instruction_is_caught_where_it_first_runs(broken):
    broken("subu", lambda sim, d: sim._set_register(d["rd"], sim.registers[d["rs"]] - sim.registers[d["rt"]] + 1))
    problem = traces.problems("02_arithmetic", *traces.record(PROGRAMS["02_arithmetic"]))
    assert " differs in gpr" in problem.splitlines()[0]
    assert all('"name":"subu"' in line for line in problem.splitlines()[-2:])


def test_a_wrong_instruction_is_caught_past_the_kept_records(broken):
    def wrong_after_6000(sim, d):
        sim._set_register(d["rd"], sim.registers[d["rs"]] + sim.registers[d["rt"]] + (sim.steps_executed > 6000))
    broken("addu", wrong_after_6000)
    problem = traces.problems("12_fibonacci", *traces.record(PROGRAMS["12_fibonacci"]))
    assert problem.startswith("a record from 6000 to 6999 differs")


@pytest.fixture
def folder(tmp_path):
    for path in traces.reference_files("03_sum_range"):
        shutil.copy(path, tmp_path)
    return tmp_path


def test_a_missing_or_damaged_reference_is_a_problem(folder):
    run = traces.record(PROGRAMS["03_sum_range"])
    assert traces.problems("03_sum_range", *run, folder) is None
    trace_file, timing_file = traces.reference_files("03_sum_range", folder)

    timing = json.loads(timing_file.read_text())
    timing["stats"]["stalls"] += 1
    timing_file.write_text(json.dumps(timing))
    assert "stats.stalls: expected" in traces.problems("03_sum_range", *run, folder)
    for damaged in ("<<<<<<< HEAD", "[1]", '{"stats": 1}'):
        timing_file.write_text(damaged)
        assert traces.problems("03_sum_range", *run, folder) == "03_sum_range.timing.json is not valid"
    timing_file.unlink()
    assert "no 03_sum_range.timing.json" in traces.problems("03_sum_range", *run, folder)

    traces.write("03_sum_range", *run, folder)
    trace_file.write_text("\n".join(trace_file.read_text().splitlines()[:-1]))
    assert "not a valid trace" in traces.problems("03_sum_range", *run, folder)
    trace_file.write_bytes(b"\xff\xfe")
    assert "not a valid trace" in traces.problems("03_sum_range", *run, folder)     # so update writes it again


def test_a_trace_without_a_program_is_a_problem(folder):
    (folder / "99_gone.jsonl").write_text("")
    (folder / "notes.md").write_text("")
    assert [path.name for path in traces.strays(folder)] == ["99_gone.jsonl"]


def test_one_program_that_does_not_run_does_not_hide_the_others(folder, monkeypatch, capsys):
    (folder / "bad.asm").write_text(".text\nfrobnicate\n")
    monkeypatch.setattr(traces, "programs", lambda: {"bad": folder / "bad.asm", "03_sum_range": PROGRAMS["03_sum_range"]})
    assert traces.main(["check", "bad", "03_sum_range"]) == 1
    printed = capsys.readouterr().out
    assert "bad: does not run: line 2" in printed and "1 problem(s)" in printed
    assert traces.main(["update", "bad"]) == 1
    assert "stays as it was" in capsys.readouterr().out


def test_the_command_line(tmp_path, capsys):
    program = tmp_path / "p.asm"
    program.write_text(".text\nmain: li $v0, 5\nsyscall\nli $v0, 10\nsyscall\n")
    (tmp_path / "typed").write_text("7\n")
    out = tmp_path / "p.jsonl"
    assert traces.main(["run", str(program), "--input", str(tmp_path / "typed"), "--out", str(out)]) == 0
    assert [kind for kind, _ in trace.read(out.read_text().splitlines())].count("record") == 4
    assert traces.main(["diff", str(out), str(out)]) == 0
    other = tmp_path / "q.jsonl"
    other.write_text(out.read_text().replace('"exit_code":0', '"exit_code":1'))
    assert traces.main(["diff", str(out), str(other)]) == 1
    assert "the end line differs in exit_code" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        traces.main(["run", str(program), "--limit", "-5"])
    assert "expected a number from 1" in capsys.readouterr().err
    program.write_text(".text\nfrobnicate\n")
    assert traces.main(["run", str(program)]) == 2
    assert "line 2" in capsys.readouterr().err
    assert traces.main(["check", "03_sum_range"]) == 0
