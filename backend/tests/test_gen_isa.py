# backend/tests/test_gen_isa.py
"""tools/gen_isa.py: schema checks, and fields split across the word (as RISC-V encodes them)."""
import copy

import pytest

from backend.isa import codec
from tools import gen_isa
from tools.gen_isa import SchemaError, build


def rv32i():
    """A two-instruction RV32I table: its branch and jump immediates are split across the word."""
    return {
        "isa": {"id": "rv32i", "name": "RV32I", "word_bits": 32, "byte_order": "little",
                "register_files": ["x"], "classes": ["branch", "jump"], "paths": ["branch", "jal"]},
        "formats": {
            "B": {"fields": {"imm": ["31:31>12", "30:25>10:5", "11:8>4:1", "7:7>11"], "rs2": "24:20",
                             "rs1": "19:15", "funct3": "14:12", "opcode": "6:0"},
                  "key": ["opcode", "funct3"], "sources": ["rs1", "rs2"]},
            "J": {"fields": {"imm": ["31>20", "30:21>10:1", "20>11", "19:12>19:12"], "rd": "11:7",
                             "opcode": "6:0"},
                  "key": ["opcode"]},
        },
        "operand_types": {
            "x": {"kind": "register", "file": "x"},
            "b13": {"kind": "pcrel", "bits": 13, "base": "pc", "scale": 1},
            "j21": {"kind": "pcrel", "bits": 21, "base": "pc", "scale": 1},
        },
        "instruction": [
            {"name": "beq", "format": "B", "fixed": {"opcode": 0x63, "funct3": 0}, "syntax": "rs1, rs2, offset",
             "operands": {"rs1": "x", "rs2": "x", "offset": {"type": "b13", "field": "imm"}},
             "reads": ["rs1", "rs2"], "class": "branch", "path": "branch"},
            {"name": "jal", "format": "J", "fixed": {"opcode": 0x6f}, "syntax": "rd, offset",
             "operands": {"rd": "x", "offset": {"type": "j21", "field": "imm"}},
             "writes": ["rd"], "class": "jump", "path": "jal"},
        ],
    }


def encode(table, name, values):
    e = table["instructions"][table["real"][name]]
    fields = table["formats"][e["format"]]["fields"]
    word = e["base"]
    for (oname, _, fname), value in zip(e["operands"], values):
        word = codec.insert(word, fields[fname], value)
    return word


def decode(table, word):
    groups = [(bits, dict(matches)) for bits, matches in table["decode"]]  # as _table.py renders them
    e = table["instructions"][codec.lookup(groups, word)]
    fields = table["formats"][e["format"]]["fields"]
    values = []
    for _, tname, fname in e["operands"]:
        value = codec.extract(word, fields[fname])
        if table["operand_types"][tname]["kind"] == "pcrel":
            value = codec.sign_extend(value, table["operand_types"][tname]["bits"])
        values.append(value)
    return e["name"], values


@pytest.mark.parametrize("name, values, word", [
    ("beq", [0, 0, -4], 0xfe000ee3),
    ("beq", [1, 2, 16], 0x00208863),
    ("jal", [1, 2048], 0x001000ef),
    ("jal", [0, -2], 0xfffff06f),
])
def test_split_fields_round_trip(name, values, word):
    table = build(rv32i())
    assert encode(table, name, values) == word
    assert decode(table, word) == (name, values)


def test_split_field_pieces():
    assert gen_isa.parse_field("f", ["31:31>12", "7:7>11"]) == ((31, 31, 12), (7, 7, 11))
    assert gen_isa.parse_field("f", "15:0") == ((15, 0, 0),)
    assert gen_isa.parse_field("f", "17") == ((17, 17, 0),)


def test_toml_source_builds():
    tomllib = pytest.importorskip("tomllib")
    raw = tomllib.loads("""
[isa]
id = "rv32i"
name = "RV32I"
word_bits = 32
byte_order = "little"
register_files = ["x"]
classes = ["jump"]
paths = ["jal"]

[formats.J]
fields = { imm = ["31>20", "30:21>10:1", "20>11", "19:12>19:12"], rd = "11:7", opcode = "6:0" }
key = ["opcode"]

[operand_types]
x = { kind = "register", file = "x" }
j21 = { kind = "pcrel", bits = 21, base = "pc", scale = 1 }

[[instruction]]
name = "jal"
format = "J"
fixed = { opcode = 0x6f }
syntax = "rd, offset"
operands = { rd = "x", offset = { type = "j21", field = "imm" } }
writes = ["rd"]
class = "jump"
path = "jal"
""")
    table = build(raw)
    assert encode(table, "jal", [1, 2048]) == 0x001000ef


def test_rendered_python_is_the_table():
    table = build(rv32i())
    namespace = {}
    exec(gen_isa.render_python(table, "test"), namespace)

    def plain(v):
        if isinstance(v, (list, tuple)):
            return [plain(x) for x in v]
        if isinstance(v, dict):
            return {k: plain(x) for k, x in v.items()}
        return v

    assert plain(namespace["INSTRUCTIONS"]) == plain(table["instructions"])
    assert plain([[m, sorted(d.items())] for m, d in namespace["DECODE"]]) == plain(table["decode"])
    assert "export const RV32I: IsaTable" in gen_isa.render_ts(table, "test")


def broken(change):
    raw = rv32i()
    change(raw)
    with pytest.raises(SchemaError) as e:
        build(raw)
    return str(e.value)


def test_bad_bit_range():
    def change(raw):
        raw["formats"]["J"]["fields"]["rd"] = "11-7"
    assert "bad bit range" in broken(change)


def test_overlapping_fields():
    def change(raw):
        raw["formats"]["J"]["fields"]["rd"] = "12:7"
    assert "overlaps" in broken(change)


def test_split_piece_needs_value_bits():
    def change(raw):
        raw["formats"]["J"]["fields"]["imm"] = ["31:21", "19:12"]
    assert "which value bits" in broken(change)


def test_unknown_operand_type():
    def change(raw):
        raw["instruction"][0]["operands"]["rs1"] = "gpr"
    assert "unknown type 'gpr'" in broken(change)


def test_operands_must_match_syntax():
    def change(raw):
        raw["instruction"][0]["syntax"] = "rs1, offset"
    assert "do not match" in broken(change)


def test_key_fields_must_be_fixed():
    def change(raw):
        del raw["instruction"][0]["fixed"]["funct3"]
    assert "key field 'funct3'" in broken(change)


def test_an_entry_can_check_more_fields_on_decode():
    def change(raw):
        raw["instruction"][0]["also_key"] = ["offset"]
    assert "key field 'offset'" in broken(change)


def test_two_instructions_with_one_encoding():
    def change(raw):
        twin = copy.deepcopy(raw["instruction"][0])
        twin["name"] = "beq2"
        raw["instruction"].append(twin)
    assert "can decode the same word as" in broken(change)


def test_unknown_instruction_key():
    def change(raw):
        raw["instruction"][1]["latency"] = 2
    assert "unknown keys ['latency']" in broken(change)


def test_reads_name_registers():
    def change(raw):
        raw["instruction"][0]["reads"] = ["rs1", "offset"]
    assert "neither a register operand" in broken(change)


def test_class_from_vocabulary():
    def change(raw):
        raw["instruction"][1]["class"] = "call"
    assert "class must be one of" in broken(change)
