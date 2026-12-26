# backend/tests/test_isa_table.py
"""The generated instruction table describes exactly the instructions the hand-written tables did.

fixtures/legacy_instruction_tables.json holds those tables as they stood before the generated
table existed: the assembler's and disassembler's maps from mips_consts.py, the timing model's
decode maps, and the client's maps and Learn-page reference from mips.ts and reference.ts. Each
test rebuilds one of them from backend/isa/mips32/_table.py and compares. The fixture is frozen,
so these tests keep guarding the table while the code that used the old maps moves onto it.
Instructions added to the table since then are listed in ADDED and left out of the comparisons.
"""
import json
import os

import pytest

from backend.isa import codec
from backend.isa.mips32 import _table as T

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
with open(os.path.join(HERE, "fixtures", "legacy_instruction_tables.json"), encoding="utf-8") as _f:
    LEGACY = json.load(_f)
PY = LEGACY["python"]
TS = LEGACY["typescript"]
PY["R_TYPE_FORMATS"]["break"] = ["code"]        # an operand it has gained since

# Instructions added to the table after the hand-written tables were frozen
ADDED = {"clz", "clo"}
REAL = [e for e in T.INSTRUCTIONS if e["kind"] == "real" and e["name"] not in ADDED]
PSEUDO = [e for e in T.INSTRUCTIONS if e["kind"] == "pseudo"]


def field(e, name):
    """Value of a fixed field of entry e."""
    return codec.extract(e["base"], T.FORMATS[e["format"]]["fields"][name])


def of_format(*formats, op=None):
    return [e for e in REAL if e["format"] in formats and (op is None or field(e, "op") == op)]


def old_operand_names(e):
    """Operand names as the old assembler tables spelled them: the field, or 'label' for a branch target."""
    return [("label" if T.OPERAND_TYPES[t]["kind"] == "pcrel" else f) for _, t, f in e["operands"]]


def keys_as_str(d):
    return {str(k): v for k, v in d.items()}


def by_name(entries, value):
    return {e["name"]: value(e) for e in entries}


def by_value(entries, value):
    out = {}
    for e in entries:
        assert value(e) not in out, f"{e['name']} and {out[value(e)]} share {value(e)}"
        out[value(e)] = e["name"]
    return keys_as_str(out)


SPECIAL = of_format("R", "CODE", op=0)
SPECIAL2 = [e for e in of_format("R") if field(e, "op") != 0]
ITYPE = of_format("I", "REGIMM")
COP1_ARITH = of_format("FR")


def test_counts():
    assert ADDED <= set(T.REAL)
    assert len(REAL) == 92
    assert len(PSEUDO) == 70
    assert len({e["name"] for e in REAL} & {e["name"] for e in PSEUDO}) == 29


# --- Integer instructions (mips_consts.py) ----------------------------------------------------

def test_r_type():
    assert by_name(SPECIAL, old_operand_names) == PY["R_TYPE_FORMATS"]
    assert by_name(SPECIAL, lambda e: field(e, "funct")) == PY["R_TYPE_FUNCT"]
    assert by_value(SPECIAL, lambda e: field(e, "funct")) == PY["FUNCT_MAP_REV"]


def test_i_type():
    assert by_name(ITYPE, old_operand_names) == PY["I_TYPE_FORMATS"]
    assert by_name(ITYPE, lambda e: field(e, "op")) == PY["I_TYPE_OPCODE"]
    regimm = of_format("REGIMM")
    assert by_value(regimm, lambda e: field(e, "rt")) == PY["REGIMM_RT_MAP_REV"]


def test_j_type():
    jtype = of_format("J")
    assert by_name(jtype, old_operand_names) == PY["J_TYPE_FORMATS"]
    assert by_name(jtype, lambda e: field(e, "op")) == PY["J_TYPE_OPCODE"]


def test_opcode_map():
    ops = {"0": "R-type", "1": "REGIMM", **by_value(of_format("I", "J"), lambda e: field(e, "op"))}
    assert ops == PY["OPCODE_MAP_REV"]


def test_special2():
    ops = {field(e, "op") for e in SPECIAL2}
    assert ops == {PY["SPECIAL2_OPCODE"]}
    assert T.OPCODE_NAMES[PY["SPECIAL2_OPCODE"]] == "SPECIAL2"
    assert by_name(SPECIAL2, lambda e: field(e, "funct")) == PY["SPECIAL2_FUNCT"]
    assert by_name(SPECIAL2, old_operand_names) == PY["SPECIAL2_FORMATS"]
    assert by_value(SPECIAL2, lambda e: field(e, "funct")) == PY["SPECIAL2_FUNCT_REV"]


# --- Coprocessors ------------------------------------------------------------------------------

def test_fp_memory():
    fmem = of_format("FMEM")
    assert by_name(fmem, lambda e: field(e, "op")) == PY["FP_MEM_OPCODE"]
    assert by_value(fmem, lambda e: field(e, "op")) == PY["FP_MEM_OPCODE_REV"]
    double = sorted(e["name"] for e in fmem if e["operands"][0][1] == "fprd")
    assert double == PY["FP_MEM_DOUBLE"]


def test_cop1_formats():
    cop1 = of_format("FR", "FMOVE", "FBRANCH")
    assert {field(e, "op") for e in cop1} == {PY["COP1_OPCODE"]}
    fmts = {}
    for e in COP1_ARITH:
        suffix = e["name"].rsplit(".", 1)[1]
        assert fmts.setdefault(suffix, field(e, "fmt")) == field(e, "fmt"), e["name"]
    assert fmts == PY["COP1_FMT"]
    moves = by_name(of_format("FMOVE"), lambda e: field(e, "fmt"))
    assert (moves["mfc1"], moves["mtc1"]) == (PY["COP1_RS_MF"], PY["COP1_RS_MT"])
    assert {field(e, "fmt") for e in of_format("FBRANCH")} == {PY["COP1_RS_BC"]}


def cop1_entry(e):
    ops = [name for name, _, _ in e["operands"]]
    double = sorted(name for name, t, _ in e["operands"] if t == "fprd")
    if e["format"] == "FR":
        kind = "compare" if e["leading"] == "fcc0" else "arith"
        return {"kind": kind, "fmt": field(e, "fmt"), "funct": field(e, "funct"), "ops": ops, "double": double}
    if e["format"] == "FMOVE":
        return {"kind": "move", "rs": field(e, "fmt"), "ops": ops, "double": double}
    return {"kind": "branch", "tf": field(e, "tf"), "ops": ops, "double": double}


def test_cop1_instructions():
    # The old table listed every operand slot of a .d instruction as double, even ones the
    # instruction does not take (abs.d has no ft); only the slots it takes matter.
    legacy = {name: {**v, "double": sorted(set(v["double"]) & set(v["ops"]))}
              for name, v in PY["COP1_INSTRUCTIONS"].items()}
    assert by_name(of_format("FR", "FMOVE", "FBRANCH"), cop1_entry) == legacy
    rev = sorted([field(e, "fmt"), field(e, "funct"), e["name"]] for e in COP1_ARITH)
    assert rev == PY["COP1_REV"]


def test_cop0():
    cop0 = of_format("COP0")
    assert {field(e, "op") for e in cop0} == {PY["COP0_OPCODE"]}
    assert by_name(cop0, lambda e: None if e["word"] is not None else field(e, "rs")) == PY["COP0_INSTRUCTIONS"]
    assert T.INSTRUCTIONS[T.REAL["eret"]]["word"] == PY["ERET_WORD"]


# --- Pseudo-instructions -----------------------------------------------------------------------

def handler(e):
    return "_expand_" + e["name"].replace(".", "_")


def test_pseudo_instructions():
    assert by_name(PSEUDO, handler) == PY["PSEUDO_INSTRUCTIONS"]
    sizes = {handler(e): e["size_estimate"] for e in PSEUDO if e["size_estimate"] is not None}
    assert sizes == PY["PSEUDO_SIZE_ESTIMATE"]


# --- Timing model decode maps ------------------------------------------------------------------

def test_timing_maps():
    def funct_map(entries):
        return by_value(entries, lambda e: field(e, "funct"))

    def op_map(entries):
        return by_value(entries, lambda e: field(e, "op"))

    alu = [e for e in SPECIAL if e["class"] == "alu"]
    assert funct_map([e for e in alu if e["path"] == "rtype"]) == PY["timing._R_ALU3"]
    assert funct_map([e for e in alu if e["path"] == "shift"]) == PY["timing._R_SHIFT"]
    itype = of_format("I")
    assert op_map([e for e in itype if e["path"] == "itype"]) == PY["timing._I_ALU"]
    assert op_map([e for e in itype if e["class"] == "load"]) == PY["timing._LOADS"]
    assert op_map([e for e in itype if e["class"] == "store"]) == PY["timing._STORES"]
    assert by_value(of_format("REGIMM"), lambda e: field(e, "rt")) == PY["timing._REGIMM"]


# --- Client maps and the Learn page (mips.ts, reference.ts) ------------------------------------

def test_client_maps():
    assert by_value(SPECIAL, lambda e: field(e, "funct")) == TS["R_FUNCT"]
    assert by_value(of_format("I", "J", "FMEM"), lambda e: field(e, "op")) == TS["I_OP"]
    fmt = {}
    funct = {}
    for e in COP1_ARITH:
        stem, suffix = e["name"].rsplit(".", 1)
        assert fmt.setdefault(str(field(e, "fmt")), suffix) == suffix, e["name"]
        assert funct.setdefault(str(field(e, "funct")), stem) == stem, e["name"]
    assert fmt == TS["FMT"]
    assert funct == TS["FP_FUNCT"]


def test_reference():
    described_since = {"cvt.w.s", "cvt.w.d"}                   # not on the Learn page when the lists were captured
    listed = [e for e in T.INSTRUCTIONS if e["does"] and e["name"] not in ADDED | described_since]
    reference = [[e["name"], f"{e['name']} {e['syntax']}".strip(),
                  "pseudo" if e["kind"] == "pseudo" else T.FORMATS[e["format"]]["family"],
                  e["group"], e["does"], e["note"]] for e in listed]
    assert reference == TS["REFERENCE"]


# --- The table itself --------------------------------------------------------------------------

def test_every_instruction_decodes_to_itself():
    for i, e in enumerate(T.INSTRUCTIONS):
        if e["base"] is None:
            continue
        word = e["base"]
        for _, t, f in e["operands"]:
            word = codec.insert(word, T.FORMATS[e["format"]]["fields"][f], 2 if t == "fprd" else 1)
        assert codec.lookup(T.DECODE, word) == i, e["name"]


def test_json_matches_python():
    with open(os.path.join(ROOT, "isa", "mips32", "table.json"), encoding="utf-8") as f:
        j = json.load(f)

    def plain(v):
        if isinstance(v, (list, tuple)):
            return [plain(x) for x in v]
        if isinstance(v, dict):
            return {str(k): plain(x) for k, x in v.items()}
        return v

    assert j["instructions"] == plain(T.INSTRUCTIONS)
    assert j["decode"] == plain([[m, sorted(d.items())] for m, d in T.DECODE])
    assert j["formats"] == plain(T.FORMATS)
    assert j["operand_types"] == plain(T.OPERAND_TYPES)
    assert j["opcode_names"] == plain(T.OPCODE_NAMES)


def test_generated_files_are_current():
    pytest.importorskip("tomllib")
    from tools import gen_isa

    assert gen_isa.main(["--check"]) == 0


def test_old_table_names_still_import():
    """mips_consts keeps the names of the old opcode tables, derived from the generated table."""
    from backend import mips_consts as C

    def plain(v):
        if isinstance(v, set):
            return sorted(v)
        if isinstance(v, dict):
            return {str(k): plain(x) for k, x in v.items() if k not in ADDED and not (isinstance(x, str) and x in ADDED)}
        return v

    for name, legacy in PY.items():
        if name.startswith("timing.") or name in ("PSEUDO_INSTRUCTIONS", "PSEUDO_SIZE_ESTIMATE"):
            continue
        value = getattr(C, name)
        if name == "COP1_INSTRUCTIONS":
            legacy = {n: {**v, "double": sorted(set(v["double"]) & set(v["ops"]))} for n, v in legacy.items()}
        if name == "COP1_REV":
            value = sorted([fmt, funct, n] for (fmt, funct), n in value.items())
        assert plain(value) == legacy, name
