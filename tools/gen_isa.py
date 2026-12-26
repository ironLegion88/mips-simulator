#!/usr/bin/env python3
"""Generates the tables of each instruction set from isa/<id>/instructions.toml, registers.toml and environment.toml.

    python tools/gen_isa.py            rewrite the generated files
    python tools/gen_isa.py --check    exit 1 if any generated file is out of date

For each instruction set it writes
    backend/isa/<id>/_table.py               (used by the assembler, disassembler, simulator, timing model)
    frontend/src/isa/<id>/table.generated.ts (used by the client decoder, Convert and Learn)
    isa/<id>/table.json                      (for other tools)
    isa/<id>/golden.json                     (one word per instruction, which the Python and
                                              TypeScript decoders are both tested against)
Only this script reads TOML, through tomllib (Python 3.11 or later); the app imports the
generated files. The top of each file in isa/mips32/ describes its schema.
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend.isa import codec  # noqa: E402

OPERAND_KINDS = {
    "register": {"file", "even"},
    "immediate": {"bits", "signed"},
    "pcrel": {"bits", "base", "scale"},
    "pseudodirect": {"bits", "scale"},
    "condition": {"accepts"},
}
REAL_KEYS = {"name", "format", "fixed", "also_key", "syntax", "operands", "defaults", "leading", "reads", "writes",
             "class", "path", "traps", "memory", "group", "does", "note", "rtl", "origin"}
PSEUDO_KEYS = {"name", "kind", "syntax", "expander", "size_estimate", "group", "does", "note", "rtl", "origin",
               "format", "fixed", "class", "path"}
SOURCES = ("instructions.toml", "registers.toml", "environment.toml")
TOP_KEYS = {"isa", "formats", "operand_types", "instruction", "file", "syscall_number", "start", "segment", "region",
            "exceptions", "syscall"}
ACCESS = {"load", "store", "fetch"}
INPUT_KINDS = {"int", "float", "double", "string", "char"}      # what the console can ask for
POINTERS = {"global", "stack", "frame"}
PCREL_BASES = ("pc", "pc+4")
_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_TOKEN = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(?:\(([A-Za-z_][A-Za-z0-9_]*)\))?$")
_PIECE = re.compile(r"^(\d+)(?::(\d+))?(?:>(\d+)(?::(\d+))?)?$")
_RANGE = re.compile(r"^(\d+)(?:-(\d+))?$")


class SchemaError(ValueError):
    pass


def _fail(where, message):
    raise SchemaError(f"{where}: {message}")


def parse_field(where, spec):
    """'15:0', '17' or a list of 'hi:lo>vhi:vlo' pieces -> tuple of (hi, lo, at)."""
    parts = spec if isinstance(spec, list) else [spec]
    pieces = []
    for part in parts:
        m = _PIECE.match(str(part).replace(" ", ""))
        if not m:
            _fail(where, f"bad bit range {part!r}")
        hi = int(m.group(1))
        lo = int(m.group(2)) if m.group(2) is not None else hi
        if hi < lo:
            _fail(where, f"bit range {part!r} runs low to high")
        if m.group(3) is None:
            if len(parts) > 1:
                _fail(where, f"piece {part!r} of a split field must say which value bits it holds ('hi:lo>vhi:vlo')")
            at = 0
        else:
            vhi = int(m.group(3))
            vlo = int(m.group(4)) if m.group(4) is not None else vhi
            if vhi - vlo != hi - lo:
                _fail(where, f"piece {part!r} maps {hi - lo + 1} word bits onto {vhi - vlo + 1} value bits")
            at = vlo
        pieces.append((hi, lo, at))
    return tuple(pieces)


def parse_syntax(where, syntax):
    """'rt, offset(rs)' -> ['rt', 'offset', 'rs']."""
    if not syntax.strip():
        return []
    names = []
    for token in syntax.split(","):
        m = _TOKEN.match(token.strip())
        if not m:
            _fail(where, f"cannot read operand {token.strip()!r} in syntax {syntax!r}")
        names += [g for g in m.groups() if g]
    if len(set(names)) != len(names):
        _fail(where, f"an operand appears twice in syntax {syntax!r}")
    return names


def _int(where, value):
    if isinstance(value, bool) or not isinstance(value, int):
        _fail(where, f"expected an integer, got {value!r}")
    return value


def _keys(where, entry, required, optional=()):
    """Fails unless the entry has every required key and none that is in neither list."""
    for key in required:
        if key not in entry:
            _fail(where, f"missing {key!r}")
    unknown = set(entry) - set(required) - set(optional)
    if unknown:
        _fail(where, f"unknown keys {sorted(unknown)}")


def _once(where, entries, key):
    """Fails if two entries have the same value for the key."""
    seen = set()
    for e in entries:
        if e[key] in seen:
            _fail(where, f"{key} {e[key]!r} is there twice")
        seen.add(e[key])


def _by_number(where, table, numbers):
    """A table that goes by register number, which TOML gives as text."""
    out = {}
    for k, v in table.items():
        if not k.isdecimal() or int(k) not in numbers:
            _fail(where, f"{k!r} is not the number of a register")
        out[int(k)] = v
    return dict(sorted(out.items()))


def build_registers(raw):
    """The register files by id; the tables in them go by register number."""
    files, timing = {}, {}
    for n, f in enumerate(raw.get("file") or []):
        where = f"register file {f.get('id', n + 1)!r}"
        _keys(where, f, ("id", "count", "width", "names"),
              ("numeric", "zero", "timing_base", "at_reset", "at_load", "pointers", "captions", "roles"))
        if f["id"] in files:
            _fail(where, "defined twice")
        count, width = _int(where, f["count"]), _int(where, f["width"])
        if isinstance(f["names"], list):
            if len(f["names"]) != count:
                _fail(where, f"{len(f['names'])} names for {count} registers")
            names = dict(enumerate(f["names"]))
        else:
            names = _by_number(f"{where} names", f["names"], range(count))
        if len({name.lower() for name in names.values()}) != len(names):
            _fail(where, "two registers have the same name")

        tables = {k: _by_number(f"{where} {k}", f.get(k) or {}, names) for k in ("at_reset", "at_load", "captions")}
        for key in ("at_reset", "at_load"):
            for number, value in tables[key].items():
                if not 0 <= _int(f"{where} {key}", value) < (1 << width):
                    _fail(f"{where} {key}", f"the value of register {number} does not fit")
        pointers = dict(f.get("pointers") or {})
        if set(pointers) - POINTERS:
            _fail(where, f"pointers must be some of {sorted(POINTERS)}")
        for number in [*pointers.values(), *([f["zero"]] if "zero" in f else [])]:
            if number not in names:
                _fail(where, f"{number!r} is not the number of a register")

        roles = {}
        for span, text in (f.get("roles") or {}).items():
            m = _RANGE.match(span) or _fail(f"{where} roles", f"{span!r} is neither a number nor a range like 4-7")
            for number in range(int(m.group(1)), int(m.group(2) or m.group(1)) + 1):
                if number not in names or number in roles:
                    _fail(f"{where} roles", f"register {number} does not exist or has a role already")
                roles[number] = text
        if roles and len(roles) != len(names):
            _fail(f"{where} roles", f"none for registers {sorted(set(names) - set(roles))}")

        base = f.get("timing_base")
        if base is not None:
            for number in range(_int(where, base), base + count):
                if number in timing:
                    _fail(where, f"timing number {number} belongs to {timing[number]!r} already")
                timing[number] = f["id"]
        files[f["id"]] = {"id": f["id"], "count": count, "width": width, "names": names,
                          "numeric": f.get("numeric"), "zero": f.get("zero"), "timing_base": base,
                          "at_reset": tables["at_reset"], "at_load": tables["at_load"], "pointers": pointers,
                          "captions": tables["captions"], "roles": dict(sorted(roles.items()))}
    if not files:
        _fail("[[file]]", "no register files")
    return files


def resolve_register(where, item, files):
    """A "file.register" that gives the register by number or by name, always as "file.number"."""
    file, _, register = item.partition(".")
    for number, name in (files[file]["names"] if file in files else {}).items():
        if register.lower() in (str(number), name.lower()):
            return f"{file}.{number}"
    return _fail(where, f"{item!r} is not the 'file.register' of any register")


def build_environment(raw, files, word_bits):
    """Where the parts of a program start, the memory map, the exceptions and the system calls."""
    _keys("environment", raw, ("syscall_number", "start", "segment", "region", "exceptions", "syscall"), TOP_KEYS)
    syscall_number = resolve_register("syscall_number", raw["syscall_number"], files)
    top = (1 << word_bits) - 1

    segments = []
    for s in raw["segment"]:
        where = f"segment {s.get('id')!r}"
        _keys(where, s, ("id", "first", "last", "access"))
        below = segments[-1]["last"] if segments else -1
        if not below < _int(where, s["first"]) <= _int(where, s["last"]) <= top:
            _fail(where, "segments go from the lowest address to the highest and do not overlap")
        if not s["access"] or set(s["access"]) - ACCESS:
            _fail(where, f"access must be some of {sorted(ACCESS)}")
        segments.append({k: s[k] for k in ("id", "first", "last", "access")})
    _once("segments", segments, "id")

    def segment_at(where, address, access):
        for s in segments:
            if s["first"] <= _int(where, address) <= s["last"] and set(access) <= set(s["access"]):
                return s
        return _fail(where, f"0x{address:08x} is in no segment that allows {' and '.join(access)}")

    start = raw["start"]
    _keys("[start]", start, ("text", "data", "heap"))
    segment_at("[start] text", start["text"], ["fetch"])
    data, heap = (segment_at(f"[start] {k}", start[k], ["load", "store"]) for k in ("data", "heap"))
    if data is not heap or start["data"] >= start["heap"]:
        _fail("[start]", "the heap must start above the data, in the same segment")

    regions = []
    for r in raw["region"]:
        where = f"region {r.get('id')!r}"
        _keys(where, r, ("id", "label", "first"), ("name", "note", "base", "pointer"))
        end = regions[-1]["first"] if regions else top + 1
        if not 0 <= _int(where, r["first"]) < end:
            _fail(where, "regions go from the highest address to the lowest")
        base = _int(where, r.get("base", r["first"]))
        if not r["first"] <= base < end:
            _fail(where, "its base is outside it")
        pointer = r.get("pointer")
        if pointer not in (None, "pc"):
            pointer = resolve_register(where, pointer, files)
        regions.append({"id": r["id"], "label": r["label"], "first": r["first"], "base": base,
                        "name": r.get("name"), "note": r.get("note"), "pointer": pointer})
    _once("regions", regions, "id")
    if not regions or regions[-1]["first"] != 0:
        _fail("regions", "the lowest one must start at 0, so that every address is in one")

    exceptions = raw["exceptions"]
    _keys("[exceptions]", exceptions, ("vector", "cause"))
    segment_at("[exceptions] vector", exceptions["vector"], ["fetch"])
    causes = []
    for c in exceptions["cause"]:
        where = f"exception cause {c.get('code')!r}"
        _keys(where, c, ("code", "name", "text"), ("trap", "raised"))
        causes.append({"code": _int(where, c["code"]), "name": c["name"], "text": c["text"],
                       "trap": c.get("trap"), "raised": c.get("raised", True)})
    _once("exception causes", causes, "code")
    _once("exception causes", causes, "name")

    syscalls = []
    for s in raw["syscall"]:
        where = f"syscall {s.get('number')!r}"
        _keys(where, s, ("number", "name"), ("args", "result", "input", "input_when"))
        if "input" in s and s["input"] not in INPUT_KINDS:
            _fail(where, f"input must be one of {sorted(INPUT_KINDS)}")
        if "input_when" in s and "input" not in s:
            _fail(where, "input_when is only for one that has an input")
        syscalls.append({"number": _int(where, s["number"]), "name": s["name"], "args": s.get("args", ""),
                         "result": s.get("result", ""), "input": s.get("input"), "input_when": s.get("input_when")})
    _once("syscalls", syscalls, "number")
    _once("syscalls", syscalls, "name")
    return {"syscall_number": syscall_number, "start": dict(start), "segments": segments, "regions": regions,
            "exception_vector": exceptions["vector"], "exception_causes": causes, "syscalls": syscalls}


def build(raw):
    """The checked, normalised tables of one instruction set, from its parsed TOML files put together."""
    _keys("the TOML files", raw, ("isa",), TOP_KEYS)
    isa = raw["isa"]
    _keys("[isa]", isa, ("id", "name", "word_bits", "byte_order", "classes", "paths"),
          ("field_labels", "opcode_names", "unmatched_classes"))
    word_bits = _int("[isa] word_bits", isa["word_bits"])
    word_mask = (1 << word_bits) - 1
    registers = build_registers(raw)
    environment = build_environment(raw, registers, word_bits)
    traps = {c["trap"] for c in environment["exception_causes"]} - {None}
    classes, paths = list(isa["classes"]), list(isa["paths"])

    formats = {}
    for fname, f in (raw.get("formats") or {}).items():
        where = f"[formats.{fname}]"
        fields = {name: parse_field(f"{where} {name}", spec) for name, spec in (f.get("fields") or {}).items()}
        if not fields:
            _fail(where, "no fields")
        used = 0
        for name, pieces in fields.items():
            if any(hi >= word_bits for hi, _, _ in pieces):
                _fail(where, f"field {name} lies outside a {word_bits}-bit word")
            bits = codec.mask(pieces)
            if used & bits:
                _fail(where, f"field {name} overlaps another field")
            used |= bits
        key = list(f.get("key") or [])
        sources = list(f.get("sources") or [])
        for name in key + sources:
            if name not in fields:
                _fail(where, f"{name!r} in key or sources is not a field")
        if not key:
            _fail(where, "no key fields")
        unknown = set(f) - {"fields", "key", "family", "sources"}
        if unknown:
            _fail(where, f"unknown keys {sorted(unknown)}")
        formats[fname] = {"fields": fields, "key": key, "family": f.get("family", fname), "sources": sources}

    if len({f["fields"][f["key"][0]] for f in formats.values()}) > 1:
        _fail("[formats]", "the first key field, the opcode, must be the same bits in every format")

    operand_types = {}
    for tname, t in (raw.get("operand_types") or {}).items():
        where = f"[operand_types.{tname}]"
        kind = t.get("kind")
        if kind not in OPERAND_KINDS:
            _fail(where, f"kind must be one of {sorted(OPERAND_KINDS)}")
        extra = set(t) - OPERAND_KINDS[kind] - {"kind", "doc"}
        if extra:
            _fail(where, f"keys {sorted(extra)} do not apply to kind {kind!r}")
        if kind == "register" and t.get("file") not in registers:
            _fail(where, f"file must be one of {list(registers)}")
        if kind == "immediate" and t.get("signed") not in (True, False, "either"):
            _fail(where, "signed must be true, false or \"either\"")
        if kind == "pcrel" and t.get("base") not in PCREL_BASES:
            _fail(where, f"base must be one of {list(PCREL_BASES)}")
        if "bits" in t:
            _int(where, t["bits"])
        operand_types[tname] = {k: v for k, v in t.items() if k != "doc"}

    labels = dict(isa.get("field_labels") or {})
    by_opcode = {"opcode_names": {}, "unmatched_classes": {}}
    for key, table in by_opcode.items():
        for k, v in (isa.get(key) or {}).items():
            try:
                table[int(k, 0)] = v
            except ValueError:
                _fail(f"[isa] {key}", f"key {k!r} is not a number")
    for opcode, name in by_opcode["unmatched_classes"].items():
        if opcode not in by_opcode["opcode_names"]:
            _fail("[isa] unmatched_classes", f"opcode 0x{opcode:02x} has no name in opcode_names")
        if name not in classes:
            _fail("[isa] unmatched_classes", f"class must be one of {classes}")

    instructions = []
    real_names, pseudo_names = {}, {}
    for n, e in enumerate(raw.get("instruction") or []):
        name = e.get("name") or _fail(f"instruction #{n + 1}", "no name")
        kind = e.get("kind", "real")
        where = f"{kind} instruction {name!r}"
        if kind not in ("real", "pseudo"):
            _fail(where, "kind must be \"real\" or \"pseudo\"")
        allowed = REAL_KEYS if kind == "real" else PSEUDO_KEYS
        extra = set(e) - allowed - {"kind"}
        if extra:
            _fail(where, f"unknown keys {sorted(extra)}")
        names = real_names if kind == "real" else pseudo_names
        if name in names:
            _fail(where, "defined twice")
        names[name] = len(instructions)
        syntax = e.get("syntax")
        if not isinstance(syntax, str):
            _fail(where, "syntax must be a string")

        entry = {"name": name, "kind": kind, "format": e.get("format"), "syntax": syntax, "operands": [],
                 "defaults": {}, "leading": None, "fixed": {}, "base": None, "mask": None, "match": None,
                 "word": None, "reads": [], "writes": [], "class": e.get("class"), "path": e.get("path"),
                 "traps": list(e.get("traps") or []), "memory": None, "group": e.get("group"),
                 "does": e.get("does"), "note": e.get("note"), "rtl": e.get("rtl"), "origin": e.get("origin"),
                 "expander": None, "size_estimate": None}

        decodable = kind == "real" or "fixed" in e
        if decodable:
            fmt = formats.get(entry["format"]) or _fail(where, f"unknown format {entry['format']!r}")
            fixed = dict(e.get("fixed") or {})
            if "word" in fixed:
                if len(fixed) != 1:
                    _fail(where, "fixed = { word = ... } cannot name other fields")
                word = _int(where, fixed["word"])
                if not 0 <= word <= word_mask:
                    _fail(where, "fixed word does not fit")
                entry.update(base=word, mask=word_mask, match=word, word=word, fixed={"word": word})
            else:
                base = match = bits = 0
                for fname, value in fixed.items():
                    if fname not in fmt["fields"]:
                        _fail(where, f"fixed field {fname!r} is not in format {entry['format']}")
                    pieces = fmt["fields"][fname]
                    if not 0 <= _int(where, value) < (1 << codec.width(pieces)):
                        _fail(where, f"fixed {fname} = {value} does not fit the field")
                    base = codec.insert(base, pieces, value)
                for fname in fmt["key"] + list(e.get("also_key") or []):
                    if fname not in fixed:
                        _fail(where, f"key field {fname!r} of format {entry['format']} must be fixed")
                    match = codec.insert(match, fmt["fields"][fname], fixed[fname])
                    bits |= codec.mask(fmt["fields"][fname])
                entry.update(base=base, mask=bits, match=match, fixed=fixed)
            if entry["class"] not in classes:
                _fail(where, f"class must be one of {classes}")
            if entry["path"] not in paths:
                _fail(where, f"path must be one of {paths}")
        elif any(k in e for k in ("format", "class", "path")):
            _fail(where, "format, class and path belong only to entries that decode (fixed = { word = ... })")

        if kind == "real":
            order = parse_syntax(where, syntax)
            specs = e.get("operands") or {}
            if set(specs) != set(order):
                _fail(where, f"operands {sorted(specs)} do not match the names in syntax {order}")
            fmt = formats[entry["format"]]
            for oname in order:
                spec = specs[oname]
                if isinstance(spec, str):
                    spec = {"type": spec}
                tname, field = spec.get("type"), spec.get("field", oname)
                if tname not in operand_types:
                    _fail(where, f"operand {oname!r} has unknown type {tname!r}")
                if operand_types[tname]["kind"] == "condition":
                    _fail(where, f"operand {oname!r}: condition types are only for 'leading'")
                if field not in fmt["fields"]:
                    _fail(where, f"operand {oname!r} goes in field {field!r}, which format {entry['format']} lacks")
                if field in entry["fixed"] or "word" in entry["fixed"]:
                    _fail(where, f"operand {oname!r} goes in fixed field {field!r}")
                entry["operands"].append([oname, tname, field])
            defaults = dict(e.get("defaults") or {})
            if list(defaults) != order[:len(defaults)]:
                _fail(where, "defaults must name the leading operands, in syntax order")
            entry["defaults"] = {k: _int(where, v) for k, v in defaults.items()}
            leading = e.get("leading")
            if leading is not None and operand_types.get(leading, {}).get("kind") != "condition":
                _fail(where, "leading must name a condition operand type")
            entry["leading"] = leading
            register_operands = {o[0]: operand_types[o[1]] for o in entry["operands"]
                                 if operand_types[o[1]]["kind"] == "register"}
            for key in ("reads", "writes"):
                for item in e.get(key) or []:
                    if item not in register_operands:
                        if "." not in item:
                            _fail(where, f"{key} item {item!r} is neither a register operand nor 'file.register'")
                        item = resolve_register(f"{where} {key}", item, registers)
                    entry[key].append(item)
            if set(entry["traps"]) - traps:
                _fail(where, f"traps must be some of {sorted(traps)}, as the exception causes call them")
            if "memory" in e:
                if entry["class"] not in ("load", "store"):
                    _fail(where, "memory is only for loads and stores")
                memory = dict(e["memory"])
                if set(memory) - {"size", "signed"} or "size" not in memory:
                    _fail(where, "memory = { size = N, signed = true|false }")
                entry["memory"] = memory
        else:
            entry["expander"] = e.get("expander") or _fail(where, "pseudo-instructions need an expander")
            if "size_estimate" in e:
                entry["size_estimate"] = _int(where, e["size_estimate"])
        instructions.append(entry)

    # Decode table: one dict per key mask; exact words first, then the others by mask.
    decodable = [(i, x) for i, x in enumerate(instructions) if x["mask"] is not None]
    for a_pos, (ai, a) in enumerate(decodable):
        for bi, b in decodable[a_pos + 1:]:
            if (a["match"] ^ b["match"]) & a["mask"] & b["mask"]:
                continue
            exact = word_mask in (a["mask"], b["mask"])
            if a["mask"] == b["mask"] or not exact:
                _fail(f"{a['kind']} instruction {a['name']!r}", f"can decode the same word as {b['name']!r}")
    masks = {}
    for i, x in decodable:
        masks.setdefault(x["mask"], {})[x["match"]] = i
    order = sorted(masks, key=lambda m: (m != word_mask, -bin(m).count("1"), m))
    decode = [[m, sorted(masks[m].items())] for m in order]

    return {"id": isa["id"], "name": isa["name"], "word_bits": word_bits, "byte_order": isa["byte_order"],
            "classes": classes, "paths": paths, "field_labels": labels,
            **{key: dict(sorted(table.items())) for key, table in by_opcode.items()},
            "formats": formats, "operand_types": operand_types, "instructions": instructions,
            "decode": decode,
            "real": dict(sorted(real_names.items())), "pseudo": dict(sorted(pseudo_names.items())),
            "registers": registers, "environment": environment}


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

# Written in hex in _table.py: words, addresses and the values registers start with
HEX_KEYS = {"base", "mask", "match", "word", "start", "first", "last", "exception_vector", "at_reset", "at_load"}


def _py(value, hex_ints=False):
    if isinstance(value, bool) or value is None:
        return repr(value)
    if isinstance(value, int):
        return f"0x{value:08x}" if hex_ints else repr(value)
    if isinstance(value, str):
        return repr(value)
    if isinstance(value, (list, tuple)):
        inner = ", ".join(_py(v, hex_ints) for v in value)
        return f"({inner},)" if len(value) == 1 else f"({inner})"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{_py(k)}: {_py(v, hex_ints or k in HEX_KEYS)}" for k, v in value.items()) + "}"
    raise TypeError(value)


def render_python(t, source):
    lines = [f"# Generated by tools/gen_isa.py from {source}. Do not edit:",
             "# change the TOML and run `python tools/gen_isa.py`.",
             '"""The instructions, registers and environment of ' + t["name"] + ' as data. ' + source
             + ' say what each key means."""',
             "",
             f"ID = {t['id']!r}", f"NAME = {t['name']!r}", f"WORD_BITS = {t['word_bits']}",
             f"BYTE_ORDER = {t['byte_order']!r}",
             f"CLASSES = {_py(t['classes'])}", f"PATHS = {_py(t['paths'])}",
             f"FIELD_LABELS = {_py(t['field_labels'])}",
             *(f"{key.upper()} = {{" + ", ".join(f"0x{k:02x}: {v!r}" for k, v in t[key].items()) + "}"
               for key in ("opcode_names", "unmatched_classes")),
             "", "FORMATS = {"]
    lines += [f"    {k!r}: {_py(v)}," for k, v in t["formats"].items()]
    lines += ["}", "", "OPERAND_TYPES = {"]
    lines += [f"    {k!r}: {_py(v)}," for k, v in t["operand_types"].items()]
    lines += ["}", "", "INSTRUCTIONS = ("]
    lines += [f"    {_py(e)},  # {i}" for i, e in enumerate(t["instructions"])]
    lines += [")", "", "# (mask, {match: index into INSTRUCTIONS}); exact words first", "DECODE = ("]
    for m, matches in t["decode"]:
        lines.append(f"    (0x{m:08x}, {{" + ", ".join(f"0x{k:08x}: {v}" for k, v in matches) + "}),")
    lines += [")", "", "# Index into INSTRUCTIONS by name", f"REAL = {_py(t['real'])}", f"PSEUDO = {_py(t['pseudo'])}"]
    lines += ["", "# Register files by id; the tables in them go by register number", "REGISTERS = {"]
    lines += [f"    {k!r}: {_py(v)}," for k, v in t["registers"].items()]
    lines += ["}", "", "# Memory, exceptions and system calls", "ENVIRONMENT = {"]
    for k, v in t["environment"].items():
        if isinstance(v, list):
            lines += [f"    {k!r}: ("] + [f"        {_py(x)}," for x in v] + ["    ),"]
        else:
            lines.append(f"    {k!r}: {_py(v, k in HEX_KEYS)},")
    lines += ["}", ""]
    return "\n".join(lines)


TS_TYPES = """export type FieldPiece = readonly [hi: number, lo: number, at: number];

export interface FormatSpec {
  readonly fields: Readonly<Record<string, readonly FieldPiece[]>>;
  /** Fields that identify the instruction when decoding. */
  readonly key: readonly string[];
  /** Textbook format letter shown to learners: R, I, J, FR or FI. */
  readonly family: string;
  /** Register-read order of the format's source fields. */
  readonly sources: readonly string[];
}

export interface OperandTypeSpec {
  readonly kind: 'register' | 'immediate' | 'pcrel' | 'pseudodirect' | 'condition';
  readonly file?: string;
  readonly even?: boolean;
  readonly bits?: number;
  readonly signed?: boolean | 'either';
  readonly base?: string;
  readonly scale?: number;
  readonly accepts?: readonly string[];
}

/** [operand name, operand type, field it is encoded in] */
export type OperandSpec = readonly [name: string, type: string, field: string];

export interface InstrSpec {
  readonly name: string;
  readonly kind: 'real' | 'pseudo';
  readonly format: string | null;
  readonly syntax: string;
  readonly operands: readonly OperandSpec[];
  readonly defaults: Readonly<Record<string, number>>;
  readonly leading: string | null;
  readonly fixed: Readonly<Record<string, number>>;
  readonly base: number | null;
  readonly mask: number | null;
  readonly match: number | null;
  readonly word: number | null;
  readonly reads: readonly string[];
  readonly writes: readonly string[];
  readonly class: string | null;
  readonly path: string | null;
  readonly traps: readonly string[];
  readonly memory: { readonly size: number; readonly signed?: boolean } | null;
  readonly group: string | null;
  readonly does: string | null;
  readonly note: string | null;
  readonly rtl: string | null;
  readonly origin: string | null;
  readonly expander: string | null;
  readonly size_estimate: number | null;
}

export interface RegisterFileSpec {
  readonly id: string;
  /** How many register numbers there are; only those in `names` are registers. */
  readonly count: number;
  readonly width: number;
  readonly names: Readonly<Record<number, string>>;
  /** What comes before the number where a register is written by number: "$" for $8. */
  readonly numeric: string | null;
  readonly zero: number | null;
  /** The pipeline model's number for register 0, or null where it does not track the file. */
  readonly timing_base: number | null;
  readonly at_reset: Readonly<Record<number, number>>;
  readonly at_load: Readonly<Record<number, number>>;
  readonly pointers: { readonly global?: number; readonly stack?: number; readonly frame?: number };
  readonly captions: Readonly<Record<number, string>>;
  readonly roles: Readonly<Record<number, string>>;
}

export interface SegmentSpec {
  readonly id: string;
  /** Lowest and highest address, both included. */
  readonly first: number;
  readonly last: number;
  readonly access: readonly ('load' | 'store' | 'fetch')[];
}

/** How the pages name the addresses from `first` up to the region above. */
export interface RegionSpec {
  readonly id: string;
  readonly label: string;
  readonly first: number;
  /** The address that the Memory page lists. */
  readonly base: number;
  /** Null for a region that the Memory page does not list. */
  readonly name: string | null;
  readonly note: string | null;
  /** "file.register" or "pc". */
  readonly pointer: string | null;
}

export interface CauseSpec {
  readonly code: number;
  readonly name: string;
  readonly text: string;
  readonly trap: string | null;
  /** False for one that is only described: nothing in the simulator raises it. */
  readonly raised: boolean;
}

export interface SyscallSpec {
  readonly number: number;
  readonly name: string;
  readonly args: string;
  readonly result: string;
  readonly input: 'int' | 'float' | 'double' | 'string' | 'char' | null;
  /** When it waits for its input, or null if it always does. */
  readonly input_when: string | null;
}

export interface Environment {
  /** The register that holds the number of the system call, as "file.register". */
  readonly syscall_number: string;
  /** Where a program's instructions, its data and its heap begin. */
  readonly start: { readonly text: number; readonly data: number; readonly heap: number };
  /** Lowest first. */
  readonly segments: readonly SegmentSpec[];
  /** Highest first. */
  readonly regions: readonly RegionSpec[];
  readonly exception_vector: number;
  readonly exception_causes: readonly CauseSpec[];
  readonly syscalls: readonly SyscallSpec[];
}

export interface IsaTable {
  readonly id: string;
  readonly name: string;
  readonly word_bits: number;
  readonly byte_order: string;
  readonly classes: readonly string[];
  readonly paths: readonly string[];
  readonly field_labels: Readonly<Record<string, string>>;
  readonly opcode_names: Readonly<Record<number, string>>;
  /** The class of a word that has one of these opcodes and matches no instruction. For other opcodes it is "other". */
  readonly unmatched_classes: Readonly<Record<number, string>>;
  readonly formats: Readonly<Record<string, FormatSpec>>;
  readonly operand_types: Readonly<Record<string, OperandTypeSpec>>;
  readonly instructions: readonly InstrSpec[];
  /** [mask, [[match, index into instructions], ...]], exact words first. */
  readonly decode: readonly (readonly [number, readonly (readonly [number, number])[]])[];
  readonly real: Readonly<Record<string, number>>;
  readonly pseudo: Readonly<Record<string, number>>;
}
"""


def _js(value):
    return json.dumps(value, ensure_ascii=False, separators=(", ", ": "))


def _json_ready(t):
    """The table with integer dict keys as strings, as JSON needs."""
    return json.loads(json.dumps(t))


def render_ts(t, source):
    j = _json_ready(t)
    head = {k: j[k] for k in ("id", "name", "word_bits", "byte_order", "classes", "paths", "field_labels",
                              "opcode_names", "unmatched_classes")}
    lines = [f"// Generated by tools/gen_isa.py from {source}. Do not edit:",
             "// change the TOML and run `python tools/gen_isa.py`.", "", TS_TYPES,
             f"export const {t['id'].upper()}: IsaTable = {{"]
    lines += [f"  {k}: {_js(v)}," for k, v in head.items()]
    lines += ["  formats: {"] + [f"    {_js(k)}: {_js(v)}," for k, v in j["formats"].items()] + ["  },"]
    lines += ["  operand_types: {"] + [f"    {_js(k)}: {_js(v)}," for k, v in j["operand_types"].items()] + ["  },"]
    lines += ["  instructions: ["] + [f"    {_js(e)}," for e in j["instructions"]] + ["  ],"]
    lines += ["  decode: ["] + [f"    {_js(d)}," for d in j["decode"]] + ["  ],"]
    lines += [f"  real: {_js(j['real'])},", f"  pseudo: {_js(j['pseudo'])},", "};", ""]
    lines += ["/** Register files by id. */", "export const REGISTERS: Readonly<Record<string, RegisterFileSpec>> = {"]
    lines += [f"  {_js(k)}: {_js(v)}," for k, v in j["registers"].items()] + ["};", ""]
    lines += ["/** Memory, exceptions and system calls. */", "export const ENVIRONMENT: Environment = {"]
    for k, v in j["environment"].items():
        if isinstance(v, list):
            lines += [f"  {k}: ["] + [f"    {_js(x)}," for x in v] + ["  ],"]
        else:
            lines.append(f"  {k}: {_js(v)},")
    lines += ["};", ""]
    return "\n".join(lines)


def render_json(t, source):
    """JSON with a line for each format, operand type, instruction, decode group, register file and part
    of the environment."""
    j = {"generated_from": source, **_json_ready(t)}
    lines = []
    for k, v in j.items():
        if k in ("formats", "operand_types", "registers", "environment"):
            body = "{\n" + ",\n".join(f"    {_js(name)}: {_js(x)}" for name, x in v.items()) + "\n  }"
        elif k in ("instructions", "decode"):
            body = "[\n" + ",\n".join(f"    {_js(x)}" for x in v) + "\n  ]"
        else:
            body = _js(v)
        lines.append(f"  {_js(k)}: {body}")
    return "{\n" + ",\n".join(lines) + "\n}\n"


def _signed(spec):
    return spec["kind"] == "pcrel" or (spec["kind"] == "immediate" and spec.get("signed") in (True, "either"))


def _golden_value(spec, position):
    """An operand value for a golden word: registers are distinct, even (valid for a double's
    register pair) and nonzero; signed fields are negative and unsigned ones have their top bit
    set, so a decoder that swaps two fields or gets a sign wrong gives a different answer."""
    if spec["kind"] == "register":
        return 2 * position + 6
    if _signed(spec):
        return -8
    return (1 << spec["bits"]) - 3


def golden_cases(t):
    """One word per instruction that has an encoding, with its name and operand values."""
    cases = []
    for e in t["instructions"]:
        if e["base"] is None:
            continue
        fields = t["formats"][e["format"]]["fields"] if e["format"] else {}
        word, operands = e["base"], {}
        for position, (name, type_name, field) in enumerate(e["operands"]):
            spec = t["operand_types"][type_name]
            value = _golden_value(spec, position)
            word = codec.insert(word, fields[field], value)
            operands[name] = value
        cases.append({"name": e["name"], "word": word, "operands": operands})
    return cases


def render_golden(t, source):
    """isa/<id>/golden.json: words every decoder of this instruction set must agree on."""
    head = {"generated_from": source, "isa": t["id"],
            "about": "One word per instruction with an encoding, its name, and its operand values: "
                     "register numbers, and immediates sign-extended where the operand type is signed."}
    lines = [f"  {_js(k)}: {_js(v)}," for k, v in head.items()]
    body = ",\n".join(f"    {_js(c)}" for c in golden_cases(t))
    return "{\n" + "\n".join(lines) + '\n  "cases": [\n' + body + "\n  ]\n}\n"


def load(isa_dir):
    """The TOML files of one isa/<id>/ directory, put together."""
    import tomllib

    raw = {}
    for name in SOURCES:
        path = os.path.join(isa_dir, name)
        if not os.path.isfile(path):
            _fail(path, "missing")
        with open(path, "rb") as f:
            part = tomllib.load(f)
        if set(raw) & set(part):
            _fail(path, f"{sorted(set(raw) & set(part))} is in another of the files already")
        raw.update(part)
    return raw


def outputs(isa_dir):
    """[(path, text)] for one isa/<id>/ directory."""
    table = build(load(isa_dir))
    ident = table["id"]
    if os.path.basename(isa_dir) != ident:
        _fail(isa_dir, f"[isa] id {ident!r} must match the directory's name")
    source = f"isa/{ident}/*.toml"
    return [
        (os.path.join(ROOT, "backend", "isa", ident, "_table.py"), render_python(table, source)),
        (os.path.join(ROOT, "frontend", "src", "isa", ident, "table.generated.ts"), render_ts(table, source)),
        (os.path.join(ROOT, "isa", ident, "table.json"), render_json(table, source)),
        (os.path.join(ROOT, "isa", ident, "golden.json"), render_golden(table, f"isa/{ident}/instructions.toml")),
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="fail if a generated file is out of date")
    args = parser.parse_args(argv)
    isa_root = os.path.join(ROOT, "isa")
    dirs = sorted(os.path.join(isa_root, d) for d in os.listdir(isa_root)
                  if os.path.isfile(os.path.join(isa_root, d, "instructions.toml")))
    stale = []
    for d in dirs:
        try:
            files = outputs(d)
        except SchemaError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        for path, text in files:
            rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
            current = None
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    current = f.read().replace("\r\n", "\n")
            if current == text:
                continue
            if args.check:
                stale.append(rel)
            else:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
                print(f"wrote {rel}")
    if stale:
        print("Out of date (run `python tools/gen_isa.py`):\n  " + "\n  ".join(stale), file=sys.stderr)
        return 1
    if args.check:
        print(f"Generated instruction tables are up to date ({len(dirs)} instruction set(s)).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
