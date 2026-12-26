# backend/tests/test_isa_golden.py
"""The Python decoders agree with isa/mips32/golden.json.

tools/gen_isa.py writes one word per encodable instruction into golden.json, with the instruction's
name and operand values. The client decoder is checked against the same file in CI
(frontend/tests/unit/decode.test.ts), so the two languages cannot drift apart.
"""
import json
import os

from backend.isa import codec
from backend.isa.mips32 import _table as T
from backend.isa.mips32.disassembler import MipsDisassembler

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
with open(os.path.join(ROOT, "isa", "mips32", "golden.json"), encoding="utf-8") as _f:
    GOLDEN = json.load(_f)


def operand_values(entry, word):
    fields = T.FORMATS[entry["format"]]["fields"]
    values = {}
    for name, type_name, field in entry["operands"]:
        spec = T.OPERAND_TYPES[type_name]
        value = codec.extract(word, fields[field])
        signed = spec["kind"] == "pcrel" or spec.get("signed") in (True, "either")
        values[name] = codec.sign_extend(value, spec["bits"]) if signed else value
    return values


def test_one_case_per_encodable_instruction():
    names = [e["name"] for e in T.INSTRUCTIONS if e["base"] is not None]
    assert [c["name"] for c in GOLDEN["cases"]] == names


def test_words_decode_to_their_instruction_and_operands():
    for case in GOLDEN["cases"]:
        index = codec.lookup(T.DECODE, case["word"])
        assert index is not None, case["name"]
        entry = T.INSTRUCTIONS[index]
        assert entry["name"] == case["name"]
        assert operand_values(entry, case["word"]) == case["operands"], case["name"]


def test_disassembler_names_every_word():
    for case in GOLDEN["cases"]:
        text = MipsDisassembler().disassemble_instruction(case["word"], 0x00400000)
        assert text.split()[0] == case["name"], text
