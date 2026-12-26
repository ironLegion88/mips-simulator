"""The retirement trace format: reading, writing, checking, shortening and comparing traces."""
import copy
import json
import pathlib
import re

import pytest

from backend import trace
from backend.isa.mips32 import _table as MIPS32
from backend.trace import RetireRecord, TraceError, canonical, compact, diff, from_json, read, to_json, validate

SPEC = pathlib.Path(__file__).parents[2] / "docs" / "spec" / "trace-v1.md"
EXAMPLE = re.search(r"```jsonl\n(.*?)```", SPEC.read_text(encoding="utf-8"), re.S)[1].splitlines()


def edited(index, change):
    """The example's lines with change(object) applied to one of them."""
    lines = list(EXAMPLE)
    obj = json.loads(lines[index])
    change(obj)
    lines[index] = canonical(obj)
    return lines


def long_trace(records, wrong=None):
    """A trace of nops; record number `wrong` writes a register."""
    yield EXAMPLE[0]
    for i in range(records):
        yield canonical(to_json(RetireRecord(0x400000, 0, 0x400004, gpr=((8, 1),) if i == wrong else ()), i, MIPS32))
    yield canonical({"end": {"state": "paused", "records": records}})


# --- The specification's example -----------------------------------------------------------------

def test_the_example_in_the_specification_is_a_canonical_trace():
    kinds = [kind for kind, _ in read(EXAMPLE)]
    assert kinds == ["header"] + ["record"] * 9 + ["end"]
    assert [canonical(json.loads(line)) for line in EXAMPLE] == EXAMPLE


def test_example_records_survive_the_record_type():
    for kind, obj in read(EXAMPLE):
        if kind == "record":
            assert to_json(from_json(obj), obj["order"], MIPS32) == obj


def test_every_field_survives_a_round_trip():
    record = RetireRecord(
        0x400000, 0x0000000C, 0x80000180, taken=True, gpr=((2, 5), (31, 0xFFFFFFFF)), hi=0, lo=1, fpr=((0, 7), (1, 0)),
        fcc=False, mem=(0x10010000, 8, True, 0x0123456789ABCDEF), cp0=((13, 32), (14, 0x400000)), trap=8,
        env={"out": "caf\xe9\n", "echo": "x\n", "in": "", "rejected": ["y"], "mem": ((0x10010000, b"\x00\xff"),),
             "brk": 0x10040004}, halt="error")
    line = canonical(to_json(record, 3, MIPS32))
    obj = json.loads(line)
    assert line.isascii() and validate(obj) == "record"
    assert obj["mem"]["data"] == "0x0123456789abcdef" and obj["env"]["mem"] == [["0x10010000", "00ff"]]
    assert obj["hi"] == "0x00000000" and obj["fcc"] is False        # written, though zero
    assert from_json(obj) == record


def test_a_record_leaves_out_what_did_not_happen():
    assert to_json(RetireRecord(0x400000, 0, 0x400004), 0, MIPS32) == {
        "order": 0, "pc": "0x00400000", "insn": "0x00000000", "name": "nop", "next_pc": "0x00400004"}
    # A word no instruction has, and a fetch that failed
    assert "name" not in to_json(RetireRecord(0, 0xFC000000, 0, trap=10), 0, MIPS32)
    assert "insn" not in to_json(RetireRecord(2, None, 2, trap=4, halt="error"), 0, MIPS32)


# --- Checking ------------------------------------------------------------------------------------

@pytest.mark.parametrize("change, problem", [
    ({"extra": 1}, "unknown key extra"),
    ({"pc": "0x0040000C"}, "lowercase"),
    ({"pc": 4194316}, "lowercase"),
    ({"next_pc": None}, "next_pc"),
    ({"taken": False}, "no key at all"),
    ({"gpr": []}, "no key at all"),
    ({"gpr": [[0, "0x00000001"]]}, "from 1 to 31"),
    ({"gpr": [[9, "0x00000001"], [8, "0x00000001"]]}, "must rise"),
    ({"fpr": [[32, "0x00000001"]]}, "from 0 to 31"),
    ({"fcc": 1}, "true or false"),
    ({"mem": {"addr": "0x10010000", "size": 2, "op": "r", "data": "0x00000003"}}, "4 lowercase hex digits"),
    ({"mem": {"addr": "0x10010000", "size": 3, "op": "r", "data": "0x000003"}}, "1, 2, 4 or 8"),
    ({"trap": {"exc": 32}}, "0 to 31"),
    ({"env": {}}, "no env at all"),
    ({"env": {"mem": [["0x10010000", ""]]}}, "cannot be empty"),
    ({"env": {"out": ""}}, "no key at all"),
    ({"halt": "stopped"}, "finished or error"),
    ({"insn": None}, "lowercase"),
])
def test_a_malformed_record_is_refused(change, problem):
    with pytest.raises(TraceError, match=problem):
        list(read(edited(4, lambda obj: obj.update(change))))


@pytest.mark.parametrize("path, value", [
    (("version",), 2), (("version",), True), (("trace",), "other"), (("isa",), None), (("image", "text"), ["0x1"]),
    (("image", "data"), "0"), (("reset", "gpr"), [[0, "0x00000001"]]), (("machine", "byte_order"), "middle"),
    (("machine", "fetch"), "image"), (("input",), []), (("input",), [4]),
])
def test_a_malformed_header_is_refused(path, value):
    def change(obj):
        for key in path[:-1]:
            obj = obj[key]
        obj[path[-1]] = value
    with pytest.raises(TraceError, match="line 1: "):
        list(read(edited(0, change)))


@pytest.mark.parametrize("lines, problem", [
    ([], "end line is missing"),
    (EXAMPLE[:-1], "end line is missing"),
    (EXAMPLE[1:], "starts with its one header"),
    (EXAMPLE[:1] + EXAMPLE, "starts with its one header"),
    (EXAMPLE[:3] + EXAMPLE[4:], "expected record 2, got 3"),
    (EXAMPLE[:-2] + EXAMPLE[-1:], "counts 9 records, the trace has 8"),
    (EXAMPLE + EXAMPLE[-1:], "nothing after the end"),
    (EXAMPLE[:2] + ["{"], "line 3: not JSON"),
    (EXAMPLE[:2] + ["[" * 200_000], "line 3: not JSON"),
    (EXAMPLE[:2] + ["{}"], "expected a header, record"),
    (EXAMPLE[:2] + ["[]"], "expected an object"),
])
def test_lines_out_of_place_are_refused(lines, problem):
    with pytest.raises(TraceError, match=problem):
        list(read(lines))


# --- Comparing -----------------------------------------------------------------------------------

def test_a_trace_matches_itself_and_any_json_spelling_of_itself():
    assert diff(EXAMPLE, EXAMPLE, strict=True) is None
    assert diff(EXAMPLE, [json.dumps(json.loads(line), indent=None) + "\n" for line in EXAMPLE], strict=True) is None


@pytest.mark.parametrize("index, change", [
    (0, lambda obj: obj.update(source="elsewhere.asm")),
    (5, lambda obj: obj.update(name="ADDU")),
    (5, lambda obj: obj.pop("name")),
    (4, lambda obj: obj["env"].update(echo="4")),
    (4, lambda obj: obj["env"].pop("echo")),
    (10, lambda obj: obj["end"].update(message="done")),
])
def test_informative_text_only_counts_in_a_strict_comparison(index, change):
    other = edited(index, change)
    assert diff(EXAMPLE, other) is None
    assert diff(EXAMPLE, other, strict=True) is not None


def test_the_first_difference_is_reported_with_the_records_before_it():
    other = edited(5, lambda obj: obj.update(gpr=[[4, "0x00000008"]]))
    other[7] = canonical({**json.loads(other[7]), "env": {"out": "8"}})
    found = diff(EXAMPLE, other)
    assert found.what == "record 4 differs in gpr"
    assert found.expected["gpr"] == [[4, "0x00000007"]] and found.actual["gpr"] == [[4, "0x00000008"]]
    assert [obj["order"] for obj in found.before] == [1, 2, 3]
    assert "expected {" in str(found) and "actual   {" in str(found)


@pytest.mark.parametrize("extra", ["garbage", EXAMPLE[1], EXAMPLE[0]])
def test_a_trace_that_goes_on_after_its_end_is_no_match(extra):
    with pytest.raises(TraceError, match="line 12: "):
        diff(EXAMPLE, EXAMPLE + [extra])


def test_header_end_and_length_differences():
    assert diff(EXAMPLE, edited(0, lambda obj: obj["reset"].update(brk="0x10010004"))).what == "the header line differs in reset"
    assert diff(EXAMPLE, edited(0, lambda obj: obj.pop("input"))).what == "the header line differs in input"
    assert diff(EXAMPLE, edited(-1, lambda obj: obj["end"].update(exit_code=1))).what == "the end line differs in exit_code"
    short = EXAMPLE[:-2] + [canonical({"end": {"state": "paused", "records": 8}})]
    assert diff(EXAMPLE, short).what == diff(short, EXAMPLE).what == "after 8 records, one trace ends and the other goes on"


# --- Shortened traces ----------------------------------------------------------------------------

@pytest.mark.parametrize("records, checkpoints", [(9, []), (10, []), (11, [11]), (15, [15]), (18, [15, 18]), (20, [15, 20])])
def test_a_shortened_trace_keeps_the_first_records_and_checksums_the_rest(records, checkpoints):
    full = list(long_trace(records))
    short = list(compact(full, keep=10, every=5))
    kinds = [(kind, obj) for kind, obj in read(short)]
    assert sum(kind == "record" for kind, _ in kinds) == min(records, 10)
    assert [obj["checkpoint"]["records"] for kind, obj in kinds if kind == "checkpoint"] == checkpoints
    assert diff(short, full) is None and diff(short, full, strict=True) is None


def test_a_difference_after_the_kept_records_is_narrowed_to_one_checkpoint():
    short = list(compact(long_trace(23), keep=10, every=5))
    assert diff(short, long_trace(23, wrong=9)).what == "record 9 differs in gpr"
    assert diff(short, long_trace(23, wrong=10)).what.startswith("a record from 10 to 14 differs")
    assert diff(short, long_trace(23, wrong=17)).what.startswith("a record from 15 to 19 differs")
    assert diff(short, long_trace(23, wrong=22)).what.startswith("a record from 20 to 22 differs")
    assert "ends after 17 records" in diff(short, long_trace(17)).what
    assert "after 23 records" in diff(short, long_trace(24)).what


def test_a_checksum_leaves_the_informative_keys_out():
    described = [canonical({**json.loads(line), "name": "sll", "env": {"echo": "x"}}) if '"order"' in line else line
                 for line in long_trace(12)]
    assert diff(list(compact(long_trace(12), keep=10)), described) is None


def test_only_the_expected_trace_may_be_shortened():
    short = list(compact(long_trace(12), keep=10))
    with pytest.raises(TraceError, match="complete"):
        diff(short, short)
    with pytest.raises(TraceError, match="already shortened"):
        list(compact(short))
    assert trace.KEPT_RECORDS == 5000 and trace.CHECKPOINT_EVERY == 1000


@pytest.mark.parametrize("mark, problem", [
    ({"records": 10, "sha256": "0" * 64}, "must cover more"),
    ({"records": 11, "sha256": "0" * 63}, "64 lowercase"),
    ({"records": True, "sha256": "0" * 64}, "a number from 1"),
])
def test_a_malformed_checkpoint_is_refused(mark, problem):
    short = list(compact(long_trace(11), keep=10))
    at = next(i for i, line in enumerate(short) if "checkpoint" in line)
    broken = copy.copy(short)
    broken[at] = canonical({"checkpoint": mark})
    with pytest.raises(TraceError, match=problem):
        list(read(broken))
