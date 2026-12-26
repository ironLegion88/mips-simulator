# backend/tests/test_check_platform.py
"""tools/check_platform.py finds what belongs to one instruction set in the shared code, and the shared code has none."""
import json

import pytest

from backend.tests.rv32i import rv32i
from tools import check_platform, gen_isa

MIPS32 = check_platform.Words(check_platform.tables())


def found(line, words=MIPS32, path="frontend/src/app/page.tsx"):
    return [(f.kind, f.text) for f in check_platform.find(line, path, words)]


def test_the_shared_code_names_nothing_of_one_instruction_set():
    places, unused = check_platform.check()
    assert places == [], "see the end of `python tools/check_platform.py`"
    assert unused == [], "allowed in tools/check_platform.py, but not there any more"


@pytest.mark.parametrize("line,expected", [
    # Registers
    ("<b>$sp</b> starts at the top", [("register", "$sp")]),
    ("name = f\"{REG['$t0']}\"", [("register", "$t0")]),
    ("where `EPC` points", [("register", "EPC")]),
    ("const sp = regs[29] >>> 0;", [("register", "regs[29]")]),
    ("self.registers[ 2 ] = 5", [("register", "registers[ 2 ]")]),
    ("if (name === 'Cause') return;", [("register", "Cause")]),
    # Instructions
    ("if name == \"lui\":", [("mnemonic", "lui")]),
    ("const text = 'addiu $t0, $t0, 1';", [("mnemonic", "addiu"), ("register", "$t0")]),
    ("<code>jal fact</code>", [("mnemonic", "jal")]),
    ("d.name === `and`", [("mnemonic", "and")]),
    # Addresses, however they are written
    ("TEXT = 0x00400000", [("address", "0x00400000")]),
    ("if (a >= 0x7FFF_EFFC) return;", [("address", "0x7FFF_EFFC")]),
    ("placeholder=\"10010000\"", [("address", "10010000")]),
    ("const first = 4194304;", [("address", "4194304")]),
    ("(start: 0x80000180)", [("address", "0x80000180")]),
    # System calls
    ("Text from print_int appears here.", [("syscall", "print_int")]),
    ("sbrk moves the end of the heap", [("syscall", "sbrk")]),
    ("if (s.name === 'exit') stop();", [("syscall", "exit")]),
    # The instruction set itself
    ("import { decode } from '@/isa/mips32/decode';", [("module", "mips32")]),
    ("import { decode } from '../mips32/decode';", [("module", "mips32")]),
    ("const { mips32 } = await import('./mips32');", [("module", "mips32")]),
    ("if (isa.id === 'mips32') return;", [("module", "mips32")]),
    ("see backend/isa/mips32/machine.py", [("module", "mips32")]),
])
def test_finds(line, expected):
    assert found(line) == expected


@pytest.mark.parametrize("line", [
    "Wait and break, or move on: not every word is an instruction.", "Count the hits and close the file.",
    "HIT = LOW + FCCS", "regs[n] = registers[i + 1]", "x = y & 0xFFFFFFFF", "bases = [0, 1, 32, 100]",
    "0x004000001", "print_integer(4)", "from backend.isa import DEFAULT, module", "import { isaOf } from '@/isa';",
    "MIPS is what the site is about, and MARS what it is compared with.",
])
def test_leaves_alone(line):
    assert found(line) == []


@pytest.mark.parametrize("line", [
    "from backend.isa.mips32 import _table", "from backend.isa import codec, mips32", "import backend.isa.mips32.machine as m",
    "from .mips32 import _table", "from ..isa.mips32 import _table", "from . import mips32", "    from backend.isa import mips32 as isa",
    "importlib.import_module('backend.isa.mips32')", "from backend.isa import (\n    codec,\n    mips32,\n)",
])
def test_finds_every_way_to_import_in_python(line):
    assert found(line, path="backend/session.py") == [("module", "mips32")]


def test_says_on_which_line_of_a_long_import():
    text = "import os\nfrom backend.isa import (\n    codec,\n    mips32,\n)\nmips32.MODULE\n"
    assert [f.line for f in check_platform.find(text, "backend/session.py", MIPS32)] == [4]


def test_the_registries_may_name_the_instruction_sets():
    line = "DEFAULT = 'mips32'\nMODULES = {'mips32': 'backend.isa.mips32'}"
    assert found(line, path="backend/isa/__init__.py") == []
    assert found(line, path="backend/session.py") == [("module", "mips32")] * 2


def as_json(raw):
    """The table.json that the generator writes for these TOML files."""
    return json.loads(json.dumps(gen_isa.build(raw)))


def test_a_new_instruction_set_is_covered_without_a_change():
    words = check_platform.Words([as_json(rv32i())])
    assert found("import x from '@/isa/rv32i/decode';", words) == [("module", "rv32i")]
    assert found("name == 'csrrw' or name == 'mepc'", words) == [("mnemonic", "csrrw"), ("register", "mepc")]
    assert found("<code>a0</code> is regs['a0']", words) == [("register", "a0"), ("register", "regs['a0']")]
    assert found("const t0 = performance.now(), a1 = b[1]; <caption id='t1'> f['zero']", words) == []


def test_a_new_instruction_set_does_not_make_words_of_the_shared_code_wrong():
    raw = rv32i()
    # As the RISC-V simulator RARS calls them
    raw["syscall"] += [{"number": 20 + n, "name": name} for n, name in enumerate(
        ["Exit", "Open", "Close", "Read", "Write", "LSeek", "Sbrk", "Time", "Sleep", "PrintString", "ReadString"])]
    words = check_platform.Words([*check_platform.tables(), as_json(raw)])
    assert check_platform.check(words=words)[0] == []


def test_a_whole_repository(tmp_path):
    def write(path, text):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")

    planted = "if name == 'lui':\n    pc = 0x00400000\n"
    write("isa/rv32i/table.json", json.dumps(as_json(rv32i())))
    write("isa/mips32/table.json", json.dumps(check_platform.tables()[0]))
    for path in ("backend/session.py", "backend/isa/codec.py", "frontend/src/lib/store.ts", "frontend/src/isa/derive.ts"):
        write(path, planted)
    for path in ("backend/isa/mips32/machine.py", "backend/tests/test_x.py", "frontend/src/isa/mips32/decode.ts",
                 "frontend/src/isa/rv32i/decode.ts", "backend/notes.txt"):
        write(path, planted)  # not shared code

    places, unused = check_platform.check(tmp_path, allowed={("backend/isa/codec.py", "lui"): "", ("backend/x.py", "lui"): ""})
    assert [(p.path, p.line, p.kind) for p in places] == [
        ("backend/session.py", 1, "mnemonic"), ("backend/session.py", 2, "address"),
        ("backend/isa/codec.py", 2, "address"),
        ("frontend/src/isa/derive.ts", 1, "mnemonic"), ("frontend/src/isa/derive.ts", 2, "address"),
        ("frontend/src/lib/store.ts", 1, "mnemonic"), ("frontend/src/lib/store.ts", 2, "address"),
    ]
    assert unused == [("backend/x.py", "lui")]
