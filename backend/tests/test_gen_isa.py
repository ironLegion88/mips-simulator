# backend/tests/test_gen_isa.py
"""tools/gen_isa.py: schema checks, and fields split across the word (as RISC-V encodes them)."""
import json
import copy

import pytest

from backend.isa import codec
from tools import gen_isa
from tools.gen_isa import SchemaError, build


def rv32i():
    """A two-instruction RV32I table: its branch and jump immediates are split across the word. Its registers
    and environment differ from MIPS32's too: a file with gaps, and the syscall number in a7."""
    return {
        "isa": {"id": "rv32i", "name": "RV32I", "word_bits": 32, "byte_order": "little",
                "classes": ["branch", "jump"], "paths": ["branch", "jal"]},
        "file": [
            {"id": "x", "count": 32, "width": 32, "names": [f"x{i}" for i in range(32)], "zero": 0, "timing_base": 0,
             "at_load": {"2": 0x7fffeffc}, "pointers": {"stack": 2}, "roles": {"0": "always zero", "1-31": "general"}},
            {"id": "csr", "count": 4096, "width": 32, "names": {"773": "mtvec", "833": "mepc", "834": "mcause"},
             "numeric": ""},
        ],
        "syscall_number": "x.17",
        "start": {"text": 0x00400000, "data": 0x10010000, "heap": 0x10040000},
        "segment": [{"id": "text", "first": 0x00400000, "last": 0x0fffffff, "access": ["fetch"]},
                    {"id": "data", "first": 0x10000000, "last": 0x7fffffff, "access": ["load", "store"]}],
        "region": [{"id": "data", "label": ".data", "first": 0x10000000, "base": 0x10010000, "pointer": "x.x2"},
                   {"id": "text", "label": ".text", "first": 0, "base": 0x00400000, "pointer": "pc"}],
        "exceptions": {"vector": 0x00400000, "cause": [{"code": 8, "name": "ecall", "text": "environment call",
                                                       "trap": "ecall"}]},
        "syscall": [{"number": 1, "name": "PrintInt", "args": "a0 = integer"},
                    {"number": 5, "name": "ReadInt", "result": "a0 = integer", "input": "int"}],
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


def test_toml_source_builds(tmp_path):
    pytest.importorskip("tomllib")
    (tmp_path / "instructions.toml").write_text("""
[isa]
id = "rv32i"
name = "RV32I"
word_bits = 32
byte_order = "little"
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
    (tmp_path / "registers.toml").write_text("""
[[file]]
id = "x"
count = 4
width = 32
names = ["zero", "ra", "sp", "gp"]
zero = 0

[file.roles]
0 = "always zero"
1-3 = "general"

[[file]]
id = "csr"
count = 4096
width = 32
names = { 773 = "mtvec" }
""")
    with pytest.raises(SchemaError, match="environment.toml: missing"):
        gen_isa.load(str(tmp_path))
    environment = """
syscall_number = "x.gp"

[start]
text = 0
data = 0x1000
heap = 0x2000

[[segment]]
id = "all"
first = 0
last = 0xffff
access = ["load", "store", "fetch"]

[[region]]
id = "all"
label = "all"
first = 0

[exceptions]
vector = 0

[[exceptions.cause]]
code = 1
name = "one"
text = "the only one"

[[syscall]]
number = 1
name = "exit"
"""
    (tmp_path / "environment.toml").write_text(environment)
    table = build(gen_isa.load(str(tmp_path)))
    assert encode(table, "jal", [1, 2048]) == 0x001000ef
    assert table["registers"]["x"]["roles"] == {0: "always zero", 1: "general", 2: "general", 3: "general"}
    assert table["registers"]["csr"]["names"] == {773: "mtvec"}
    assert table["environment"]["syscalls"][0]["name"] == "exit"

    (tmp_path / "environment.toml").write_text(environment + "\n[isa]\nid = 'other'\n")
    with pytest.raises(SchemaError, match=r"\['isa'\] is in another"):
        gen_isa.load(str(tmp_path))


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
    assert plain(namespace["REGISTERS"]) == table["registers"]
    assert plain(namespace["ENVIRONMENT"]) == table["environment"]
    written = json.loads(gen_isa.render_json(table, "test"))
    assert written.pop("generated_from") == "test"
    assert written == json.loads(json.dumps(table))
    typescript = gen_isa.render_ts(table, "test")
    for name in ("RV32I: IsaTable", "REGISTERS: Readonly<Record<string, RegisterFileSpec>>", "ENVIRONMENT: Environment"):
        assert f"export const {name} = {{" in typescript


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


@pytest.mark.parametrize("item, written", [
    ("x.17", "x.17"), ("x.x17", "x.17"), ("x.X17", "x.17"), ("csr.mepc", "csr.833"), ("csr.833", "csr.833"),
])
def test_registers_are_written_by_number(item, written):
    """However the TOML gives them, so that the readers of the tables need to know one form only."""
    raw = rv32i()
    raw["instruction"][0]["reads"] = ["rs1", item]
    raw["instruction"][1]["writes"] = [item]
    raw["syscall_number"] = raw["region"][0]["pointer"] = item
    table = build(raw)
    assert table["instructions"][0]["reads"] == ["rs1", written]
    assert table["instructions"][1]["writes"] == [written]
    assert table["environment"]["syscall_number"] == table["environment"]["regions"][0]["pointer"] == written


@pytest.mark.parametrize("item", ["x.32", "x.017", "x.a7", "csr.0", "f.0", "x."])
def test_registers_must_exist(item):
    def change(raw):
        raw["instruction"][0]["reads"] = ["rs1", item]
    assert f"'{item}' is not the 'file.register' of any register" in broken(change)


def test_traps_are_those_of_the_exception_causes():
    def change(raw):
        raw["instruction"][1]["traps"] = ["overflow"]
    assert "traps must be some of ['ecall']" in broken(change)


@pytest.mark.parametrize("file, key, value, message", [
    (0, "names", ["x0", "x1"], "2 names for 32 registers"),
    (0, "names", ["x0"] * 32, "the same name"),
    (0, "at_load", {"32": 1}, "'32' is not the number of a register"),
    (0, "at_load", {"2": 1 << 32}, "does not fit"),
    (0, "zero", 32, "32 is not the number of a register"),
    (0, "pointers", {"stack": 40}, "40 is not the number of a register"),
    (0, "pointers", {"heap": 2}, "pointers must be some of"),
    (0, "roles", {"0": "always zero"}, "none for registers [1, 2,"),
    (0, "roles", {"0-31": "general", "0": "always zero"}, "has a role already"),
    (0, "roles", {"0..31": "general"}, "neither a number nor a range"),
    (0, "aliases", {"fp": 8}, "unknown keys ['aliases']"),
    (1, "names", {"4096": "none"}, "'4096' is not the number of a register"),
    (1, "timing_base", 31, "timing number 31 belongs to 'x' already"),
    (1, "id", "x", "defined twice"),
])
def test_bad_register_files(file, key, value, message):
    def change(raw):
        raw["file"][file][key] = value
    assert message in broken(change)


@pytest.mark.parametrize("path, value, message", [
    (("syscall_number",), "x.a7", "is not the 'file.register' of any register"),
    (("start", "text"), 0x10000000, "in no segment that allows fetch"),
    (("start", "heap"), 0x10010000, "the heap must start above the data"),
    (("segment", 1, "first"), 0x0fffffff, "do not overlap"),
    (("segment", 1, "last"), 1 << 32, "lowest address to the highest"),
    (("segment", 0, "access"), ["execute"], "access must be some of"),
    (("region", 1, "first"), 0x10000000, "highest address to the lowest"),
    (("region", 1, "first"), 4, "must start at 0"),
    (("region", 1, "base"), 0x10000000, "its base is outside it"),
    (("region", 0, "pointer"), "sp", "is not the 'file.register' of any register"),
    (("exceptions", "vector"), 0, "in no segment that allows fetch"),
    (("exceptions", "cause", 0, "raise"), False, "unknown keys ['raise']"),
    (("syscall", 0, "number"), 5, "number 5 is there twice"),
    (("syscall", 0, "input"), "line", "input must be one of"),
    (("syscall", 0, "input_when"), "always", "only for one that has an input"),
    (("system",), {}, "unknown keys ['system']"),
])
def test_bad_environment(path, value, message):
    def change(raw):
        for key in path[:-1]:
            raw = raw[key]
        raw[path[-1]] = value
    assert message in broken(change)


def test_classes_of_unmatched_words():
    def change(raw):
        raw["isa"]["unmatched_classes"] = {"0x73": "system"}
    assert "opcode 0x73 has no name" in broken(change)

    def change_both(raw):
        change(raw)
        raw["isa"]["opcode_names"] = {"0x73": "SYSTEM"}
    assert "class must be one of" in broken(change_both)


def test_class_from_vocabulary():
    def change(raw):
        raw["instruction"][1]["class"] = "call"
    assert "class must be one of" in broken(change)
