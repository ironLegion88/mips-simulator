# backend/timing_model.py
"""
Trace-driven timing model. It knows the instruction set only by its tables (backend/isa/base.py).

The functional simulator executes instructions; after each one it hands this model the
instruction's RetireRecord (backend/trace.py). The model reads the address, the word, whether
control was transferred and the data-memory access; replay() feeds it a saved trace instead. From
the word it derives the decoded fields, source/destination registers and instruction class, and
computes when the instruction would occupy each stage of a classic 5-stage in-order
pipeline (IF ID EX MEM WB). It leaves a stage when its work there is done and the stage ahead is free:

* Latencies: every stage takes one cycle, except where the configuration says that
  - a cache miss keeps the instruction in IF or MEM for miss_penalty more cycles. Writing a block back,
    or a word through, costs nothing, as if a buffer took it.
  - a multiplication or division takes ex_cycles in EX, and everything behind it waits.
* Data hazards
  - forwarding on : EX/MEM->EX and MEM/WB->EX bypasses. An ALU result can be used by the
    next instruction's EX with no stall; a load result is one cycle later, so a dependent
    instruction directly after a load stalls 1 cycle (load-use).
  - forwarding off: operands are read from the register file in ID (written in the first
    half of WB, read in the second half), so a RAW on either of the previous two
    instructions stalls 2 or 1 cycles; a load-use stalls 2 cycles.
  - Branches, and jumps to an address in a register, need their operands one cycle
    earlier when they are resolved in ID. With forwarding an ALU result reaches ID one cycle after its EX
    (1 stall if the producer is the previous instruction) and a load result after MEM
    (2 stalls if the previous instruction is the load).
* Control hazards: branches, and jumps to an address in a register, are resolved in branch_stage,
  other jumps in ID. The right instruction is fetched in the next cycle, which costs 1 cycle after ID,
  2 after EX and 3 after MEM. A jump always squashes what was fetched behind it, in address order. A
  conditional branch does so only when the predictor was wrong. Predictors: 'not-taken', 'taken'
  (target supplied by an ideal BTB), '1bit' and '2bit' (per-PC tables; 1bit starts at
  not-taken, the 2-bit counter starts at 1 = weakly not-taken).
* Caches: every fetch (including squashed wrong-path fetches) goes to an L1i and every
  load/store to an L1d (cache_simulator.CacheLevel, write-allocate). The block of a squashed fetch
  that misses comes into the cache too, but the next fetch does not wait for it.

The cycles of a run are 4 to fill the pipeline, 1 for each instruction, and those that stats_view()
counts as stalls, flushes and waits. A cycle that is lost for two reasons at once counts for one of them.

Register identifiers used in hazards/forwarding: the timing_base of the register's file (isa/<id>/registers.toml)
plus the register's number.

record() returns an undo token that undo() uses to restore the model exactly
(pipeline window, statistics, predictor tables and cache contents).
"""
import copy
import functools
from collections import deque

from backend import isa as instruction_sets
from backend import trace
from backend.cache_simulator import CacheLevel
from backend.isa import codec

MASK32 = 0xFFFFFFFF

STAGES = ("IF", "ID", "EX", "MEM", "WB")
MIX_KEYS = ("alu", "load", "store", "branch", "jump", "muldiv", "fp", "syscall", "other")
PREDICTORS = ("not-taken", "taken", "1bit", "2bit")
WRITE_POLICIES = ("write-back", "write-through")
REPLACEMENTS = ("lru", "fifo", "random")
BRANCH_STAGES = ("ID", "EX", "MEM")
UNITS = ("multiply", "divide")      # what the `unit` of an instruction in the tables can be

DEFAULT_CONFIG = {
    "forwarding": True,
    "predictor": "not-taken",
    "branch_stage": "ID",
    "ex_cycles": {"multiply": 1, "divide": 1},
    "l1d": {"size": 4096, "block": 16, "assoc": 2, "replacement": "lru", "miss_penalty": 0,
            "write_policy": "write-back"},
    "l1i": {"size": 4096, "block": 16, "assoc": 2, "replacement": "lru", "miss_penalty": 0},
}

MAX_CACHE_SIZE = 256 * 1024
MAX_ASSOC = 256
MAX_MISS_PENALTY = 1000
MAX_EX_CYCLES = 100


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

class ConfigError(ValueError):
    pass


class CycleError(ValueError):
    """A cycle that the pipeline diagram does not show."""


def default_config():
    return copy.deepcopy(DEFAULT_CONFIG)


def _is_pow2(n):
    return n > 0 and (n & (n - 1)) == 0


def _integer(name, value):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"'{name}' must be an integer")


def _one_of(name, value, values):
    if value not in values:
        raise ConfigError(f"'{name}' must be one of {', '.join(values)}")


def validate_config(cfg):
    if not isinstance(cfg.get("forwarding"), bool):
        raise ConfigError("'forwarding' must be true or false")
    _one_of("predictor", cfg.get("predictor"), PREDICTORS)
    _one_of("branch_stage", cfg.get("branch_stage"), BRANCH_STAGES)
    ex_cycles = cfg.get("ex_cycles")
    if not isinstance(ex_cycles, dict):
        raise ConfigError("'ex_cycles' must be an object")
    for unit in UNITS:
        _integer(f"ex_cycles.{unit}", ex_cycles.get(unit))
        if not 1 <= ex_cycles[unit] <= MAX_EX_CYCLES:
            raise ConfigError(f"'ex_cycles.{unit}' must be between 1 and {MAX_EX_CYCLES}")
    for name in ("l1d", "l1i"):
        c = cfg.get(name)
        if not isinstance(c, dict):
            raise ConfigError(f"'{name}' must be an object")
        for key in ("size", "block", "assoc", "miss_penalty"):
            _integer(f"{name}.{key}", c.get(key))
        size, block, assoc = c["size"], c["block"], c["assoc"]
        if not _is_pow2(size) or size > MAX_CACHE_SIZE:
            raise ConfigError(f"'{name}.size' must be a power of two between 4 and {MAX_CACHE_SIZE} bytes")
        if not _is_pow2(block) or block < 4:
            raise ConfigError(f"'{name}.block' must be a power of two >= 4 bytes")
        if block > size:
            raise ConfigError(f"'{name}.block' ({block}) cannot exceed '{name}.size' ({size})")
        if assoc < 1 or assoc > MAX_ASSOC:
            raise ConfigError(f"'{name}.assoc' must be between 1 and {MAX_ASSOC}")
        blocks = size // block
        if blocks % assoc != 0:
            raise ConfigError(f"'{name}.assoc' ({assoc}) must divide the number of blocks ({blocks})")
        if not _is_pow2(blocks // assoc):
            raise ConfigError(f"'{name}': number of sets ({blocks // assoc}) must be a power of two")
        _one_of(f"{name}.replacement", c.get("replacement"), REPLACEMENTS)
        if not 0 <= c["miss_penalty"] <= MAX_MISS_PENALTY:
            raise ConfigError(f"'{name}.miss_penalty' must be between 0 and {MAX_MISS_PENALTY}")
        if name == "l1d" and c.get("write_policy", "write-back") not in WRITE_POLICIES:
            raise ConfigError("'l1d.write_policy' must be 'write-back' or 'write-through'")
    return cfg


def merge_config(current, patch):
    """Returns a validated copy of `current` with the (partial) `patch` applied."""
    if not isinstance(patch, dict):
        raise ConfigError("Config must be a JSON object")
    new = copy.deepcopy(current)
    for key, value in patch.items():
        if key not in DEFAULT_CONFIG:
            raise ConfigError(f"Unknown config key '{key}'")
        if not isinstance(DEFAULT_CONFIG[key], dict):
            new[key] = value
            continue
        if not isinstance(value, dict):
            raise ConfigError(f"'{key}' must be an object")
        for sub, v in value.items():
            if sub not in DEFAULT_CONFIG[key]:
                raise ConfigError(f"Unknown config key '{key}.{sub}'")
            new[key][sub] = v
    validate_config(new)
    return new


# ---------------------------------------------------------------------------
# Static instruction analysis
# ---------------------------------------------------------------------------

class InstrInfo:
    """What the model needs to know about an instruction word."""
    __slots__ = ("word", "mnemonic", "kind", "unit", "srcs", "dests", "is_load", "is_store", "compares",
                 "is_branch", "is_jump", "offset")

    def __init__(self, word):
        self.word = word
        self.mnemonic = "unknown"
        self.kind = "other"
        self.unit = None      # one of UNITS, if it takes that unit's ex_cycles
        self.srcs = ()        # tuple of (reg_id, port) where port is "A" or "B"
        self.dests = ()       # tuple of reg_ids
        self.is_load = False
        self.is_store = False
        self.compares = False    # branch or jump to a register: resolved in branch_stage, from its operands
        self.is_branch = False   # conditional branch
        self.is_jump = False     # unconditional control transfer
        self.offset = 0          # from the instruction's address to its target, where the word says it

    @property
    def load_dest(self):
        return self.dests[0] if self.is_load and self.dests else None

    def branch_target(self, pc):
        return (pc + self.offset) & MASK32


CACHE_LIMIT = 1 << 14        # words that a cache of decoded instructions holds; more than a program has


class Decoder:
    """Works out InstrInfo from the tables of one instruction set, and remembers it for each word."""

    def __init__(self, isa):
        self._table = isa.table
        self._files = isa.registers
        tracked = [f for f in self._files.values() if f["timing_base"] is not None]
        # Register names by timing id, and the ids of registers that are always 0, which cause no hazard
        self._names = {f["timing_base"] + number: name for f in tracked for number, name in f["names"].items()}
        self._zeros = {f["timing_base"] + f["zero"] for f in tracked if f["zero"] is not None}
        # The opcode is the first key field, at the same place in every format
        any_format = next(iter(self._table.FORMATS.values()))
        self._opcode = any_format["fields"][any_format["key"][0]]
        self.cache = {}

    def register_name(self, reg):
        return "?" if reg is None else self._names.get(reg, f"r{reg}")

    def _register_ids(self, file, number, pair=False):
        """Timing ids of a register, and of the next one when it holds half of a double. A register in a file
        that is not tracked has none."""
        spec = self._files[file]
        base = spec["timing_base"]
        if base is None:
            return []
        return [base + number, base + (number + 1) % spec["count"]] if pair else [base + number]

    def _operand_ids(self, word, fmt, operand):
        type_name, field = operand
        spec = self._table.OPERAND_TYPES[type_name]
        return self._register_ids(spec["file"], codec.extract(word, fmt["fields"][field]), spec.get("even", False))

    def _implicit_ids(self, item):
        """Timing ids of a register that an instruction uses without naming it, a "file.number" of the table."""
        file, _, number = item.partition(".")
        return self._register_ids(file, int(number))

    def analyze(self, word):
        """The InstrInfo of a 32-bit instruction word."""
        info = self.cache.get(word)
        if info is None:
            if len(self.cache) >= CACHE_LIMIT:
                self.cache.clear()
            info = self.cache[word] = self._decode(word)
        return info

    def _decode(self, word):
        info = InstrInfo(word)
        table = self._table
        index = codec.lookup(table.DECODE, word)
        if index is None:
            # A word that matches no instruction: name the group of its opcode, if the table gives that a class
            opcode = codec.extract(word, self._opcode)
            if opcode in table.UNMATCHED_CLASSES:
                info.mnemonic, info.kind = table.OPCODE_NAMES[opcode].lower(), table.UNMATCHED_CLASSES[opcode]
            return info

        entry = table.INSTRUCTIONS[index]
        info.mnemonic, info.kind, info.unit = entry["name"], entry["class"], entry["unit"]
        info.is_load = entry["class"] == "load"
        info.is_store = entry["class"] == "store"
        info.is_branch = entry["class"] == "branch"
        info.is_jump = entry["class"] == "jump"
        fmt = table.FORMATS[entry["format"]]
        operands = {name: (type_name, field) for name, type_name, field in entry["operands"]}
        srcs, dests = [], []
        reads = entry["reads"]
        reads_gpr = False
        for n, item in enumerate(reads):
            if item in operands:
                type_name, field = operands[item]
                file = table.OPERAND_TYPES[type_name]["file"]
                ids = self._operand_ids(word, fmt, operands[item])
                # The format's first source field feeds ALU input A, the second input B
                port = "A" if fmt["sources"] and field == fmt["sources"][0] else "B"
            else:
                file = item.partition(".")[0]
                ids = self._implicit_ids(item)
                port = "A" if n == 0 else "B"
            reads_gpr = reads_gpr or file == "gpr"
            if len(reads) == 1 and entry["class"] != "alu":
                port = "A"      # the only value a non-ALU instruction reads goes in on A
            srcs += [(r, port) for r in ids]
        for item in entry["writes"]:
            dests += self._operand_ids(word, fmt, operands[item]) if item in operands else self._implicit_ids(item)
        info.srcs = tuple((r, p) for r, p in srcs if r not in self._zeros)
        info.dests = tuple(r for r in dests if r not in self._zeros)
        info.compares = info.is_branch or (info.is_jump and reads_gpr)

        for type_name, field in operands.values():
            spec = table.OPERAND_TYPES[type_name]
            if spec["kind"] == "pcrel":
                distance = codec.sign_extend(codec.extract(word, fmt["fields"][field]), spec["bits"]) * spec["scale"]
                info.offset = distance + (4 if spec["base"] == "pc+4" else 0)
        return info


@functools.lru_cache(maxsize=None)
def decoder(isa):
    """The Decoder of an instruction set, shared by every model and machine that runs it."""
    return Decoder(isa)


# ---------------------------------------------------------------------------
# Cache wrapper
# ---------------------------------------------------------------------------

class CacheModel:
    """Wraps cache_simulator.CacheLevel with access bookkeeping, JSON view and undo support."""
    RECENT = 64
    POLICY = {"lru": "LRU", "fifo": "FIFO", "random": "Random"}

    def __init__(self, config):
        write_through = config.get("write_policy") == "write-through"
        self.level = CacheLevel(config["size"], config["block"], config["assoc"],
                                write_policy="Write-Through" if write_through else "Write-Back",
                                replacement_policy=self.POLICY[config["replacement"]])
        self.block = config["block"]
        self.miss_penalty = config["miss_penalty"]
        # The counter that says which way is the oldest
        self._age = "fifo_counter" if config["replacement"] == "fifo" else "lru_counter"
        self.accesses = 0
        self.last = None
        self.recent = deque(maxlen=self.RECENT)

    def state_token(self):
        lv = self.level
        return (lv.hits, lv.misses, lv.evictions, lv.write_hits, lv.write_misses,
                self.accesses, self.last, tuple(self.recent))

    def restore_token(self, tok):
        lv = self.level
        (lv.hits, lv.misses, lv.evictions, lv.write_hits, lv.write_misses,
         self.accesses, self.last, recent) = tok
        self.recent = deque(recent, maxlen=self.RECENT)

    def restore_set(self, index, counter, lines):
        s = self.level.sets[index]
        s.counter = counter
        for line, (valid, dirty, tag, lru, fifo) in zip(s.lines, lines):
            line.valid, line.dirty, line.tag, line.lru_counter, line.fifo_counter = valid, dirty, tag, lru, fifo

    def access(self, addr, kind, set_log=None):
        """kind: 'read' | 'write' | 'fetch'. Returns True on hit."""
        lv = self.level
        addr &= MASK32
        tag, index, offset = lv.parse_address(addr)
        if set_log is not None:
            s = lv.sets[index]
            set_log.append((self, index, s.counter,
                            [(l.valid, l.dirty, l.tag, l.lru_counter, l.fifo_counter) for l in s.lines]))
        meta = lv.write(addr) if kind == "write" else lv.read(addr)
        hit = meta["status"] == "Hit"
        self.accesses += 1
        self.last = {"addr": addr, "kind": kind, "hit": hit, "set": index, "tag": tag,
                     "offset": offset, "evicted": bool(meta["evicted"])}
        self.recent.append(hit)
        return hit

    def view(self):
        lv = self.level
        stats = {
            "accesses": self.accesses,
            "hits": lv.hits + lv.write_hits,
            "misses": lv.misses + lv.write_misses,
            "evictions": lv.evictions,
            "read_hits": lv.hits,
            "read_misses": lv.misses,
            "write_hits": lv.write_hits,
            "write_misses": lv.write_misses,
        }
        sets = []
        for index, s in enumerate(lv.sets):
            lines = s.lines
            if not any(l.valid for l in lines):
                continue
            # lru: recency rank, 0 = most recently used, or most recently brought in when the oldest block is
            # replaced; invalid ways rank after valid ones, so the way with the highest value in a set is the
            # next one to be filled/replaced (unless the choice is random).
            order = sorted(range(len(lines)),
                           key=lambda i: (0, -getattr(lines[i], self._age)) if lines[i].valid else (1, -i))
            rank = {way: r for r, way in enumerate(order)}
            sets.append({"index": index, "ways": [
                {"valid": bool(l.valid), "dirty": bool(l.valid and l.dirty),
                 "tag": int(l.tag) if l.valid and l.tag is not None else 0, "lru": rank[i]}
                for i, l in enumerate(lines)]})
            if len(sets) >= 64:
                break
        return {"stats": stats, "sets": sets, "last": dict(self.last) if self.last else None,
                "recent": list(self.recent)}


# ---------------------------------------------------------------------------
# Pipeline timing model
# ---------------------------------------------------------------------------

def _empty_hazard():
    return {"kind": None, "reg": None, "text": None}


def _cycles(n):
    return "1 cycle" if n == 1 else f"{n} cycles"


class TimingModel:
    TRACE_LEN = 12              # rows of the pipeline diagram, the last fetch events
    WINDOW = TRACE_LEN + 16     # fetch events kept. While the first row is in IF, the 4 stages after it hold older
                                # ones, or bubbles that these left: 4 instructions, each with up to 3 squashed fetches

    def __init__(self, isa, config=None, peek_word=None):
        self.decoder = decoder(isa)
        self.config = copy.deepcopy(config if config is not None else DEFAULT_CONFIG)
        validate_config(self.config)
        self.forwarding = self.config["forwarding"]
        self.predictor = self.config["predictor"]
        self.branch_stage = self.config["branch_stage"]
        # Cycles in EX after the first one, for the units that take longer
        self.ex_extra = {unit: cycles - 1 for unit, cycles in self.config["ex_cycles"].items() if cycles > 1}
        self.l1d = CacheModel(self.config["l1d"])
        self.l1i = CacheModel(self.config["l1i"])
        self.has_waits = bool(self.ex_extra or self.l1d.miss_penalty or self.l1i.miss_penalty)
        self.peek_word = peek_word or (lambda pc: 0)

        self.seq = 0            # fetch counter (includes squashed fetches)
        self.instructions = 0
        self.cycles = 0
        self.stalls = 0
        self.flushes = 0
        self.branches = 0
        self.taken = 0
        self.mispredicts = 0
        self.waits = (0, 0, 0)  # cycles lost to instruction misses, data misses and slow units
        self.next_fetch = 1     # cycle in which the next instruction is fetched
        self.ahead = (0, 0, 4)  # when the previous instruction entered EX, MEM and WB
        self.mix = {k: 0 for k in MIX_KEYS}
        self.hot = {}           # pc -> [count, cycles, stall]
        self.producers = {}     # reg -> (ex, mem, wb, is_load, seq, pc, word)
        self.pred_table = {}
        self.events = []        # recent fetch events (instructions and squashed fetches)

    # -- predictor ---------------------------------------------------------
    def _predict_and_update(self, pc, taken, undo):
        if self.predictor == "not-taken":
            return False
        if self.predictor == "taken":
            return True
        old = self.pred_table.get(pc)
        if undo is not None:
            undo["pred"] = (pc, old)
        if self.predictor == "1bit":
            pred = bool(old) if old is not None else False
            self.pred_table[pc] = bool(taken)
        else:
            ctr = old if old is not None else 1
            pred = ctr >= 2
            self.pred_table[pc] = min(3, ctr + 1) if taken else max(0, ctr - 1)
        return pred

    # -- main entry --------------------------------------------------------
    def record(self, rec, want_undo=True):
        """Feeds one executed instruction, a RetireRecord.
        Returns an undo token (or None when want_undo is False)."""
        pc = rec.pc
        word = rec.insn
        info = self.decoder.analyze(word)
        taken = rec.taken
        set_log = [] if want_undo else None
        undo = None
        if want_undo:
            hot_old = self.hot.get(pc)
            undo = {
                "s": (self.seq, self.instructions, self.cycles, self.stalls, self.flushes, self.branches,
                      self.taken, self.mispredicts, self.waits, self.next_fetch, self.ahead),
                "mix": info.kind,
                "events": tuple(self.events),
                "prod": [],
                "pred": None,
                "hot": (pc, tuple(hot_old) if hot_old is not None else None),
                "l1i": self.l1i.state_token(),
                "l1d": self.l1d.state_token(),
                "sets": set_log,
            }
        prev_ex, prev_mem, prev_wb = self.ahead

        # Fetch
        f = self.next_fetch
        self.seq += 1
        seq = self.seq
        fetch_wait = 0 if self.l1i.access(pc, "fetch", set_log) else self.l1i.miss_penalty

        # Decode / hazard detection
        id_c = max(f + 1 + fetch_wait, prev_ex)
        free = max(id_c + 1, prev_mem)      # EX, if no operand is missing
        ex = free
        binding = None
        in_id = info.compares and self.branch_stage == "ID"
        fwd_on = self.forwarding
        producers = self.producers
        for reg, port in info.srcs:
            p = producers.get(reg)
            if p is None:
                continue
            if fwd_on:
                ready = p[2] if p[3] else p[1]
                req = ready + 1 if in_id else ready
            else:
                req = p[2] + 1
            if req > ex:
                ex = req
                binding = (reg, p)
        stall = ex - free

        fwds = []
        if fwd_on:
            for reg, port in info.srcs:
                p = producers.get(reg)
                if p is None:
                    continue
                if in_id:
                    t = ex - 1
                    if p[1] <= t < p[2] and not p[3]:
                        fwds.append(("EX/MEM", port, reg, t))
                elif p[1] <= ex < p[2] and not p[3]:
                    fwds.append(("EX/MEM", port, reg, ex))
                elif p[2] == ex:
                    fwds.append(("MEM/WB", port, reg, ex))

        hz = None
        if stall and binding is not None:
            reg, p = binding
            hz = {"kind": "load-use" if p[3] else "raw", "reg": reg, "prod_pc": p[5],
                  "prod_mn": self.decoder.analyze(p[6]).mnemonic}

        # Execute
        busy = self.ex_extra.get(info.unit, 0)
        mem_c = max(ex + 1 + busy, prev_wb)

        # Data cache
        data_wait = 0
        if rec.mem is not None:
            addr, size, is_write, _ = rec.mem
            kind = "write" if is_write else "read"
            if not self.l1d.access(addr, kind, set_log):
                data_wait = self.l1d.miss_penalty
            last_byte = (addr + size - 1) & MASK32
            if last_byte // self.l1d.block != addr // self.l1d.block:
                if not self.l1d.access(last_byte, kind, set_log):
                    data_wait += self.l1d.miss_penalty
        wb = mem_c + 1 + data_wait

        # Control flow
        redirect = None         # first cycle in which the right instruction can be fetched
        pred = None
        wrong_pc = None
        cause = None
        stage = self.branch_stage if info.compares else "ID"
        if info.is_jump:
            wrong_pc, cause = (pc + 4) & MASK32, "jump"
        elif info.is_branch:
            self.branches += 1
            if taken:
                self.taken += 1
            pred = self._predict_and_update(pc, taken, undo)
            if pred != taken:
                self.mispredicts += 1
                cause = "mispredict"
                wrong_pc = info.branch_target(pc) if pred else (pc + 4) & MASK32
        if info.is_jump or info.is_branch:
            redirect = ex if stage == "ID" else mem_c if stage == "EX" else wb

        event = {
            "seq": seq, "pc": pc, "word": word, "flushed": False, "at": (f, id_c, ex, mem_c, wb, wb + 1),
            "free": free, "stall": stall, "fwd": fwds, "hz": hz, "mn": info.mnemonic, "busy": busy,
            "fetch_wait": fetch_wait, "data_wait": data_wait,
            "branch": (pred, taken) if info.is_branch else None, "redirect": redirect, "stage": stage,
            "in_id": in_id, "squashed": 0, "penalty": 0,
        }
        self.events.append(event)
        penalty = 0
        if cause is not None:
            # Nothing finishes from the cycle after wb until the instruction fetched at `redirect` does
            penalty = event["penalty"] = max(0, redirect + 3 - wb)
            self.flushes += penalty
            self._fetch_wrong_path(event, cause, wrong_pc, set_log)
            self.next_fetch = redirect
        else:
            self.next_fetch = id_c
        self.ahead = (ex, mem_c, wb)
        if len(self.events) > self.WINDOW:
            del self.events[:len(self.events) - self.WINDOW]

        # Writers
        for reg in info.dests:
            if want_undo:
                undo["prod"].append((reg, producers.get(reg)))
            producers[reg] = (ex, mem_c, wb, info.is_load, seq, pc, word)

        # Statistics
        self.instructions += 1
        self.cycles = wb
        lost = penalty
        gap = wb - prev_wb - 1      # cycles since the previous instruction in which nothing finished
        if gap:
            # What held this instruction last comes first. The rest was counted at the flush before it
            by_data = data_wait
            by_unit = min(gap - by_data, busy)
            by_hazard = min(gap - by_data - by_unit, stall)
            by_fetch = min(gap - by_data - by_unit - by_hazard, fetch_wait)
            self.stalls += by_hazard
            lost += by_data + by_unit + by_hazard + by_fetch
            if self.has_waits:
                fetch, data, execute = self.waits
                self.waits = (fetch + by_fetch, data + by_data, execute + by_unit)
        self.mix[info.kind] += 1
        h = self.hot.get(pc)
        if h is None:
            h = self.hot[pc] = [0, 0, 0]
        h[0] += 1
        h[1] += 1 + lost
        h[2] += lost
        return undo

    def _fetch_wrong_path(self, event, cause, pc, set_log):
        """What is fetched behind a jump or a mispredicted branch until it redirects the fetch, and how far it
        gets through the pipeline."""
        _, start, id_free, ex_free, _, _ = event["at"]      # IF is free when the branch enters ID, and so on
        redirect = event["redirect"]
        event["wrong_pc"], event["cause"] = pc, cause
        while start < redirect:
            hit = self.l1i.access(pc, "fetch", set_log)
            id_c = max(start + 1 + (0 if hit else self.l1i.miss_penalty), id_free)
            ex = max(id_c + 1, ex_free)
            self.seq += 1
            event["squashed"] += 1
            self.events.append({
                "seq": self.seq, "pc": pc, "word": self.peek_word(pc) & MASK32, "flushed": True,
                "at": tuple(min(t, redirect) for t in (start, id_c, ex, redirect, redirect, redirect)),
            })
            start, id_free, ex_free = id_c, ex, redirect
            pc = (pc + 4) & MASK32

    def undo(self, u):
        """Reverts the effect of the record() call that produced token `u`."""
        if not u:
            return
        (self.seq, self.instructions, self.cycles, self.stalls, self.flushes, self.branches,
         self.taken, self.mispredicts, self.waits, self.next_fetch, self.ahead) = u["s"]
        self.mix[u["mix"]] -= 1
        self.events = list(u["events"])
        for reg, old in reversed(u["prod"]):
            if old is None:
                self.producers.pop(reg, None)
            else:
                self.producers[reg] = old
        if u["pred"] is not None:
            pc, old = u["pred"]
            if old is None:
                self.pred_table.pop(pc, None)
            else:
                self.pred_table[pc] = old
        pc, old = u["hot"]
        if old is None:
            self.hot.pop(pc, None)
        else:
            self.hot[pc] = list(old)
        for cache, index, counter, lines in reversed(u["sets"]):
            cache.restore_set(index, counter, lines)
        self.l1i.restore_token(u["l1i"])
        self.l1d.restore_token(u["l1d"])

    # -- views -------------------------------------------------------------
    @staticmethod
    def _slot(pc, word, bubble=False, reason=None):
        return {"pc": pc, "word": word, "bubble": bubble, "reason": reason}

    def _in_stage(self, stage, cycle):
        """The fetch event that is in a stage, given as its place in STAGES. There is one at most."""
        for e in reversed(self.events):
            if e["at"][stage] <= cycle < e["at"][stage + 1]:
                return e
        return None

    def _slot_at(self, stage, cycle):
        """What a stage shows in a cycle: an instruction, a bubble with its reason, or None."""
        e = self._in_stage(stage, cycle)
        if e is not None:
            return self._slot(e["pc"], e["word"])
        if stage == 0:
            return None
        # A bubble came from the stage before: something stayed there or was squashed, or it held a bubble itself
        e = self._in_stage(stage - 1, cycle - 1)
        if e is None:
            return self._slot_at(stage - 1, cycle - 1)
        if e["flushed"] and e["at"][-1] == cycle:
            return self._slot(e["pc"], e["word"], True, "flush")
        return self._slot(e["pc"], 0, True, ("miss", "stall", "busy", "miss")[stage - 1])

    def shown_cycles(self):
        """The first and the last cycle of the pipeline diagram, or None if it is empty: from the fetch of its first
        row to WB of the last instruction executed."""
        return (self.events[-self.TRACE_LEN:][0]["at"][0], self.cycles) if self.events else None

    def pipeline_view(self, cycle=None):
        """The pipeline in one of the shown_cycles(), or in the present one, in which the last instruction was fetched.
        In a later cycle the stages lack what is fetched after that instruction, which is not known yet."""
        last = next((e for e in reversed(self.events) if not e["flushed"]), None)
        if cycle is not None:
            first, end = self.shown_cycles() or (1, 0)
            if not first <= cycle <= end:
                shows = f"which shows cycles {first} to {end}" if last else "which is empty until an instruction runs"
                raise CycleError(f"Cycle {cycle} is not in the pipeline diagram, {shows}.")
        if last is None:
            return {"cycle": 0, "stages": {s: None for s in STAGES}, "forwarding": [],
                    "hazard": _empty_hazard(), "trace": []}
        C = last["at"][0] if cycle is None else cycle
        trace = []
        for e in self.events[-self.TRACE_LEN:]:
            row = {"seq": e["seq"], "pc": e["pc"], "word": e["word"], "flushed": e["flushed"]}
            if e["flushed"]:
                end = e["at"][-1]
                row |= {"if": e["at"][0], "id": None, "ex": None, "mem": None, "wb": None, "stall": 0}
                row |= {name: at for name, at in zip(("id", "ex"), e["at"][1:]) if at < end}
            else:
                row |= {**dict(zip(("if", "id", "ex", "mem", "wb"), e["at"])), "stall": e["stall"]}
                row |= {name: e[name] for name in ("fetch_wait", "busy") if e[name]}
            trace.append(row)
        return {"cycle": C, "stages": {s: self._slot_at(n, C) for n, s in enumerate(STAGES)},
                "forwarding": [{"from": frm, "to": port, "reg": reg} for e in self.events if not e["flushed"]
                               for frm, port, reg, cycle in e["fwd"] if cycle == C],
                "hazard": self._hazard_at(C) or _empty_hazard(), "trace": trace}

    def _hazard_at(self, C):
        """What holds up the pipeline in a cycle, or the branch or jump that is resolved in it. A stage with
        slow work comes first, then an operand that is missing, then a squashed fetch."""
        instructions = [e for e in self.events if e["at"][0] <= C < e["at"][5] and not e["flushed"]]
        for e in instructions:
            _, _, ex, mem, _, _ = e["at"]
            if mem <= C < mem + e["data_wait"]:
                return {"kind": "miss", "reg": None,
                        "text": f"{e['mn']} at 0x{e['pc']:08x} misses in the data cache; "
                                f"MEM waits {_cycles(e['data_wait'])}"}
            if ex <= C < ex + e["busy"]:
                return {"kind": "busy", "reg": None,
                        "text": f"{e['mn']} at 0x{e['pc']:08x} takes {e['busy'] + 1} cycles in EX"}
        for e in reversed(instructions):
            if e["hz"] and e["free"] - 1 <= C < e["at"][2] - 1:
                h = e["hz"]
                where = " (branch compares in ID)" if e["in_id"] else ""
                fw = "" if self.forwarding else " (forwarding off)"
                return {"kind": h["kind"], "reg": h["reg"],
                        "text": f"{e['mn']} needs {self.decoder.register_name(h['reg'])} from "
                                f"{h['prod_mn']} at 0x{h['prod_pc']:08x}{where}{fw}; stalls {_cycles(e['stall'])}"}
        for e in instructions:
            if e["squashed"] and e["redirect"] == C:
                many = f"{e['squashed']} fetches from" if e["squashed"] > 1 else "fetch at"
                what = f"{many} 0x{e['wrong_pc']:08x} squashed ({_cycles(e['penalty'])})"
                if e["cause"] == "jump":
                    text = f"{e['mn']} at 0x{e['pc']:08x} redirects fetch in {e['stage']}; {what}"
                else:
                    text = (f"{e['mn']} at 0x{e['pc']:08x} was predicted "
                            f"{'taken' if e['branch'][0] else 'not taken'}; {what}")
                return {"kind": e["cause"], "reg": None, "text": text}
        for e in instructions:
            if e["at"][0] <= C < e["at"][0] + e["fetch_wait"]:
                return {"kind": "miss", "reg": None,
                        "text": f"fetch at 0x{e['pc']:08x} misses in the instruction cache; "
                                f"IF waits {_cycles(e['fetch_wait'])}"}
        for e in instructions:
            if e["redirect"] is not None and e["redirect"] - 1 == C:
                where = f"{e['mn']} at 0x{e['pc']:08x} resolved in {e['stage']}"
                flush = f" ({e['penalty']}-cycle flush)"
                if e["branch"] is None:
                    return {"kind": "jump", "reg": None, "text": where + flush}
                pred, taken = e["branch"]
                ok = pred == taken
                return {"kind": "branch" if ok else "mispredict", "reg": None,
                        "text": f"{where}: {'taken' if taken else 'not taken'}, predicted "
                                f"{'taken' if pred else 'not taken'}{' (no penalty)' if ok else flush}"}
        return None

    def stats_view(self):
        hot = sorted(self.hot.items(), key=lambda kv: (-kv[1][1], kv[0]))[:10]
        return {
            "instructions": self.instructions,
            "cycles": self.cycles,
            "cpi": round(self.cycles / self.instructions, 4) if self.instructions else None,
            "stalls": self.stalls,
            "flushes": self.flushes,
            "branches": self.branches,
            "taken": self.taken,
            "mispredicts": self.mispredicts,
            **({"waits": dict(zip(("fetch", "data", "execute"), self.waits))} if self.has_waits else {}),
            "mix": dict(self.mix),
            "hot": [{"pc": pc, "count": c, "cycles": cy, "stall": st} for pc, (c, cy, st) in hot],
        }

    def view(self):
        return {
            "pipeline": self.pipeline_view(),
            "stats": self.stats_view(),
            "cache": {"l1d": self.l1d.view(), "l1i": self.l1i.view()},
            "config": copy.deepcopy(self.config),
        }


def replay(lines, config=None):
    """A TimingModel that has run a whole trace, given as its lines (docs/spec/trace-v1.md). Its view()
    is the one the simulator shows after the same run, except that a read syscall still waiting for
    input when the trace ends is not in the trace. Raises TraceError if there is no such instruction set."""
    model = None
    for kind, obj in trace.read(lines):
        if kind == "header":
            try:
                isa = instruction_sets.module(obj["isa"])
            except ValueError as e:
                raise trace.TraceError(f"header.isa: {e}") from None
            model = TimingModel(isa, config, peek_word=trace.image_word(obj))
        elif kind == "checkpoint":
            raise trace.TraceError("a shortened trace cannot be replayed")
        elif kind == "record" and "insn" in obj:        # a fetch that failed never enters the pipeline
            model.record(trace.from_json(obj), want_undo=False)
    return model
