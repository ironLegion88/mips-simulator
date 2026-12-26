"""Retirement traces: what each executed instruction did, as JSON Lines.

docs/spec/trace-v1.md describes the format. This module holds the record type and the code that
writes, reads, checks, shortens and compares traces, of any instruction set: only the names of
instructions need a table, and the caller gives it. It uses the standard library only.
"""
import hashlib
import json
from collections import deque

from backend.isa import codec

FORMAT = "opcodile-retire"
VERSION = 1
# compact() keeps this many records of a long trace, then one checkpoint for every CHECKPOINT_EVERY
KEPT_RECORDS = 5000
CHECKPOINT_EVERY = 1000


class TraceError(ValueError):
    """A line, or a sequence of lines, that is not a trace as docs/spec/trace-v1.md defines it."""


class RetireRecord:
    """One executed instruction. An absent effect is None, or () for the lists.

    insn    the word, or None when the fetch itself failed
    gpr, fpr, cp0   ((number, value written), ...), by ascending number
    fcc     the bool written to the FP condition flag
    mem     (address, size, is_write, data): the instruction's own access, data an unsigned number
    trap    the exception code taken
    env     what a syscall exchanged with its surroundings: a dict with any of out, echo, in,
            rejected, mem ((address, bytes), ...) and brk
    halt    "finished" or "error" when the machine stopped here
    """
    __slots__ = ("pc", "insn", "next_pc", "taken", "gpr", "hi", "lo", "fpr", "fcc", "mem", "cp0",
                 "trap", "env", "halt")

    def __init__(self, pc, insn, next_pc, taken=False, gpr=(), hi=None, lo=None, fpr=(), fcc=None,
                 mem=None, cp0=(), trap=None, env=None, halt=None):
        self.pc = pc
        self.insn = insn
        self.next_pc = next_pc
        self.taken = taken
        self.gpr = gpr
        self.hi = hi
        self.lo = lo
        self.fpr = fpr
        self.fcc = fcc
        self.mem = mem
        self.cp0 = cp0
        self.trap = trap
        self.env = env
        self.halt = halt

    def __eq__(self, other):
        return isinstance(other, RetireRecord) and all(
            getattr(self, name) == getattr(other, name) for name in self.__slots__)

    __hash__ = None

    def __repr__(self):
        return f"RetireRecord({canonical(to_json(self, 0, None))})"


# --- Writing -------------------------------------------------------------------------------------

def word(value):
    return f"0x{value:08x}"


def canonical(obj):
    """The one text form of a line: sorted keys, no spaces, ASCII only."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def instruction_name(insn, table):
    """The instruction table's name for a word, or None if no instruction has it."""
    index = codec.lookup(table.DECODE, insn)
    return None if index is None else table.INSTRUCTIONS[index]["name"]


def _writes(pairs):
    return [[number, word(value)] for number, value in pairs]


def to_json(record, order, table):
    """The JSON object of a record; order is its index in the trace. table is the instruction set's table
    (an InstructionTable of backend/isa/base.py), or None to leave the instruction's name out."""
    obj = {"order": order, "pc": word(record.pc), "next_pc": word(record.next_pc)}
    if record.insn is not None:
        obj["insn"] = word(record.insn)
        name = None if table is None else instruction_name(record.insn, table)
        if name is not None:
            obj["name"] = name
    if record.taken:
        obj["taken"] = True
    for key in ("gpr", "fpr", "cp0"):
        if getattr(record, key):
            obj[key] = _writes(getattr(record, key))
    for key in ("hi", "lo"):
        if getattr(record, key) is not None:
            obj[key] = word(getattr(record, key))
    if record.fcc is not None:
        obj["fcc"] = record.fcc
    if record.mem is not None:
        addr, size, is_write, data = record.mem
        obj["mem"] = {"addr": word(addr), "size": size, "op": "w" if is_write else "r",
                      "data": f"0x{data:0{2 * size}x}"}
    if record.trap is not None:
        obj["trap"] = {"exc": record.trap}
    if record.env:
        env = dict(record.env)
        if "mem" in env:
            env["mem"] = [[word(addr), data.hex()] for addr, data in env["mem"]]
        if "brk" in env:
            env["brk"] = word(env["brk"])
        obj["env"] = env
    if record.halt is not None:
        obj["halt"] = record.halt
    return obj


def from_json(obj):
    """The RetireRecord of a record line's object (check it with validate() first)."""
    def pairs(key):
        return tuple((number, int(value, 16)) for number, value in obj.get(key, ()))

    def number(key):
        return int(obj[key], 16) if key in obj else None

    mem = obj.get("mem")
    env = obj.get("env")
    if env is not None:
        env = dict(env)
        if "mem" in env:
            env["mem"] = tuple((int(addr, 16), bytes.fromhex(data)) for addr, data in env["mem"])
        if "brk" in env:
            env["brk"] = int(env["brk"], 16)
    return RetireRecord(
        pc=number("pc"), insn=number("insn"), next_pc=number("next_pc"), taken=obj.get("taken", False),
        gpr=pairs("gpr"), hi=number("hi"), lo=number("lo"), fpr=pairs("fpr"), fcc=obj.get("fcc"),
        mem=mem and (int(mem["addr"], 16), mem["size"], mem["op"] == "w", int(mem["data"], 16)),
        cp0=pairs("cp0"), trap=obj["trap"]["exc"] if "trap" in obj else None, env=env, halt=obj.get("halt"))


def image_word(header):
    """A function giving the instruction word at an address of the header's image, or 0 outside it."""
    base, text = int(header["image"]["text_base"], 16), [int(insn, 16) for insn in header["image"]["text"]]
    words = {base + 4 * i: insn for i, insn in enumerate(text)}
    return lambda address: words.get(address, 0)


# --- Checking one line ---------------------------------------------------------------------------

_HEX = frozenset("0123456789abcdef")


def _need(ok, where, what):
    if not ok:
        raise TraceError(f"{where}: {what}")


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _hex_digits(text):
    return isinstance(text, str) and _HEX.issuperset(text)


def _check_hex(value, where, digits=8):
    _need(isinstance(value, str) and value[:2] == "0x" and len(value) == digits + 2 and _hex_digits(value[2:]),
          where, f"expected 0x and {digits} lowercase hex digits, got {value!r}")


def _check_bytes(value, where):
    _need(_hex_digits(value) and len(value) % 2 == 0, where, f"expected bytes as lowercase hex, got {value!r}")


def _check_text(value, where):
    _need(isinstance(value, str), where, f"expected a string, got {value!r}")


def _check_keys(obj, where, required, optional=()):
    _need(isinstance(obj, dict), where, f"expected an object, got {obj!r}")
    missing = [key for key in required if key not in obj]
    _need(not missing, where, f"missing {', '.join(missing)}")
    extra = sorted(set(obj) - set(required) - set(optional))
    _need(not extra, where, f"unknown key {', '.join(extra)}")


def _check_writes(value, where, lowest=0):
    _need(isinstance(value, list) and value, where, "expected a list of [number, value] pairs, or no key at all")
    last = lowest - 1
    for pair in value:
        _need(isinstance(pair, list) and len(pair) == 2 and _is_int(pair[0]), where, f"expected [number, value], got {pair!r}")
        _need(last < pair[0] < 32, where, f"register numbers must rise from {lowest} to 31, got {pair[0]} after {last}")
        last = pair[0]
        _check_hex(pair[1], where)


def _check_header(obj):
    _need(obj.get("trace") == FORMAT, "header", f"trace must be {FORMAT!r}")
    _need(_is_int(obj.get("version")) and obj["version"] == VERSION, "header",
          f"this reads version {VERSION}, not {obj.get('version')!r}")
    _check_keys(obj, "header", ("trace", "version", "isa", "machine", "image", "reset"), ("input", "source"))
    _check_text(obj["isa"], "header.isa")
    machine, image, reset = obj["machine"], obj["image"], obj["reset"]
    _check_keys(machine, "header.machine", ("byte_order", "delay_slots"))
    _need(machine["byte_order"] in ("little", "big"), "header.machine.byte_order", "expected little or big")
    _need(isinstance(machine["delay_slots"], bool), "header.machine.delay_slots", "expected true or false")
    _check_keys(image, "header.image", ("entry", "text_base", "text", "data_base", "data"))
    for key in ("entry", "text_base", "data_base"):
        _check_hex(image[key], f"header.image.{key}")
    _need(isinstance(image["text"], list), "header.image.text", "expected a list of words")
    for value in image["text"]:
        _check_hex(value, "header.image.text")
    _check_bytes(image["data"], "header.image.data")
    _check_keys(reset, "header.reset", ("brk",), ("gpr", "fpr", "cp0"))
    _check_hex(reset["brk"], "header.reset.brk")
    for key in ("gpr", "fpr", "cp0"):
        if key in reset:
            _check_writes(reset[key], f"header.reset.{key}", lowest=1 if key == "gpr" else 0)
    if "input" in obj:
        _need(isinstance(obj["input"], list) and obj["input"], "header.input", "expected a list of lines, or no key at all")
        for line in obj["input"]:
            _check_text(line, "header.input")
    if "source" in obj:
        _check_text(obj["source"], "header.source")


_RECORD_KEYS = ("insn", "name", "taken", "gpr", "hi", "lo", "fpr", "fcc", "mem", "cp0", "trap", "env", "halt")


def _check_record(obj):
    _need(_is_int(obj["order"]) and obj["order"] >= 0, "record", f"order must be a number from 0, got {obj['order']!r}")
    at = f"record {obj['order']}"
    _check_keys(obj, at, ("order", "pc", "next_pc"), _RECORD_KEYS)
    for key in ("pc", "next_pc", "insn", "hi", "lo"):
        if key in obj:
            _check_hex(obj[key], f"{at}: {key}")
    _need("insn" in obj or ("trap" in obj and "name" not in obj), at, "only a fetch that failed has no insn")
    if "name" in obj:
        _check_text(obj["name"], f"{at}: name")
    if "taken" in obj:
        _need(obj["taken"] is True, f"{at}: taken", "expected true, or no key at all")
    if "fcc" in obj:
        _need(isinstance(obj["fcc"], bool), f"{at}: fcc", "expected true or false")
    for key in ("gpr", "fpr", "cp0"):
        if key in obj:
            _check_writes(obj[key], f"{at}: {key}", lowest=1 if key == "gpr" else 0)
    if "mem" in obj:
        mem = obj["mem"]
        _check_keys(mem, f"{at}: mem", ("addr", "size", "op", "data"))
        _need(_is_int(mem["size"]) and mem["size"] in (1, 2, 4, 8), f"{at}: mem.size", f"expected 1, 2, 4 or 8, got {mem['size']!r}")
        _need(mem["op"] in ("r", "w"), f"{at}: mem.op", f"expected r or w, got {mem['op']!r}")
        _check_hex(mem["addr"], f"{at}: mem.addr")
        _check_hex(mem["data"], f"{at}: mem.data", 2 * mem["size"])
    if "trap" in obj:
        _check_keys(obj["trap"], f"{at}: trap", ("exc",))
        _need(_is_int(obj["trap"]["exc"]) and 0 <= obj["trap"]["exc"] < 32, f"{at}: trap.exc", "expected a number from 0 to 31")
    if "env" in obj:
        _check_env(obj["env"], f"{at}: env")
    if "halt" in obj:
        _need(obj["halt"] in ("finished", "error"), f"{at}: halt", f"expected finished or error, got {obj['halt']!r}")


def _check_env(env, at):
    _check_keys(env, at, (), ("out", "echo", "in", "rejected", "mem", "brk"))
    _need(env, at, "expected at least one key, or no env at all")
    for key in ("out", "echo"):
        if key in env:
            _check_text(env[key], f"{at}.{key}")
            _need(env[key], f"{at}.{key}", "expected some text, or no key at all")
    if "in" in env:
        _check_text(env["in"], f"{at}.in")
    if "rejected" in env:
        _need(isinstance(env["rejected"], list) and env["rejected"], f"{at}.rejected", "expected a list of lines, or no key at all")
        for line in env["rejected"]:
            _check_text(line, f"{at}.rejected")
    if "mem" in env:
        _need(isinstance(env["mem"], list) and env["mem"], f"{at}.mem", "expected a list of [address, bytes] pairs, or no key at all")
        for pair in env["mem"]:
            _need(isinstance(pair, list) and len(pair) == 2, f"{at}.mem", f"expected [address, bytes], got {pair!r}")
            _check_hex(pair[0], f"{at}.mem")
            _check_bytes(pair[1], f"{at}.mem")
            _need(pair[1], f"{at}.mem", "a block cannot be empty")
    if "brk" in env:
        _check_hex(env["brk"], f"{at}.brk")


def _check_checkpoint(obj):
    _check_keys(obj, "checkpoint line", ("checkpoint",))
    mark = obj["checkpoint"]
    _check_keys(mark, "checkpoint", ("records", "sha256"))
    _need(_is_int(mark["records"]) and mark["records"] > 0, "checkpoint.records", "expected a number from 1")
    _need(_hex_digits(mark["sha256"]) and len(mark["sha256"]) == 64, "checkpoint.sha256", "expected 64 lowercase hex digits")


def _check_end(obj):
    _check_keys(obj, "end line", ("end",))
    end = obj["end"]
    _check_keys(end, "end", ("state", "records"), ("exit_code", "message"))
    _need(end["state"] in ("finished", "error", "input_wait", "paused"), "end.state",
          f"expected finished, error, input_wait or paused, got {end['state']!r}")
    _need(_is_int(end["records"]) and end["records"] >= 0, "end.records", "expected a number from 0")
    if "exit_code" in end:
        _need(_is_int(end["exit_code"]), "end.exit_code", "expected a number")
    if "message" in end:
        _check_text(end["message"], "end.message")


_CHECKS = (("header", "trace", _check_header), ("record", "order", _check_record),
           ("checkpoint", "checkpoint", _check_checkpoint), ("end", "end", _check_end))


def validate(obj):
    """Checks one line's object on its own and returns its kind: header, record, checkpoint or end.
    Raises TraceError with the place and the problem."""
    _need(isinstance(obj, dict), "line", f"expected an object, got {obj!r}")
    for kind, key, check in _CHECKS:
        if key in obj:
            check(obj)
            return kind
    raise TraceError("line: expected a header, record, checkpoint or end line")


# --- Whole traces --------------------------------------------------------------------------------

def read(lines):
    """Yields (kind, object) for each line of a trace, checking every line and their order: a header,
    records numbered from 0, checkpoints after them if the trace was shortened, and an end line."""
    count, previous = 0, None
    for number, line in enumerate(lines, 1):
        try:
            obj = json.loads(line)
        except (ValueError, RecursionError) as e:       # the second for a line nested thousands deep
            raise TraceError(f"line {number}: not JSON ({e})") from None
        try:
            kind = validate(obj)
        except TraceError as e:
            raise TraceError(f"line {number}: {e}") from None
        at = f"line {number}"
        _need((kind == "header") == (previous is None), at, "a trace starts with its one header line")
        _need(previous != "end", at, "there is nothing after the end line")
        if kind == "record":
            _need(previous != "checkpoint", at, "a record cannot follow a checkpoint")
            _need(obj["order"] == count, at, f"expected record {count}, got {obj['order']}")
            count += 1
        elif kind == "checkpoint":
            _need(obj["checkpoint"]["records"] > count, at, f"a checkpoint must cover more than the {count} records before it")
            count = obj["checkpoint"]["records"]
        elif kind == "end":
            _need(obj["end"]["records"] == count, at, f"the end line counts {obj['end']['records']} records, the trace has {count}")
        previous = kind
        yield kind, obj
    _need(previous == "end", "trace", "the end line is missing")


# What a comparison between two engines leaves out: text that describes the run without being part of
# it. A record's env.echo is left out too: it is what the console showed, not what the program did.
_INFORMATIVE = {"header": ("source",), "record": ("name",), "end": ("message",)}


def _compared(kind, obj, strict=False):
    """The part of a line's object that a comparison looks at."""
    if kind == "end":
        obj = obj["end"]
    if strict:
        return obj
    obj = {k: v for k, v in obj.items() if k not in _INFORMATIVE[kind]}
    if kind == "record" and "echo" in obj.get("env", ()):
        env = {k: v for k, v in obj.pop("env").items() if k != "echo"}
        if env:
            obj["env"] = env
    return obj


class _Digest:
    """The running SHA-256 a checkpoint holds: the compared part of every record so far."""
    def __init__(self):
        self._sha = hashlib.sha256()

    def add(self, record):
        self._sha.update(canonical(_compared("record", record)).encode("ascii") + b"\n")

    def hex(self):
        return self._sha.hexdigest()


def compact(lines, keep=KEPT_RECORDS, every=CHECKPOINT_EVERY):
    """Yields the canonical lines of a full trace, with the records after the first `keep` replaced by
    a checkpoint for every `every` of them and one at the end."""
    digest, count, marked = _Digest(), 0, 0

    def checkpoint():
        return canonical({"checkpoint": {"records": count, "sha256": digest.hex()}})

    for kind, obj in read(lines):
        if kind == "checkpoint":
            raise TraceError("the trace is already shortened")
        if kind == "record":
            digest.add(obj)
            count += 1
            if count > keep:
                if (count - keep) % every == 0:
                    marked = count
                    yield checkpoint()
                continue
        elif kind == "end" and count > max(keep, marked):
            yield checkpoint()
        yield canonical(obj)


class Divergence:
    """The first place where two traces differ: what differs, both sides, and the records before it."""
    def __init__(self, what, expected=None, actual=None, before=()):
        self.what = what
        self.expected = expected
        self.actual = actual
        self.before = list(before)

    def __str__(self):
        def show(obj):
            return "(nothing)" if obj is None else canonical(obj)
        lines = [self.what] + [f"           {show(obj)}" for obj in self.before]
        if self.expected is not None or self.actual is not None:
            lines += [f"  expected {show(self.expected)}", f"  actual   {show(self.actual)}"]
        return "\n".join(lines)


def _differing(expected, actual):
    return ", ".join(sorted(k for k in set(expected) | set(actual) if expected.get(k) != actual.get(k)))


def diff(expected, actual, strict=False):
    """Compares two traces, given as lines, and returns the first Divergence, or None if they match.
    `expected` may be shortened by compact(); `actual` must be complete. strict also compares the
    informative keys: a record's name and echo, the header's source and the end line's message."""
    actual = read(actual)
    digest, count, before = _Digest(), 0, deque(maxlen=3)

    def following():
        kind, obj = next(actual)
        if kind == "checkpoint":
            raise TraceError("the actual trace is shortened; compare a complete one")
        if kind == "record":
            digest.add(obj)
        return kind, obj

    for kind, want in read(expected):
        if kind == "checkpoint":
            start, mark = count, want["checkpoint"]
            while count < mark["records"]:
                got_kind, got = following()
                if got_kind == "end":
                    return Divergence(f"the actual trace ends after {count} records, before the checkpoint at {mark['records']}",
                                      want, got, before)
                before.append(got)
                count += 1
            if digest.hex() != mark["sha256"]:
                return Divergence(f"a record from {start} to {count - 1} differs (the expected trace holds only a checksum of them)",
                                  want, {"checkpoint": {"records": count, "sha256": digest.hex()}})
            before.clear()
            continue
        got_kind, got = following()
        if got_kind != kind:
            return Divergence(f"after {count} records, one trace ends and the other goes on", want, got, before)
        left, right = _compared(kind, want, strict), _compared(kind, got, strict)
        if left != right:
            where = f"record {count}" if kind == "record" else f"the {kind} line"
            return Divergence(f"{where} differs in {_differing(left, right)}", want, got, before)
        if kind == "record":
            before.append(want)
            count += 1
    for _ in actual:
        pass            # read() refuses anything after the end line
    return None
