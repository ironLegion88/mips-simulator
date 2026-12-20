# backend/timing_model.py
"""
Trace-driven timing model for the functional MIPS simulator.

The functional simulator executes instructions; after each one it hands this model a
record (pc, 32-bit word, branch outcome, data-memory access). From the word the model
derives the decoded fields, source/destination registers and instruction class, and
computes when the instruction would occupy each stage of a classic 5-stage in-order
pipeline (IF ID EX MEM WB):

* Data hazards
  - forwarding on : EX/MEM->EX and MEM/WB->EX bypasses. An ALU result can be used by the
    next instruction's EX with no stall; a load result is one cycle later, so a dependent
    instruction directly after a load stalls 1 cycle (load-use).
  - forwarding off: operands are read from the register file in ID (written in the first
    half of WB, read in the second half), so a RAW on either of the previous two
    instructions stalls 2 or 1 cycles; a load-use stalls 2 cycles.
  - Branches and jr/jalr are resolved in ID, so their operands are needed one cycle
    earlier (in ID). With forwarding an ALU result reaches ID one cycle after its EX
    (1 stall if the producer is the previous instruction) and a load result after MEM
    (2 stalls if the previous instruction is the load).
* Control hazards: branches and jumps are resolved in ID. A jump (j, jal, jr, jalr, eret)
  always squashes the one instruction fetched behind it (1 cycle). A conditional branch
  squashes it only when the predictor was wrong. Predictors: 'not-taken', 'taken'
  (target supplied by an ideal BTB), '1bit' and '2bit' (per-PC tables; 1bit starts at
  not-taken, the 2-bit counter starts at 1 = weakly not-taken).
* Caches: every fetch (including squashed wrong-path fetches) goes to an L1i and every
  load/store to an L1d (cache_simulator.CacheLevel, LRU, write-allocate). Cache latency
  is reported but does not add pipeline cycles, so CPI is pipeline-only.
* All functional units have single-cycle EX (FP and mult/div included).

Register identifiers used in hazards/forwarding: 0-31 GPRs, 32-63 FPRs ($f0-$f31),
64 = HI, 65 = LO, 66 = FP condition flag.

record() returns an undo token that undo() uses to restore the model exactly
(pipeline window, statistics, predictor tables and cache contents).
"""
import copy
from collections import deque

from backend.cache_simulator import CacheLevel
from backend.mips_consts import COP1_REV

MASK32 = 0xFFFFFFFF

REG_FPR_BASE = 32
REG_HI = 64
REG_LO = 65
REG_FCC = 66

GPR_NAMES = ["$zero", "$at", "$v0", "$v1", "$a0", "$a1", "$a2", "$a3",
             "$t0", "$t1", "$t2", "$t3", "$t4", "$t5", "$t6", "$t7",
             "$s0", "$s1", "$s2", "$s3", "$s4", "$s5", "$s6", "$s7",
             "$t8", "$t9", "$k0", "$k1", "$gp", "$sp", "$fp", "$ra"]

STAGES = ("IF", "ID", "EX", "MEM", "WB")
MIX_KEYS = ("alu", "load", "store", "branch", "jump", "muldiv", "fp", "syscall", "other")
PREDICTORS = ("not-taken", "taken", "1bit", "2bit")
WRITE_POLICIES = ("write-back", "write-through")

DEFAULT_CONFIG = {
    "forwarding": True,
    "predictor": "not-taken",
    "l1d": {"size": 4096, "block": 16, "assoc": 2, "write_policy": "write-back"},
    "l1i": {"size": 4096, "block": 16, "assoc": 2},
}

MAX_CACHE_SIZE = 256 * 1024
MAX_ASSOC = 256


def reg_name(reg):
    if reg is None:
        return "?"
    if 0 <= reg < 32:
        return GPR_NAMES[reg]
    if REG_FPR_BASE <= reg < REG_FPR_BASE + 32:
        return f"$f{reg - REG_FPR_BASE}"
    return {REG_HI: "HI", REG_LO: "LO", REG_FCC: "FCC"}.get(reg, f"r{reg}")


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

class ConfigError(ValueError):
    pass


def default_config():
    return copy.deepcopy(DEFAULT_CONFIG)


def _is_pow2(n):
    return n > 0 and (n & (n - 1)) == 0


def validate_config(cfg):
    if not isinstance(cfg.get("forwarding"), bool):
        raise ConfigError("'forwarding' must be true or false")
    if cfg.get("predictor") not in PREDICTORS:
        raise ConfigError(f"'predictor' must be one of {', '.join(PREDICTORS)}")
    for name in ("l1d", "l1i"):
        c = cfg.get(name)
        if not isinstance(c, dict):
            raise ConfigError(f"'{name}' must be an object")
        for key in ("size", "block", "assoc"):
            v = c.get(key)
            if isinstance(v, bool) or not isinstance(v, int):
                raise ConfigError(f"'{name}.{key}' must be an integer")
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
        if name == "l1d" and c.get("write_policy", "write-back") not in WRITE_POLICIES:
            raise ConfigError("'l1d.write_policy' must be 'write-back' or 'write-through'")
    return cfg


def merge_config(current, patch):
    """Returns a validated copy of `current` with the (partial) `patch` applied."""
    if not isinstance(patch, dict):
        raise ConfigError("Config must be a JSON object")
    new = copy.deepcopy(current)
    for key, value in patch.items():
        if key == "forwarding":
            if not isinstance(value, bool):
                raise ConfigError("'forwarding' must be true or false")
            new["forwarding"] = value
        elif key == "predictor":
            if value not in PREDICTORS:
                raise ConfigError(f"'predictor' must be one of {', '.join(PREDICTORS)}")
            new["predictor"] = value
        elif key in ("l1d", "l1i"):
            if not isinstance(value, dict):
                raise ConfigError(f"'{key}' must be an object")
            allowed = {"size", "block", "assoc"} | ({"write_policy"} if key == "l1d" else set())
            for sub, v in value.items():
                if sub not in allowed:
                    raise ConfigError(f"Unknown config key '{key}.{sub}'")
                if sub == "write_policy":
                    if v not in WRITE_POLICIES:
                        raise ConfigError("'l1d.write_policy' must be 'write-back' or 'write-through'")
                elif isinstance(v, bool) or not isinstance(v, int):
                    raise ConfigError(f"'{key}.{sub}' must be an integer")
                new[key][sub] = v
        else:
            raise ConfigError(f"Unknown config key '{key}'")
    validate_config(new)
    return new


# ---------------------------------------------------------------------------
# Static instruction analysis
# ---------------------------------------------------------------------------

class InstrInfo:
    __slots__ = ("word", "mnemonic", "kind", "srcs", "dests", "is_load", "is_store", "id_resolve",
                 "is_branch", "is_jump", "simm", "fields")

    def __init__(self, word):
        self.word = word
        self.mnemonic = "unknown"
        self.kind = "other"
        self.srcs = ()        # tuple of (reg_id, port) where port is "A" or "B"
        self.dests = ()       # tuple of reg_ids
        self.is_load = False
        self.is_store = False
        self.id_resolve = False  # operands needed in ID (branch / jr / jalr)
        self.is_branch = False   # conditional branch
        self.is_jump = False     # unconditional control transfer
        self.simm = 0
        self.fields = {}

    @property
    def load_dest(self):
        return self.dests[0] if self.is_load and self.dests else None

    def branch_target(self, pc):
        return (pc + 4 + (self.simm << 2)) & MASK32


_R_ALU3 = {0x20: "add", 0x21: "addu", 0x22: "sub", 0x23: "subu", 0x24: "and", 0x25: "or",
           0x26: "xor", 0x27: "nor", 0x2a: "slt", 0x2b: "sltu", 0x04: "sllv", 0x06: "srlv", 0x07: "srav"}
_R_SHIFT = {0x00: "sll", 0x02: "srl", 0x03: "sra"}
_I_ALU = {0x08: "addi", 0x09: "addiu", 0x0a: "slti", 0x0b: "sltiu", 0x0c: "andi", 0x0d: "ori", 0x0e: "xori"}
_LOADS = {0x20: "lb", 0x21: "lh", 0x23: "lw", 0x24: "lbu", 0x25: "lhu"}
_STORES = {0x28: "sb", 0x29: "sh", 0x2b: "sw"}
_REGIMM = {0x00: "bltz", 0x01: "bgez", 0x10: "bltzal", 0x11: "bgezal"}

_ANALYZE_CACHE = {}


def analyze(word):
    """Decodes a 32-bit instruction word into an InstrInfo (cached)."""
    word &= MASK32
    info = _ANALYZE_CACHE.get(word)
    if info is not None:
        return info
    info = InstrInfo(word)
    op = (word >> 26) & 0x3F
    rs = (word >> 21) & 0x1F
    rt = (word >> 16) & 0x1F
    rd = (word >> 11) & 0x1F
    shamt = (word >> 6) & 0x1F
    funct = word & 0x3F
    imm = word & 0xFFFF
    info.simm = imm - 0x10000 if imm & 0x8000 else imm
    info.fields = {"opcode": op, "rs": rs, "rt": rt, "rd": rd, "shamt": shamt, "funct": funct,
                   "imm": imm, "addr": word & 0x03FFFFFF}
    srcs, dests = [], []
    F = REG_FPR_BASE

    def gdest(r):
        if r != 0:
            dests.append(r)

    if word == 0:
        info.mnemonic, info.kind = "nop", "other"
    elif op == 0x00:
        if funct in _R_ALU3:
            info.mnemonic, info.kind = _R_ALU3[funct], "alu"
            srcs += [(rs, "A"), (rt, "B")]
            gdest(rd)
        elif funct in _R_SHIFT:
            info.mnemonic, info.kind = _R_SHIFT[funct], "alu"
            srcs.append((rt, "B"))
            gdest(rd)
        elif funct == 0x08:
            info.mnemonic, info.kind = "jr", "jump"
            srcs.append((rs, "A"))
            info.is_jump = info.id_resolve = True
        elif funct == 0x09:
            info.mnemonic, info.kind = "jalr", "jump"
            srcs.append((rs, "A"))
            gdest(rd if rd != 0 else 31)
            info.is_jump = info.id_resolve = True
        elif funct in (0x10, 0x12):
            info.mnemonic, info.kind = ("mfhi" if funct == 0x10 else "mflo"), "muldiv"
            srcs.append((REG_HI if funct == 0x10 else REG_LO, "A"))
            gdest(rd)
        elif funct in (0x11, 0x13):
            info.mnemonic, info.kind = ("mthi" if funct == 0x11 else "mtlo"), "muldiv"
            srcs.append((rs, "A"))
            dests.append(REG_HI if funct == 0x11 else REG_LO)
        elif funct in (0x18, 0x19, 0x1a, 0x1b):
            info.mnemonic = {0x18: "mult", 0x19: "multu", 0x1a: "div", 0x1b: "divu"}[funct]
            info.kind = "muldiv"
            srcs += [(rs, "A"), (rt, "B")]
            dests += [REG_HI, REG_LO]
        elif funct == 0x0c:
            info.mnemonic, info.kind = "syscall", "syscall"
            srcs += [(2, "A"), (4, "B"), (5, "B"), (6, "B"), (F + 12, "B"), (F + 13, "B")]
            dests += [2]
        elif funct == 0x0d:
            info.mnemonic, info.kind = "break", "other"
    elif op in (0x02, 0x03):
        info.mnemonic, info.kind = ("j" if op == 0x02 else "jal"), "jump"
        info.is_jump = True
        if op == 0x03:
            dests.append(31)
    elif op in (0x04, 0x05):
        info.mnemonic, info.kind = ("beq" if op == 0x04 else "bne"), "branch"
        srcs += [(rs, "A"), (rt, "B")]
        info.is_branch = info.id_resolve = True
    elif op in (0x06, 0x07):
        info.mnemonic, info.kind = ("blez" if op == 0x06 else "bgtz"), "branch"
        srcs.append((rs, "A"))
        info.is_branch = info.id_resolve = True
    elif op == 0x01 and rt in _REGIMM:
        info.mnemonic, info.kind = _REGIMM[rt], "branch"
        srcs.append((rs, "A"))
        info.is_branch = info.id_resolve = True
        if rt in (0x10, 0x11):
            dests.append(31)
    elif op in _I_ALU:
        info.mnemonic, info.kind = _I_ALU[op], "alu"
        srcs.append((rs, "A"))
        gdest(rt)
    elif op == 0x0f:
        info.mnemonic, info.kind = "lui", "alu"
        gdest(rt)
    elif op == 0x1c and funct == 0x02:
        info.mnemonic, info.kind = "mul", "muldiv"
        srcs += [(rs, "A"), (rt, "B")]
        gdest(rd)
        dests += [REG_HI, REG_LO]  # as in MARS, mul also writes HI and LO
    elif op in _LOADS:
        info.mnemonic, info.kind = _LOADS[op], "load"
        srcs.append((rs, "A"))
        gdest(rt)
        info.is_load = True
    elif op in _STORES:
        info.mnemonic, info.kind = _STORES[op], "store"
        srcs += [(rs, "A"), (rt, "B")]
        info.is_store = True
    elif op == 0x31:
        info.mnemonic, info.kind = "lwc1", "load"
        srcs.append((rs, "A"))
        dests.append(F + rt)
        info.is_load = True
    elif op == 0x35:
        info.mnemonic, info.kind = "ldc1", "load"
        srcs.append((rs, "A"))
        dests += [F + rt, F + ((rt + 1) & 31)]
        info.is_load = True
    elif op == 0x39:
        info.mnemonic, info.kind = "swc1", "store"
        srcs += [(rs, "A"), (F + rt, "B")]
        info.is_store = True
    elif op == 0x3d:
        info.mnemonic, info.kind = "sdc1", "store"
        srcs += [(rs, "A"), (F + rt, "B"), (F + ((rt + 1) & 31), "B")]
        info.is_store = True
    elif op == 0x11:
        info.kind = "fp"
        if rs == 0x00:
            info.mnemonic = "mfc1"
            srcs.append((F + rd, "A"))
            gdest(rt)
        elif rs == 0x04:
            info.mnemonic = "mtc1"
            srcs.append((rt, "A"))
            dests.append(F + rd)
        elif rs == 0x08:
            info.mnemonic, info.kind = ("bc1t" if rt & 1 else "bc1f"), "branch"
            srcs.append((REG_FCC, "A"))
            info.is_branch = info.id_resolve = True
        elif rs in (0x10, 0x11, 0x14):
            name = COP1_REV.get((rs, funct))
            src_double = rs == 0x11
            fs, ft, fd = rd, rt, shamt

            def fregs(r, dbl):
                return [F + r, F + ((r + 1) & 31)] if dbl else [F + r]

            if name is None:
                info.mnemonic = "cop1"
            else:
                info.mnemonic = name
                if name.startswith("c."):
                    srcs += [(r, "A") for r in fregs(fs, src_double)]
                    srcs += [(r, "B") for r in fregs(ft, src_double)]
                    dests.append(REG_FCC)
                elif name.startswith("cvt."):
                    dst_double = name.startswith("cvt.d")
                    srcs += [(r, "A") for r in fregs(fs, src_double)]
                    dests += fregs(fd, dst_double)
                else:
                    srcs += [(r, "A") for r in fregs(fs, src_double)]
                    if name.split(".")[0] in ("add", "sub", "mul", "div"):
                        srcs += [(r, "B") for r in fregs(ft, src_double)]
                    dests += fregs(fd, src_double)
        else:
            info.mnemonic = "cop1"
    elif op == 0x10:
        if word == 0x42000018:
            info.mnemonic, info.kind = "eret", "jump"
            info.is_jump = True
        elif rs == 0x00:
            info.mnemonic, info.kind = "mfc0", "other"
            gdest(rt)
        elif rs == 0x04:
            info.mnemonic, info.kind = "mtc0", "other"
            srcs.append((rt, "A"))
        else:
            info.mnemonic = "cop0"

    info.srcs = tuple((r, p) for r, p in srcs if r != 0)
    info.dests = tuple(dests)
    _ANALYZE_CACHE[word] = info
    return info


# ---------------------------------------------------------------------------
# Cache wrapper
# ---------------------------------------------------------------------------

class CacheModel:
    """Wraps cache_simulator.CacheLevel with access bookkeeping, JSON view and undo support."""
    RECENT = 64

    def __init__(self, size, block, assoc, write_policy="write-back"):
        self.level = CacheLevel(size, block, assoc,
                                write_policy="Write-Back" if write_policy == "write-back" else "Write-Through",
                                replacement_policy="LRU")
        self.block = block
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
            # lru: recency rank, 0 = most recently used; invalid ways rank after valid ones,
            # so the way with the highest value in a set is the next one to be filled/replaced.
            order = sorted(range(len(lines)),
                           key=lambda i: (0, -lines[i].lru_counter) if lines[i].valid else (1, -i))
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


class TimingModel:
    WINDOW = 16       # recent fetch events kept for the pipeline snapshot / trace
    TRACE_LEN = 12

    def __init__(self, config=None, peek_word=None):
        self.config = copy.deepcopy(config if config is not None else DEFAULT_CONFIG)
        validate_config(self.config)
        self.forwarding = self.config["forwarding"]
        self.predictor = self.config["predictor"]
        d, i = self.config["l1d"], self.config["l1i"]
        self.l1d = CacheModel(d["size"], d["block"], d["assoc"], d.get("write_policy", "write-back"))
        self.l1i = CacheModel(i["size"], i["block"], i["assoc"])
        self.peek_word = peek_word or (lambda pc: 0)

        self.seq = 0            # fetch counter (includes squashed fetches)
        self.instructions = 0
        self.cycles = 0
        self.stalls = 0
        self.flushes = 0
        self.branches = 0
        self.taken = 0
        self.mispredicts = 0
        self.next_fetch = 1     # cycle in which the next instruction is fetched
        self.prev_ex = 0        # EX cycle of the previous instruction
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
    def record(self, pc, word, taken=False, mem=None, want_undo=True):
        """Feeds one executed instruction. mem = (addr, size, is_write) or None.
        Returns an undo token (or None when want_undo is False)."""
        pc &= MASK32
        word &= MASK32
        info = analyze(word)
        taken = bool(taken)
        set_log = [] if want_undo else None
        undo = None
        if want_undo:
            hot_old = self.hot.get(pc)
            undo = {
                "s": (self.seq, self.instructions, self.cycles, self.stalls, self.flushes, self.branches,
                      self.taken, self.mispredicts, self.next_fetch, self.prev_ex),
                "mix": info.kind,
                "events": tuple(self.events),
                "prod": [],
                "pred": None,
                "hot": (pc, tuple(hot_old) if hot_old is not None else None),
                "l1i": self.l1i.state_token(),
                "l1d": self.l1d.state_token(),
                "sets": set_log,
            }

        # Fetch
        f = self.next_fetch
        self.seq += 1
        seq = self.seq
        self.l1i.access(pc, "fetch", set_log)

        # Decode / hazard detection
        id_c = max(f + 1, self.prev_ex)
        natural_ex = id_c + 1
        ex = natural_ex
        binding = None
        in_id = info.id_resolve
        fwd_on = self.forwarding
        producers = self.producers
        for reg, port in info.srcs:
            p = producers.get(reg)
            if p is None:
                continue
            if fwd_on:
                ready = (p[1] + 1) if p[3] else (p[0] + 1)
                req = ready + 1 if in_id else ready
            else:
                req = p[2] + 1
            if req > ex:
                ex = req
                binding = (reg, p)
        stall = ex - natural_ex
        mem_c = ex + 1
        wb = ex + 2

        fwds = []
        if fwd_on:
            for reg, port in info.srcs:
                p = producers.get(reg)
                if p is None:
                    continue
                if in_id:
                    t = ex - 1
                    if p[1] == t and not p[3]:
                        fwds.append(("EX/MEM", port, reg, t))
                elif p[1] == ex and not p[3]:
                    fwds.append(("EX/MEM", port, reg, ex))
                elif p[2] == ex:
                    fwds.append(("MEM/WB", port, reg, ex))

        hz = None
        if stall and binding is not None:
            reg, p = binding
            hz = {"kind": "load-use" if p[3] else "raw", "reg": reg, "prod_pc": p[5],
                  "prod_mn": analyze(p[6]).mnemonic}

        # Data cache
        if mem is not None:
            addr, size, is_write = mem
            addr &= MASK32
            kind = "write" if is_write else "read"
            self.l1d.access(addr, kind, set_log)
            last_byte = (addr + max(int(size), 1) - 1) & MASK32
            if last_byte // self.l1d.block != addr // self.l1d.block:
                self.l1d.access(last_byte, kind, set_log)

        # Control flow
        penalty = 0
        pred = None
        wrong_pc = None
        cause = None
        if info.is_jump:
            penalty, wrong_pc, cause = 1, (pc + 4) & MASK32, "jump"
        elif info.is_branch:
            self.branches += 1
            if taken:
                self.taken += 1
            pred = self._predict_and_update(pc, taken, undo)
            if pred != taken:
                self.mispredicts += 1
                penalty, cause = 1, "mispredict"
                wrong_pc = info.branch_target(pc) if pred else (pc + 4) & MASK32

        self.events.append({
            "type": "instr", "seq": seq, "pc": pc, "word": word, "if": f, "id": id_c, "ex": ex,
            "mem": mem_c, "wb": wb, "stall": stall, "fwd": fwds, "hz": hz, "mn": info.mnemonic,
            "branch": (pred, taken) if info.is_branch else None, "jump": info.is_jump,
            "in_id": in_id,
        })
        if penalty:
            self.flushes += 1
            self.seq += 1
            self.events.append({
                "type": "flush", "seq": self.seq, "pc": wrong_pc, "word": self.peek_word(wrong_pc) & MASK32,
                "if": id_c, "squash": ex - 1, "cause": cause, "cause_pc": pc, "cause_mn": info.mnemonic,
                "pred": pred,
            })
            self.l1i.access(wrong_pc, "fetch", set_log)
            self.next_fetch = ex
        else:
            self.next_fetch = id_c
        self.prev_ex = ex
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
        self.stalls += stall
        self.mix[info.kind] += 1
        h = self.hot.get(pc)
        if h is None:
            h = self.hot[pc] = [0, 0, 0]
        h[0] += 1
        h[1] += 1 + stall + penalty
        h[2] += stall + penalty
        return undo

    def undo(self, u):
        """Reverts the effect of the record() call that produced token `u`."""
        if not u:
            return
        (self.seq, self.instructions, self.cycles, self.stalls, self.flushes, self.branches,
         self.taken, self.mispredicts, self.next_fetch, self.prev_ex) = u["s"]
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

    def pipeline_view(self):
        last = None
        for e in reversed(self.events):
            if e["type"] == "instr":
                last = e
                break
        if last is None:
            return {"cycle": 0, "stages": {s: None for s in STAGES}, "forwarding": [],
                    "hazard": _empty_hazard(), "trace": []}
        C = last["if"]
        stages = {s: None for s in STAGES}
        forwarding = []
        hazard = None
        for e in self.events:
            if e["type"] == "instr":
                if e["if"] <= C < e["id"]:
                    stages["IF"] = self._slot(e["pc"], e["word"])
                if e["id"] <= C < e["ex"]:
                    stages["ID"] = self._slot(e["pc"], e["word"])
                if e["ex"] == C:
                    stages["EX"] = self._slot(e["pc"], e["word"])
                if e["mem"] == C:
                    stages["MEM"] = self._slot(e["pc"], e["word"])
                if e["wb"] == C:
                    stages["WB"] = self._slot(e["pc"], e["word"])
                for k in range(e["stall"]):
                    b = e["id"] + 1 + k  # bubble enters EX in this cycle
                    if b == C:
                        stages["EX"] = self._slot(e["pc"], 0, True, "stall")
                    elif b + 1 == C:
                        stages["MEM"] = self._slot(e["pc"], 0, True, "stall")
                    elif b + 2 == C:
                        stages["WB"] = self._slot(e["pc"], 0, True, "stall")
                for frm, port, reg, cyc in e["fwd"]:
                    if cyc == C:
                        forwarding.append({"from": frm, "to": port, "reg": reg})
            else:
                s = e["squash"]
                if e["if"] <= C <= s:
                    stages["IF"] = self._slot(e["pc"], e["word"])
                for stage, offset in (("ID", 1), ("EX", 2), ("MEM", 3), ("WB", 4)):
                    if C == s + offset:
                        stages[stage] = self._slot(e["pc"], e["word"], True, "flush")

        # Hazard visible in this cycle: a stall detected in ID, a squashed fetch in ID,
        # or a branch being resolved in ID.
        for e in self.events:
            if e["type"] == "instr" and e["hz"] and e["id"] <= C < e["ex"] - 1:
                h = e["hz"]
                what = "load-use" if h["kind"] == "load-use" else "RAW hazard"
                where = " (branch compares in ID)" if e["in_id"] else ""
                fw = "" if self.forwarding else " (forwarding off)"
                hazard = {"kind": h["kind"], "reg": h["reg"],
                          "text": f"{what}: {e['mn']} needs {reg_name(h['reg'])} from {h['prod_mn']} at "
                                  f"0x{h['prod_pc']:08x}{where}{fw}; stalls {e['stall']} cycle(s)"}
        if hazard is None:
            for e in self.events:
                if e["type"] == "flush" and e["squash"] + 1 == C:
                    if e["cause"] == "jump":
                        text = (f"{e['cause_mn']} at 0x{e['cause_pc']:08x} redirects fetch in ID; "
                                f"fetch at 0x{e['pc']:08x} squashed (1 cycle)")
                    else:
                        text = (f"{e['cause_mn']} at 0x{e['cause_pc']:08x} mispredicted "
                                f"(predicted {'taken' if e['pred'] else 'not taken'}); "
                                f"fetch at 0x{e['pc']:08x} squashed (1 cycle)")
                    hazard = {"kind": e["cause"], "reg": None, "text": text}
        if hazard is None:
            for e in self.events:
                if e["type"] == "instr" and e["id"] <= C == e["ex"] - 1:
                    if e["branch"] is not None:
                        pred, taken = e["branch"]
                        ok = pred == taken
                        hazard = {"kind": "branch" if ok else "mispredict", "reg": None,
                                  "text": f"{e['mn']} at 0x{e['pc']:08x} resolved in ID: "
                                          f"{'taken' if taken else 'not taken'}, predicted "
                                          f"{'taken' if pred else 'not taken'}"
                                          f"{' (no penalty)' if ok else ' (1-cycle flush)'}"}
                    elif e["jump"]:
                        hazard = {"kind": "jump", "reg": None,
                                  "text": f"{e['mn']} at 0x{e['pc']:08x} resolved in ID (1-cycle flush)"}

        trace = []
        for e in self.events[-self.TRACE_LEN:]:
            if e["type"] == "instr":
                trace.append({"seq": e["seq"], "pc": e["pc"], "word": e["word"], "flushed": False,
                              "if": e["if"], "id": e["id"], "ex": e["ex"], "mem": e["mem"], "wb": e["wb"],
                              "stall": e["stall"]})
            else:
                trace.append({"seq": e["seq"], "pc": e["pc"], "word": e["word"], "flushed": True,
                              "if": e["if"], "id": None, "ex": None, "mem": None, "wb": None, "stall": 0})
        return {"cycle": C, "stages": stages, "forwarding": forwarding,
                "hazard": hazard or _empty_hazard(), "trace": trace}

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
