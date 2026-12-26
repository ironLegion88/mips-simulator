#!/usr/bin/env python3
"""Finds what belongs to one instruction set in the code that every instruction set shares.

    python tools/check_platform.py      list what it finds; exit 1 if there is anything

An instruction set lives in backend/isa/<id>/ and frontend/src/isa/<id>/. All other Python files of
backend/ and all other files of frontend/src/ are shared, and there this reports

    register   a register by its name ($t0, EPC, epc), or by a number between the brackets of regs[...], and a
               register file other than the general registers by its id (cp0)
    mnemonic   an instruction, wherever its name is
    address    a number that is a limit of the memory map or a start value, in any notation
    number     another number of eight hex digits: an address, or an instruction as a word
    syscall    a system call by its name
    module     an instruction set by its id: in an import, in a path or as a string. The two registries
               may, because they are where the modules are found

The names and numbers come from isa/<id>/table.json, so a new instruction is covered without a change
here. This is a guard and not a proof: a text search cannot see every way to depend on a machine.
"""
import json
import os
import re
import sys
from collections import namedtuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRIES = ("backend/isa/__init__.py", "frontend/src/isa/index.ts")
SKIPPED = ("backend/tests/", "backend/venv/", "frontend/src/fonts/")

# Names that are also ordinary words, in any case: only a string that is nothing else counts
COMMON = {"add", "and", "b", "break", "call", "cause", "close", "compare", "count", "div", "exit", "j", "move", "not", "open",
          "or", "read", "status", "sub", "time", "write"}
# Mnemonics that also mean something else in code: only a string or a <code> element that starts with one counts.
# syscall is here because the texts mean any system call by it, whatever the instruction is called
ALSO_CODE = {"abs", "li", "mv", "seq", "syscall"}
# Registers that look like variables, such as the t0 and a1 of RISC-V, or hi and lo: only <code>t0</code> and regs["t0"] count
LIKE_A_VARIABLE = re.compile(r"[a-z]{1,2}\d{0,2}|zero")
MASK32 = 0xFFFFFFFF     # also the end of the last segment of some memory maps

TRACE = "a register file in version 1 of the trace format (docs/spec/trace-v1.md)"
STATE = "a part of the state, which has the registers of MIPS32 (docs/spec/isa-module-v1.md, What does not fit yet)"

# What stays, by file and text, and why
ALLOWED = {
    ("backend/timing_model.py", "read"): "an access of the cache model",
    ("backend/timing_model.py", "write"): "an access of the cache model",
    ("backend/timing_model.py", "seq"): "the number of an instruction in the pipeline, in what the timing model answers",
    ("backend/timing_model.py", "syscall"): "a class of instructions in the mix of the Profile page",
    ("backend/trace.py", "cp0"): TRACE,
    ("backend/trace.py", "fcc"): TRACE,
    ("backend/trace.py", "fpr"): TRACE,
    ("frontend/src/components/code/BitDecoder.tsx", "b"): "a React key",
    ("frontend/src/lib/types.ts", "badvaddr"): STATE,
    ("frontend/src/lib/types.ts", "cp0"): STATE,
    ("frontend/src/lib/types.ts", "epc"): STATE,
    ("frontend/src/lib/types.ts", "fcc"): STATE,
    ("frontend/src/lib/types.ts", "read"): "an access of the cache model",
    ("frontend/src/lib/types.ts", "write"): "an access of the cache model",
    ("frontend/src/lib/types.ts", "syscall"): "a class of instructions in the mix of the Profile page",
    ("frontend/src/lib/types.ts", "mips32"): "what a state without an id means, as isaOf() in the registry has it",
}

Finding = namedtuple("Finding", "path line kind text")


class Words:
    """What to look for: the names and numbers of the instruction sets in isa/."""

    def __init__(self, tables):
        self.ids = sorted(t["id"] for t in tables)
        self.registers, self.files, self.mnemonics, self.syscalls, self.addresses = set(), set(), set(), set(), set()
        for t in tables:
            self.mnemonics |= {x["name"] for x in t["instructions"]}
            self.files |= {file for file in t["registers"] if file != "gpr"}
            for f in t["registers"].values():
                lower = {name.lower() for name in f["names"].values()}
                self.registers |= set(f["names"].values()) | (lower - COMMON)
                self.addresses |= {*f["at_reset"].values(), *f["at_load"].values()}
            env = t["environment"]
            self.syscalls |= {s["name"] for s in env["syscalls"]}
            self.addresses |= {env["exception_vector"], *env["start"].values()}
            for s in env["segments"]:
                self.addresses |= {s["first"], s["last"], s["last"] + 1}
            for r in env["regions"]:
                self.addresses |= {r["first"], r["base"]}
        self.addresses -= {0, MASK32}

        def any_of(names):
            return "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) or r"(?!)"

        def names(kind, found, before=r"[\w$.]"):
            """A name anywhere, or a common one as a whole string."""
            common = {n for n in found if n.lower() in COMMON}
            return [(kind, re.compile(rf"(?<!{before})({any_of(found - common)})(?![\w$])")),
                    (kind, re.compile(rf"(?<=(['\"`]))({any_of(common)})(?=\1)"))]

        ids, variables = any_of(self.ids), {n for n in self.registers if LIKE_A_VARIABLE.fullmatch(n)}
        self.patterns = [
            *names("register", (self.registers - variables) | self.files, before=r"[\w$]"),
            ("register", re.compile(rf"(?<=<code>)({any_of(variables)})(?=</code>)")),
            ("register", re.compile(rf"\b(?:regs|registers)\[\s*(?:\d+|(['\"`])(?:{any_of(self.registers)})\1)\s*\]")),
            ("mnemonic", re.compile(rf"(?<=(['\"`]))({any_of(self.mnemonics)})(?=\1)")),
            ("mnemonic", re.compile(rf"(?:(?<=['\"`])|(?<=<code>))({any_of(self.mnemonics - COMMON)})(?=\s|</code>)")),
            ("mnemonic", re.compile(rf"(?<![\w$.-])({any_of(self.mnemonics - COMMON - ALSO_CODE)})(?![\w$-])")),
            *names("syscall", self.syscalls),
        ]
        # Longer than a line in Python: from backend.isa import (\n    codec,\n    mips32)
        self.imports = re.compile(r"^[ \t]*(?:from\s+\S+\s+)?import\s+(?:\([^)]*\)|[^\n]*)", re.M)
        self.id = re.compile(rf"(?<![\w-])({ids})(?![\w-])")
        self.id_in_text = re.compile(rf"(?<=isa[./])({ids})\b|(?<=['\"`])({ids})(?=['\"`])|(['\"`])[^'\"`\n]*/({ids})(?=[/.'\"`])")

    def modules(self, text, path):
        """(position, id) wherever the text names an instruction set by its id."""
        if path.endswith(".py"):
            for statement in self.imports.finditer(text):
                yield from ((statement.start() + m.start(), m.group()) for m in self.id.finditer(statement.group()))
        for m in self.id_in_text.finditer(text):
            yield m.end() - 1, m.group(1) or m.group(2) or m.group(4)


def tables(root=ROOT):
    found = []
    for name in sorted(os.listdir(os.path.join(root, "isa"))):
        path = os.path.join(root, "isa", name, "table.json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                found.append(json.load(f))
    return found


NUMBER = re.compile(r"(?<![\w.$#])(?:0[xX][0-9a-fA-F_]+|[0-9a-fA-F]{8}|\d[\d_]*)(?![\w.]*\w)")


def find(text, path, words):
    """What the text of the file `path` says about one instruction set."""
    found = set()
    if path not in REGISTRIES:
        found |= {Finding(path, text.count("\n", 0, at) + 1, "module", ident) for at, ident in words.modules(text, path)}
    for n, line in enumerate(text.split("\n"), 1):
        for kind, pattern in words.patterns:
            found |= {Finding(path, n, kind, m.group(0)) for m in pattern.finditer(line)}
        for m in NUMBER.finditer(line):
            digits = m.group(0).replace("_", "")
            values = {int(digits, 16)} if digits[:2] in ("0x", "0X") or len(digits) == 8 else set()
            if digits.isdigit():
                values.add(int(digits))
            if values & words.addresses:
                found.add(Finding(path, n, "address", m.group(0)))
            elif re.fullmatch(r"0[xX][0-9a-fA-F]{8}", digits) and values != {MASK32}:
                found.add(Finding(path, n, "number", m.group(0)))
    return sorted(found)


def shared_files(ids, root=ROOT):
    skipped = SKIPPED + tuple(f"{top}/isa/{i}/" for top in ("backend", "frontend/src") for i in ids)
    for top, endings in (("backend", (".py",)), ("frontend/src", (".ts", ".tsx", ".mjs", ".js", ".css"))):
        for folder, folders, names in os.walk(os.path.join(root, top)):
            at = os.path.relpath(folder, root).replace(os.sep, "/") + "/"
            folders[:] = sorted(d for d in folders if not (at + d + "/").startswith(skipped))
            yield from (at + name for name in sorted(names) if name.endswith(endings) and not (at + name).startswith(skipped))


def check(root=ROOT, allowed=None, words=None):
    """(what was found and is not allowed, what is allowed and was not found)"""
    allowed = ALLOWED if allowed is None else allowed
    words, found = words or Words(tables(root)), []
    for path in shared_files(words.ids, root):
        with open(os.path.join(root, path), encoding="utf-8") as f:
            found += find(f.read(), path, words)
    used = {(f.path, f.text) for f in found}
    return [f for f in found if (f.path, f.text) not in allowed], [key for key in allowed if key not in used]


def main():
    found, unused = check()
    for f in found:
        print(f"{f.path}:{f.line}: {f.kind} {f.text}")
    for path, text in unused:
        print(f"{path}: {text} is allowed in tools/check_platform.py but is not there any more")
    if found:
        print(f"\n{len(found)} place(s) in shared code name something of one instruction set. Put it in backend/isa/<id>/ or\n"
              "frontend/src/isa/<id>/, or read it from the module. If it has to stay, say why in ALLOWED.")
    sys.exit(1 if found or unused else 0)


if __name__ == "__main__":
    main()
