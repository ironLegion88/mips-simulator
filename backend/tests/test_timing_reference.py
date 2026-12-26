"""The timing model against a pipeline that is simulated clock by clock (pipeline_reference.py), on random programs and
configurations, and that pipeline against cycles worked out by hand."""
import random
from collections import namedtuple

import pytest

from backend.isa import module
from backend.tests.pipeline_reference import DATA, Ins, random_config, random_program, simulate
from backend.timing_model import STAGES, CycleError, InstrInfo, TimingModel, default_config

Record = namedtuple("Record", "pc insn taken mem")


class Model(TimingModel):
    """Runs a program of the reference: `insn` is an instruction's place in it, and its predictions are given."""

    def __init__(self, program, config, count=None):
        """Executes the first `count` instructions, or all of them, and keeps every fetch."""
        super().__init__(module("mips32"), config)
        self.WINDOW = 10 ** 9
        self.program, self.decoder = program, self
        for index in range(len(program) if count is None else count):
            self.execute(index)

    def execute(self, index):
        self.now = ins = self.program[index]
        mem = None
        if ins.mem:
            addresses, is_write = ins.mem
            mem = (addresses[0], addresses[-1] - addresses[0] + 4, is_write, 0)
        return self.record(Record(ins.pc, index, ins.taken, mem))

    @staticmethod
    def register_name(reg):
        return f"r{reg}"

    def _predict_and_update(self, pc, taken, undo):
        return self.now.predicted

    def analyze(self, index):
        ins, info = self.program[index], InstrInfo(index)
        info.kind = "jump" if ins.is_jump else "branch" if ins.is_branch else "alu"
        info.srcs, info.dests = tuple((r, "A") for r in ins.srcs), ins.dests
        info.is_load, info.unit, info.compares = ins.is_load, ins.unit, ins.compares
        info.is_branch, info.is_jump = ins.is_branch, ins.is_jump
        info.offset = (ins.wrong_pc or 0) - ins.pc
        return info


def model_config(config):
    """The configuration of the reference as the timing model writes it."""
    caches = {name: {key: value.lower() if isinstance(value, str) else value for key, value in config[name].items()}
              for name in ("l1i", "l1d")}
    return {**default_config(), **config, **caches}


def test_random_programs():
    for seed in range(100):
        rng = random.Random(seed)
        program, config = random_program(rng, rng.choice((5, 20, 60, 120))), random_config(rng)
        expected, model = simulate(program, config), Model(program, model_config(config))
        done = [e for e in model.events if not e["flushed"]]
        assert [e["at"][:5] for e in done] == expected["rows"], (seed, config)
        wrong = [(e["pc"], *(t if t < e["at"][-1] else None for t in e["at"][:3]))
                 for e in model.events if e["flushed"]]
        assert wrong == expected["wrong"], (seed, config)
        assert model.cycles == expected["cycles"]
        assert model.l1i.level.misses == expected["i_misses"]
        assert model.l1d.level.misses + model.l1d.level.write_misses == expected["d_misses"]

        # What each stage shows, in every cycle
        for cycle, stages in expected["occupancy"].items():
            for number, stage in enumerate(STAGES):
                slot, held = model._slot_at(number, cycle), stages[stage]
                if held is None:
                    assert slot is None or slot["bubble"], (seed, cycle, stage)
                else:
                    kind, index = held
                    pc = program[index].pc if kind == "instr" else expected["wrong"][index][0]
                    assert slot["pc"] == pc and not slot["bubble"], (seed, cycle, stage)

        # Every cycle is accounted for once. The flush of the last instruction delays only what would come next
        to_come = done[-1]["penalty"]
        assert model.cycles + to_come == 4 + len(program) + model.stalls + model.flushes + sum(model.waits), seed
        assert model.cycles + to_come == 4 + sum(cycles for _, cycles, _ in model.hot.values()), seed


def test_every_cycle_of_the_diagram():
    for seed in range(60):
        rng = random.Random(seed)
        program, config = random_program(rng, rng.choice((5, 20, 60))), random_config(rng)
        model = Model(program, model_config(config), count=0)
        model.WINDOW = TimingModel.WINDOW
        with pytest.raises(CycleError, match="empty"):
            model.pipeline_view(1)
        present, tokens, answers = {}, [], {}
        looked = {*rng.sample(range(len(program)), 3), len(program) - 1}
        for step in range(len(program)):
            tokens.append(model.execute(step))
            view = model.pipeline_view()
            assert model.pipeline_view(view["cycle"]) == view
            present[view["cycle"]] = view
            if step not in looked:
                continue

            # What the diagram has columns for
            entered = [row[stage] for row in view["trace"] for stage in ("if", "id", "ex", "mem", "wb")]
            first, last = min(e for e in entered if e), max(e for e in entered if e)
            assert model.shown_cycles() == (first, last), (seed, step)
            for outside in (first - 1, last + 1):
                with pytest.raises(CycleError, match=f"cycles {first} to {last}"):
                    model.pipeline_view(outside)
            answers[step] = {cycle: model.pipeline_view(cycle) for cycle in range(first, last + 1)}

            everything = Model(program, model_config(config), count=step + 1)
            everything.TRACE_LEN = model.TRACE_LEN
            reference = simulate(program[:step + 1], config)
            for cycle, answer in answers[step].items():
                where = (seed, step, cycle)
                assert answer["cycle"] == cycle and answer["trace"] == view["trace"], where
                # No fetch that matters has been forgotten, and what came later changes nothing
                assert answer == everything.pipeline_view(cycle), where
                if cycle in present:
                    assert answer == {**present[cycle], "trace": view["trace"]}, where
                for stage, held in reference["occupancy"][cycle].items():
                    slot = answer["stages"][stage]
                    if held is None:
                        assert slot is None or slot["bubble"], (*where, stage)
                    else:
                        kind, index = held
                        pc = program[index].pc if kind == "instr" else reference["wrong"][index][0]
                        assert slot["pc"] == pc and not slot["bubble"], (*where, stage)

        for step in reversed(range(len(program))):
            for cycle, answer in answers.get(step, {}).items():
                assert model.pipeline_view(cycle) == answer, (seed, step, cycle)
            model.undo(tokens[step])
        assert model.shown_cycles() is None


def alu(pc, dests=(), srcs=()):
    return Ins(pc, srcs, dests)


def load(pc, dest, *addresses):
    return Ins(pc, dests=(dest,), is_load=True, mem=(list(addresses or [DATA]), False))


def branch(pc, srcs=(), wrong_pc=None):
    return Ins(pc, srcs, compares=True, is_branch=True, taken=wrong_pc is not None, wrong_pc=wrong_pc)


def _check(name, program, rows, wrong=(), misses=(0, 0), i_penalty=0, d_penalty=0, i_block=16, divide=1, **config):
    """Compare a run with cycles worked out by hand. A cache misses only on the first use of a block here.

    Blocks without a penalty still count as misses, so `misses` is compared only where a penalty is set.
    """
    cache = {"size": 256, "block": 16, "assoc": 4, "replacement": "LRU"}
    result = simulate(program, {
        "forwarding": True, "branch_stage": "ID", "ex_cycles": {"multiply": 1, "divide": divide},
        "l1i": {**cache, "block": i_block, "miss_penalty": i_penalty},
        "l1d": {**cache, "miss_penalty": d_penalty, "write_policy": "Write-Back"}, **config})
    found = (result["i_misses"] if i_penalty else 0, result["d_misses"] if d_penalty else 0)
    assert result["rows"] == rows, f"{name}: rows {result['rows']}"
    assert result["wrong"] == list(wrong), f"{name}: wrong {result['wrong']}"
    assert result["cycles"] == rows[-1][-1], f"{name}: cycles {result['cycles']}"
    assert found == misses, f"{name}: misses {found}"


def test_the_reference_itself():
    # Without stalls instruction i is fetched in cycle i and is in EX in i + 2: a result in MEM is in time.
    _check("forwarding between neighbours", [alu(0, (1,)), alu(4, (2,), (1,))], [(1, 2, 3, 4, 5), (2, 3, 4, 5, 6)])
    # The load is in WB in 5, so its user is in EX in 5 and not in 4.
    _check("load-use, 1 stall", [load(0, 1), alu(4, (2,), (1,))], [(1, 2, 3, 4, 5), (2, 3, 5, 6, 7)])
    # The user reads in ID in 5, the producer's WB. The third instruction waits in IF until ID is free in 6.
    _check("no forwarding, 2 stalls", [alu(0, (1,)), alu(4, (2,), (1,)), alu(8)],
           [(1, 2, 3, 4, 5), (2, 3, 6, 7, 8), (3, 6, 7, 8, 9)], forwarding=False)
    # Register 1 is written again in between, by an ALU instruction: the load no longer matters.
    _check("only the latest writer counts", [load(0, 1), alu(4, (1,)), alu(8, (2,), (1,))],
           [(1, 2, 3, 4, 5), (2, 3, 4, 5, 6), (3, 4, 5, 6, 7)])

    # The branch is in ID in 2, EX in 3, MEM in 4. The right instruction is fetched one cycle later, not in 2.
    squash = [branch(0, wrong_pc=4), alu(64)]
    _check("branch resolved in ID, 1 lost", squash, [(1, 2, 3, 4, 5), (3, 4, 5, 6, 7)], [(4, 2, None, None)])
    _check("branch resolved in EX, 2 lost", squash, [(1, 2, 3, 4, 5), (4, 5, 6, 7, 8)],
           [(4, 2, 3, None), (8, 3, None, None)], branch_stage="EX")
    _check("branch resolved in MEM, 3 lost", squash, [(1, 2, 3, 4, 5), (5, 6, 7, 8, 9)],
           [(4, 2, 3, 4), (8, 3, 4, None), (12, 4, None, None)], branch_stage="MEM")
    # A jump is resolved in ID wherever branches are; one to an address in a register is resolved as they are.
    jump = Ins(0, is_jump=True, taken=True, wrong_pc=4)
    _check("jump, 1 lost", [jump, alu(64)], [(1, 2, 3, 4, 5), (3, 4, 5, 6, 7)], [(4, 2, None, None)],
           branch_stage="MEM")
    _check("jump to a register, 2 lost", [jump._replace(compares=True), alu(64)],
           [(1, 2, 3, 4, 5), (4, 5, 6, 7, 8)], [(4, 2, 3, None), (8, 3, None, None)], branch_stage="EX")
    # Comparing in ID, the branch needs the ALU result in MEM (4) or the load in WB (5) in its last ID cycle.
    _check("branch in ID after its producer, 1 stall", [alu(0, (1,)), branch(4, (1,)), alu(8)],
           [(1, 2, 3, 4, 5), (2, 3, 5, 6, 7), (3, 5, 6, 7, 8)])
    _check("branch in ID after its load, 2 stalls", [load(0, 1), branch(4, (1,)), alu(8)],
           [(1, 2, 3, 4, 5), (2, 3, 6, 7, 8), (3, 6, 7, 8, 9)])

    # EX is taken from 3 to 6. The next instruction waits in ID until 6, the one after it in IF.
    _check("division, 4 cycles", [Ins(0, dests=(1, 2), unit="divide"), alu(4), alu(8)],
           [(1, 2, 3, 7, 8), (2, 3, 7, 8, 9), (3, 7, 8, 9, 10)], divide=4)
    # The miss holds MEM from 4 to 7. The dependent needs the load in WB (8); an independent waits in EX.
    _check("data miss, dependent", [load(0, 1), alu(4, (2,), (1,))],
           [(1, 2, 3, 4, 8), (2, 3, 8, 9, 10)], misses=(0, 1), d_penalty=3)
    _check("data miss, independent", [load(0, 1), alu(4), alu(8, (2,), (1,))],
           [(1, 2, 3, 4, 8), (2, 3, 4, 8, 9), (3, 4, 8, 9, 10)], misses=(0, 1), d_penalty=3)
    # Two blocks miss: MEM from 4 to 10.
    _check("data miss in two blocks", [load(0, 1, DATA + 12, DATA + 16), alu(4)],
           [(1, 2, 3, 4, 11), (2, 3, 4, 11, 12)], misses=(0, 2), d_penalty=3)
    # IF from 1 to 4 for the first block, from 6 to 9 for the second; 4 is in the first.
    _check("instruction misses", [alu(0), alu(4), alu(16)],
           [(1, 5, 6, 7, 8), (5, 6, 7, 8, 9), (6, 10, 11, 12, 13)], misses=(2, 0), i_penalty=3)
    # Blocks of one instruction. The branch is fetched in 1-4 and resolved in EX in 6; the wrong fetch of 4 would
    # last from 5 to 8, but goes. The jump at 64 is fetched in 7-10 and resolved in ID in 11, while 68 misses.
    # Then 4 takes one cycle: the wrong fetch has brought it in.
    _check("wrong fetches that miss", [branch(0, wrong_pc=4), jump._replace(pc=64, wrong_pc=68), alu(4)],
           [(1, 5, 6, 7, 8), (7, 11, 12, 13, 14), (12, 13, 14, 15, 16)],
           [(4, 5, None, None), (68, 11, None, None)], misses=(4, 0), i_penalty=3, i_block=4, branch_stage="EX")
