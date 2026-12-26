"""A 5-stage pipeline simulated clock by clock, to test the timing model against.

`simulate` keeps what sits in IF, ID, EX, MEM and WB and moves it on at the end of every cycle. No start cycle is
computed: a row only notes the cycle in which its instruction was seen to enter each stage.
"""
from typing import NamedTuple, Optional

STAGES = ("IF", "ID", "EX", "MEM", "WB")
IF, ID, EX, MEM, WB = range(5)


class Ins(NamedTuple):
    """One executed instruction."""
    pc: int
    srcs: tuple = ()
    dests: tuple = ()
    is_load: bool = False
    unit: Optional[str] = None  # "multiply" or "divide"
    compares: bool = False
    is_branch: bool = False
    is_jump: bool = False
    taken: bool = False
    predicted: bool = False
    wrong_pc: Optional[int] = None  # where the wrong fetches start, if this instruction squashes
    mem: Optional[tuple] = None  # (one byte address for each block touched, is_write)


class Cache:
    """Set-associative, write-allocate. A write costs what a read does, so the write policy changes nothing."""

    def __init__(self, config):
        if config["replacement"].upper() not in ("LRU", "FIFO"):
            raise ValueError(f"replacement {config['replacement']!r} is not modelled")
        self.lru = config["replacement"].upper() == "LRU"
        self.block, self.assoc, self.penalty = config["block"], config["assoc"], config["miss_penalty"]
        # The blocks of each set, the next one to be replaced first.
        self.sets = [[] for _ in range(config["size"] // (self.block * self.assoc))]
        self.misses = 0

    def access(self, address):
        """The extra cycles of a read or write, which brings its block in."""
        block = address // self.block
        lines = self.sets[block % len(self.sets)]
        if block in lines:
            if self.lru:
                lines.append(lines.pop(lines.index(block)))
            return 0
        if len(lines) == self.assoc:
            lines.pop(0)
        lines.append(block)
        self.misses += 1
        return self.penalty


class Slot:
    """What occupies a stage: an executed instruction, or a wrong fetch (`ins` is None)."""

    def __init__(self, name, pc, ins=None, producers=()):
        self.name, self.pc, self.ins, self.producers = name, pc, ins, producers
        self.entered = [None] * 5  # the cycle in which it entered each stage
        self.work = 0  # cycles its stage still needs

    def reached(self, stage, cycle):
        return self.entered[stage] is not None and self.entered[stage] <= cycle


def _executed(program):
    """The program's slots, each with the slots that last wrote its source registers."""
    slots, writer = [], {}
    for index, ins in enumerate(program):
        slot = Slot(("instr", index), ins.pc, ins, [writer[r] for r in ins.srcs if r in writer])
        slots.append(slot)
        writer.update((r, slot) for r in ins.dests)
    return slots


def simulate(program, config):
    forwarding, branch_stage = config["forwarding"], STAGES.index(config["branch_stage"])
    icache, dcache = Cache(config["l1i"]), Cache(config["l1d"])

    def work(slot, stage):
        """Cycles the stage needs for the slot. Accesses the caches, so it is asked once, on entry."""
        if stage == IF:
            return 1 + icache.access(slot.pc)
        if slot.ins and stage == EX and slot.ins.unit:
            return config["ex_cycles"][slot.ins.unit]
        if slot.ins and stage == MEM and slot.ins.mem:
            return 1 + sum(dcache.access(address) for address in slot.ins.mem[0])
        return 1

    def operands_ready(slot, cycle):
        """Whether the slot, in ID in `cycle`, can be in EX in the next one."""
        if not slot.ins:
            return True
        used_in_id = not forwarding or (slot.ins.compares and branch_stage == ID)
        when = cycle if used_in_id else cycle + 1
        return all(p.reached(MEM if forwarding and not p.ins.is_load else WB, when) for p in slot.producers)

    executed, wrong = _executed(program), []
    stages, occupancy = [None] * 5, {}
    fetched = 0  # executed instructions fetched so far
    wrong_pc = None  # the next wrong fetch, while a branch or jump that squashes is not resolved
    cycle = 0
    while fetched < len(executed) or any(stages):
        cycle += 1
        if stages[IF] is None:
            if wrong_pc is not None:
                stages[IF] = Slot(("wrong", len(wrong)), wrong_pc)
                wrong.append(stages[IF])
                wrong_pc += 4
            elif fetched < len(executed):
                stages[IF] = executed[fetched]
                fetched += 1
            if stages[IF]:
                stages[IF].entered[IF] = cycle
        for stage, slot in enumerate(stages):
            if slot:
                if slot.entered[stage] == cycle:
                    slot.work = work(slot, stage)
                slot.work = max(slot.work - 1, 0)
        occupancy[cycle] = {name: slot and slot.name for name, slot in zip(STAGES, stages)}

        # The end of the cycle. From WB back to IF, so that a stage whose occupant moves on is already empty.
        for stage in reversed(range(5)):
            slot = stages[stage]
            if not slot or slot.work or (stage != WB and stages[stage + 1]):
                continue
            if stage == ID and not operands_ready(slot, cycle):
                continue
            stages[stage] = None
            if stage != WB:
                stages[stage + 1] = slot
                slot.entered[stage + 1] = cycle + 1
            if slot.ins and slot.ins.wrong_pc is not None:
                if stage == IF:
                    wrong_pc = slot.ins.wrong_pc
                elif stage == (branch_stage if slot.ins.compares else ID):
                    wrong_pc = None
                    stages[:] = [s if s and s.ins else None for s in stages]

    return {"rows": [tuple(slot.entered) for slot in executed],
            "wrong": [(slot.pc, *slot.entered[:MEM]) for slot in wrong],
            "cycles": executed[-1].entered[WB] if executed else 0,
            "i_misses": icache.misses, "d_misses": dcache.misses, "occupancy": occupancy}


CODE, DATA = 0x00400000, 0x10010000
KINDS = {"alu": 8, "load": 5, "store": 3, "multiply": 2, "divide": 2, "branch": 5, "jump": 1, "jump_register": 1}


def _random_code(rng, size):
    """The static instructions as (kind, target index, whether it touches two blocks, fields of Ins)."""
    code = []
    for index in range(size):
        last = index == size - 1
        kind = "jump" if last else rng.choices(list(KINDS), KINDS.values())[0]
        # Only the last jump goes back: another one could close a loop without a way out.
        target = rng.randrange(size // 2 if last else size)
        if kind == "jump" and not last:
            target = rng.randint(index + 1, size - 1)
        wide = kind in ("load", "store") and rng.random() < 0.25
        reads = {"alu": rng.randint(0, 2), "load": 1, "branch": rng.randint(1, 2), "jump": 0, "jump_register": 1}
        writes = {"alu": 1, "load": 1 + wide, "multiply": rng.randint(1, 2), "divide": 2,
                  "jump": rng.randint(0, 1), "jump_register": rng.randint(0, 1)}
        code.append((kind, target, wide, {
            "srcs": tuple(rng.choices(range(6), k=reads.get(kind, 2))),
            "dests": tuple(rng.sample(range(6), writes.get(kind, 0))),
            "is_load": kind == "load", "unit": kind if kind in ("multiply", "divide") else None,
            "compares": kind in ("branch", "jump_register"),
            "is_branch": kind == "branch", "is_jump": kind in ("jump", "jump_register")}))
    return code


def random_program(rng, length):
    """`length` instructions executed on a random walk through random code."""
    size = rng.randint(4, 48)
    code, program, index = _random_code(rng, size), [], 0
    while len(program) < length:
        kind, target, wide, fields = code[index]
        pc, following = CODE + 4 * index, index + 1
        taken = predicted = False
        wrong_pc = mem = None
        if kind == "branch":
            taken, predicted = rng.random() < 0.5, rng.random() < 0.5
            if taken != predicted:
                wrong_pc = CODE + 4 * target if predicted else pc + 4
        elif fields["is_jump"]:
            taken, wrong_pc = True, pc + 4
            if kind == "jump_register":
                target = rng.randrange(size)
        elif kind in ("load", "store"):
            address = DATA + 4 * rng.randrange(64)
            # 8 bytes from 4 before a multiple of 16 are in exactly two blocks, whether of 4, 8 or 16 bytes.
            addresses = [address | 12, (address | 12) + 4] if wide else [address]
            mem = (addresses, kind == "store")
        program.append(Ins(pc, taken=taken, predicted=predicted, wrong_pc=wrong_pc, mem=mem, **fields))
        index = target if taken else following
    return program


def random_config(rng):
    def cache():
        block, assoc = rng.choice((4, 8, 16)), rng.choice((1, 2, 4))
        return {"size": rng.choice([size for size in (16, 32, 64, 128, 256) if size >= block * assoc]),
                "block": block, "assoc": assoc, "replacement": rng.choice(("LRU", "FIFO")),
                "miss_penalty": rng.choice((0, 1, 3, 10))}

    return {"forwarding": rng.random() < 0.7, "branch_stage": rng.choice(("ID", "EX", "MEM")),
            "ex_cycles": {"multiply": rng.randint(1, 12), "divide": rng.randint(1, 12)},
            "l1i": cache(), "l1d": {**cache(), "write_policy": rng.choice(("Write-Back", "Write-Through"))}}
