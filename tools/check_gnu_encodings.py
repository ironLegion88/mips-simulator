#!/usr/bin/env python3
"""Compares the word Opcodile assembles for every real instruction with GNU as.

    python tools/check_gnu_encodings.py [--keep DIR]

Writes one line per real instruction in the generated instruction table, assembles the lines with
Opcodile's assembler and with GNU binutils for MIPS (mips-linux-gnu-as and -ld, from the
binutils-mips-linux-gnu package), and compares the words. Exits 1 if any differ, apart from the
known differences listed in KNOWN. CI runs it in its own job.
"""
import argparse
import os
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend.isa import codec  # noqa: E402
from backend.isa.mips32._table import FORMATS, INSTRUCTIONS, OPERAND_TYPES  # noqa: E402
from backend.mips_assembler import MipsAssembler  # noqa: E402
from backend.mips_consts import REGISTER_MAP_REV  # noqa: E402

TEXT = 0x00400000
GNU = os.environ.get("GNU_PREFIX", "mips-linux-gnu-")

# Fields GNU as fills differently, with the reason; the rest of the word must still match.
KNOWN = {
    "clz": (("rt",), "GNU as copies rd into rt; MARS, and so Opcodile, leave rt 0"),
    "clo": (("rt",), "GNU as copies rd into rt; MARS, and so Opcodile, leave rt 0"),
}
# Lines GNU as would expand as a macro unless written another way
GNU_SPELLING = {
    "div": "div $zero, {}",      # two-operand div is a macro with divide-by-zero checks in GNU as
    "divu": "divu $zero, {}",
    "break": "break 1023, 1021",  # GNU as takes the code in two halves of 10 bits
}


def operand_text(type_name, position):
    """A distinct operand for each position: even registers (valid for doubles), negative signed
    immediates, unsigned ones with the top bit set, and branch and jump targets at a label."""
    spec = OPERAND_TYPES[type_name]
    kind = spec["kind"]
    if kind == "register":
        number = 2 * position + 6
        return {"gpr": REGISTER_MAP_REV[number], "fpr": f"$f{number}", "cp0": f"${number}"}[spec["file"]]
    if kind in ("pcrel", "pseudodirect"):
        return "target"
    if spec.get("signed") in (True, "either"):
        return "-8"
    return str((1 << spec["bits"]) - 3)


def sample_lines():
    """[(name, Opcodile line, GNU line)] for every real instruction."""
    lines = []
    for e in INSTRUCTIONS:
        if e["kind"] != "real":
            continue
        ops = [operand_text(t, i) for i, (_, t, _) in enumerate(e["operands"])]
        if "(" in e["syntax"]:                                  # rt, offset(rs)
            text = f"{ops[0]}, {ops[1]}({ops[2]})"
        else:
            text = ", ".join(ops)
        ours = f"{e['name']} {text}".strip()
        gnu = GNU_SPELLING[e["name"]].format(text) if e["name"] in GNU_SPELLING else ours
        lines.append((e["name"], ours, gnu))
    return lines


def assemble_ours(lines):
    source = ".text\nmain:\n" + "".join(f"  {ours}\n" for _, ours, _ in lines) + "target:\n  nop\n"
    result = MipsAssembler().assemble(source)
    if result["errors"]:
        sys.exit(f"Opcodile could not assemble the sample lines: {result['errors']}")
    return [int(m["hex"], 16) for m in result["machine_code"][:len(lines)]]


def assemble_gnu(lines, work):
    source = os.path.join(work, "all.s")
    with open(source, "w", encoding="utf-8") as f:
        f.write(".set noreorder\n.set noat\n.set nomacro\n.text\n.globl main\nmain:\n")
        f.writelines(f"  {gnu}\n" for _, _, gnu in lines)
        f.write("target:\n  nop\n")
    obj, exe, raw = (os.path.join(work, n) for n in ("all.o", "all", "all.bin"))
    for command in (
        [GNU + "as", "-march=mips32", "-mabi=32", "-EB", "-o", obj, source],
        # only .text matters; the ABI note sections would be placed on top of it at TEXT
        [GNU + "objcopy", "-R", ".MIPS.abiflags", "-R", ".reginfo", "-R", ".pdr", obj],
        [GNU + "ld", "-EB", f"-Ttext=0x{TEXT:08x}", "-e", "main", "-o", exe, obj],
        [GNU + "objcopy", "-O", "binary", "-j", ".text", exe, raw],
    ):
        done = subprocess.run(command, capture_output=True, text=True)
        if done.returncode:
            sys.exit(f"{' '.join(command[:1])} failed:\n{done.stderr}")
    with open(raw, "rb") as f:
        data = f.read()
    return [struct.unpack(">I", data[4 * i:4 * i + 4])[0] for i in range(len(lines))]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--keep", metavar="DIR", help="write the GNU files to DIR instead of a temporary folder")
    args = parser.parse_args(argv)
    lines = sample_lines()
    ours = assemble_ours(lines)
    if args.keep:
        os.makedirs(args.keep, exist_ok=True)
        theirs = assemble_gnu(lines, args.keep)
    else:
        with tempfile.TemporaryDirectory() as work:
            theirs = assemble_gnu(lines, work)

    by_name = {e["name"]: e for e in INSTRUCTIONS if e["kind"] == "real"}
    failures, known = [], []
    for (name, line, _), a, b in zip(lines, ours, theirs):
        if a == b:
            continue
        ignored = 0
        fields, reason = KNOWN.get(name, ((), ""))
        for field in fields:
            ignored |= codec.mask(FORMATS[by_name[name]["format"]]["fields"][field])
        row = f"{line:28} Opcodile 0x{a:08x}  GNU as 0x{b:08x}"
        if fields and (a & ~ignored) == (b & ~ignored):
            known.append(f"{row}  ({reason})")
        else:
            failures.append(row)
    print(f"{len(lines)} instructions: {len(lines) - len(failures) - len(known)} identical, "
          f"{len(known)} known differences, {len(failures)} unexpected.")
    for row in known:
        print("  known     ", row)
    for row in failures:
        print("  DIFFERENT ", row)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
