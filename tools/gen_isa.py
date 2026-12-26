#!/usr/bin/env python3
"""Generates the instruction tables from each isa/<id>/instructions.toml.

    python tools/gen_isa.py            rewrite the generated files
    python tools/gen_isa.py --check    exit 1 if any generated file is out of date

For each instruction set it writes
    backend/isa/<id>/_table.py               (used by the assembler, disassembler, simulator, timing model)
    frontend/src/isa/<id>/table.generated.ts (used by the client decoder, Convert and Learn)
    isa/<id>/table.json                      (for other tools)
    isa/<id>/golden.json                     (one word per instruction, which the Python and
                                              TypeScript decoders are both tested against)
Only this script reads TOML, through tomllib (Python 3.11 or later); the app imports the
generated files. The schema is described at the top of isa/mips32/instructions.toml.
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
_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_TOKEN = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(?:\(([A-Za-z_][A-Za-z0-9_]*)\))?$")
_PIECE = re.compile(r"^(\d+)(?::(\d+))?(?:>(\d+)(?::(\d+))?)?$")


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


def build(raw):
    """The checked, normalised table for one instruction set, from its parsed TOML."""
    isa = raw.get("isa") or _fail("[isa]", "missing")
    for key in ("id", "name", "word_bits", "byte_order", "register_files", "classes", "paths"):
        if key not in isa:
            _fail("[isa]", f"missing {key!r}")
    word_bits = _int("[isa] word_bits", isa["word_bits"])
    word_mask = (1 << word_bits) - 1
    register_files = list(isa["register_files"])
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

    operand_types = {}
    for tname, t in (raw.get("operand_types") or {}).items():
        where = f"[operand_types.{tname}]"
        kind = t.get("kind")
        if kind not in OPERAND_KINDS:
            _fail(where, f"kind must be one of {sorted(OPERAND_KINDS)}")
        extra = set(t) - OPERAND_KINDS[kind] - {"kind", "doc"}
        if extra:
            _fail(where, f"keys {sorted(extra)} do not apply to kind {kind!r}")
        if kind == "register" and t.get("file") not in register_files:
            _fail(where, f"file must be one of {register_files}")
        if kind == "immediate" and t.get("signed") not in (True, False, "either"):
            _fail(where, "signed must be true, false or \"either\"")
        if "bits" in t:
            _int(where, t["bits"])
        operand_types[tname] = {k: v for k, v in t.items() if k != "doc"}

    labels = dict(isa.get("field_labels") or {})
    opcode_names = {}
    for k, v in (isa.get("opcode_names") or {}).items():
        try:
            opcode_names[int(k, 0)] = v
        except ValueError:
            _fail("[isa] opcode_names", f"key {k!r} is not a number")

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
                    if item in register_operands:
                        continue
                    file, _, reg = item.partition(".")
                    if file not in register_files or not reg:
                        _fail(where, f"{key} item {item!r} is neither a register operand nor 'file.register'")
                entry[key] = list(e.get(key) or [])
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
            "register_files": register_files, "classes": classes, "paths": paths,
            "field_labels": labels, "opcode_names": dict(sorted(opcode_names.items())),
            "formats": formats, "operand_types": operand_types, "instructions": instructions,
            "decode": decode,
            "real": dict(sorted(real_names.items())), "pseudo": dict(sorted(pseudo_names.items()))}


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

HEX_KEYS = {"base", "mask", "match", "word"}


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
             '"""The instruction table for ' + t["name"] + ' as data. See ' + source + ' for what each key means."""',
             "",
             f"ID = {t['id']!r}", f"NAME = {t['name']!r}", f"WORD_BITS = {t['word_bits']}",
             f"BYTE_ORDER = {t['byte_order']!r}", f"REGISTER_FILES = {_py(t['register_files'])}",
             f"CLASSES = {_py(t['classes'])}", f"PATHS = {_py(t['paths'])}",
             f"FIELD_LABELS = {_py(t['field_labels'])}",
             "OPCODE_NAMES = {" + ", ".join(f"0x{k:02x}: {v!r}" for k, v in t["opcode_names"].items()) + "}",
             "", "FORMATS = {"]
    lines += [f"    {k!r}: {_py(v)}," for k, v in t["formats"].items()]
    lines += ["}", "", "OPERAND_TYPES = {"]
    lines += [f"    {k!r}: {_py(v)}," for k, v in t["operand_types"].items()]
    lines += ["}", "", "INSTRUCTIONS = ("]
    lines += [f"    {_py(e)},  # {i}" for i, e in enumerate(t["instructions"])]
    lines += [")", "", "# (mask, {match: index into INSTRUCTIONS}); exact words first", "DECODE = ("]
    for m, matches in t["decode"]:
        lines.append(f"    (0x{m:08x}, {{" + ", ".join(f"0x{k:08x}: {v}" for k, v in matches) + "}),")
    lines += [")", "", "# Index into INSTRUCTIONS by name", f"REAL = {_py(t['real'])}", f"PSEUDO = {_py(t['pseudo'])}", ""]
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

export interface IsaTable {
  readonly id: string;
  readonly name: string;
  readonly word_bits: number;
  readonly byte_order: string;
  readonly register_files: readonly string[];
  readonly classes: readonly string[];
  readonly paths: readonly string[];
  readonly field_labels: Readonly<Record<string, string>>;
  readonly opcode_names: Readonly<Record<number, string>>;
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
    return {**t, "opcode_names": {str(k): v for k, v in t["opcode_names"].items()}}


def render_ts(t, source):
    j = _json_ready(t)
    head = {k: j[k] for k in ("id", "name", "word_bits", "byte_order", "register_files", "classes", "paths",
                              "field_labels", "opcode_names")}
    lines = [f"// Generated by tools/gen_isa.py from {source}. Do not edit:",
             "// change the TOML and run `python tools/gen_isa.py`.", "", TS_TYPES,
             f"export const {t['id'].upper()}: IsaTable = {{"]
    lines += [f"  {k}: {_js(v)}," for k, v in head.items()]
    lines += ["  formats: {"] + [f"    {_js(k)}: {_js(v)}," for k, v in j["formats"].items()] + ["  },"]
    lines += ["  operand_types: {"] + [f"    {_js(k)}: {_js(v)}," for k, v in j["operand_types"].items()] + ["  },"]
    lines += ["  instructions: ["] + [f"    {_js(e)}," for e in j["instructions"]] + ["  ],"]
    lines += ["  decode: ["] + [f"    {_js(d)}," for d in j["decode"]] + ["  ],"]
    lines += [f"  real: {_js(j['real'])},", f"  pseudo: {_js(j['pseudo'])},", "};", ""]
    return "\n".join(lines)


def render_json(t, source):
    """JSON with one format, operand type, instruction or decode group per line."""
    j = {"generated_from": source, **_json_ready(t)}
    lines = []
    for k, v in j.items():
        if k in ("formats", "operand_types"):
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


def outputs(isa_dir):
    """[(path, text)] for one isa/<id>/ directory."""
    import tomllib

    source_path = os.path.join(isa_dir, "instructions.toml")
    with open(source_path, "rb") as f:
        table = build(tomllib.load(f))
    ident = table["id"]
    if os.path.basename(isa_dir) != ident:
        raise SchemaError(f"{source_path}: [isa] id {ident!r} must match its directory name")
    source = f"isa/{ident}/instructions.toml"
    return [
        (os.path.join(ROOT, "backend", "isa", ident, "_table.py"), render_python(table, source)),
        (os.path.join(ROOT, "frontend", "src", "isa", ident, "table.generated.ts"), render_ts(table, source)),
        (os.path.join(ROOT, "isa", ident, "table.json"), render_json(table, source)),
        (os.path.join(ROOT, "isa", ident, "golden.json"), render_golden(table, source)),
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
