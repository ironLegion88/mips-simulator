"""The options that make a stage take longer: cache misses, slow units, the stage that resolves branches; and how a
cache chooses the block to replace. The expected cycles were worked out by hand."""
import pytest

from backend.tests.test_extended import TEXT_START, UNDO_PROG, build

# Every fetch hits in this instruction cache but the first
ONE_BLOCK = {"l1i": {"size": 1024, "block": 1024, "assoc": 1}}


def run(source, config):
    return build(source, {**ONE_BLOCK, **config}).run()


def rows(state, flushed=False):
    """The stages of each instruction in the pipeline diagram: when it entered IF, ID, EX, MEM and WB."""
    return [tuple(t[s] for s in ("if", "id", "ex", "mem", "wb")) for t in state["pipeline"]["trace"]
            if t["flushed"] == flushed]


def accounted(state):
    """The cycles that the statistics explain."""
    stats = state["stats"]
    return 4 + stats["instructions"] + stats["stalls"] + stats["flushes"] + sum(stats.get("waits", {}).values())


# --------------------------------------------------------------------------- slow units

def test_a_division_holds_ex_and_what_is_behind_it():
    state = run("""
        div $t0, $t1
        addi $t2, $zero, 1
        addi $t3, $zero, 2
    """, {"ex_cycles": {"divide": 4}})
    #                        IF ID EX MEM WB
    assert rows(state) == [(1, 2, 3, 7, 8),         # EX from 3 to 6
                           (2, 3, 7, 8, 9),         # waits in ID
                           (3, 7, 8, 9, 10)]        # waits in IF
    assert state["stats"]["waits"] == {"fetch": 0, "data": 0, "execute": 3}
    assert state["stats"]["stalls"] == 0 and state["stats"]["cycles"] == 10 == accounted(state)


@pytest.mark.parametrize("instruction, cycles", [
    ("mult $t0, $t1", 5), ("multu $t0, $t1", 5), ("mul $t2, $t0, $t1", 5), ("div $t0, $t1", 9), ("divu $t0, $t1", 9),
    ("mflo $t0", 1), ("mthi $t0", 1), ("add $t0, $t0, $t0", 1), ("mul.d $f0, $f2, $f4", 1), ("div.s $f0, $f2, $f4", 1)])
def test_which_instructions_are_slow(instruction, cycles):
    state = run(instruction, {"ex_cycles": {"multiply": 5, "divide": 9}})
    assert state["stats"]["cycles"] == 4 + cycles
    assert state["stats"]["waits"]["execute"] == cycles - 1


def test_the_result_of_a_multiplication():
    source = "mult $t0, $t1\nmflo $t2"
    # Forwarded from EX/MEM, so nothing but the unit itself costs cycles
    state = run(source, {"ex_cycles": {"multiply": 3}})
    assert rows(state) == [(1, 2, 3, 6, 7), (2, 3, 6, 7, 8)]
    assert state["stats"]["stalls"] == 0
    # Read in ID in the cycle in which mult is in WB: 2 more, as after any instruction
    state = run(source, {"ex_cycles": {"multiply": 3}, "forwarding": False})
    assert rows(state) == [(1, 2, 3, 6, 7), (2, 3, 8, 9, 10)]
    assert state["stats"]["stalls"] == 2 and state["stats"]["waits"]["execute"] == 2


def test_what_the_stages_show_during_a_division():
    sim = build("div $t0, $t1\naddi $t2, $zero, 1\naddi $t3, $zero, 2\nnop\nnop",
                {**ONE_BLOCK, "ex_cycles": {"divide": 4}})
    for _ in range(4):
        state = sim.step()
    pipe = state["pipeline"]        # nop is fetched in cycle 7, when the division is in MEM
    assert pipe["cycle"] == 7 and pipe["stages"]["MEM"]["pc"] == TEXT_START
    assert pipe["stages"]["WB"] == {"pc": TEXT_START, "word": 0, "bubble": True, "reason": "busy"}
    for _ in range(2):
        sim.step_backward()
    state = sim.step_backward()
    assert state["pipeline"]["cycle"] == 1 and state["stats"]["waits"] == {"fetch": 0, "data": 0, "execute": 3}


# --------------------------------------------------------------------------- cache misses

def test_a_data_miss_holds_mem():
    state = run("""
        lw $t0, -4($sp)
        add $t1, $t0, $t0
        lw $t2, -4($sp)
    """, {"l1d": {"miss_penalty": 10}})
    assert rows(state) == [(1, 2, 3, 4, 15),        # MEM from 4 to 14
                           (2, 3, 15, 16, 17),      # needs the loaded word, which is there in WB
                           (3, 15, 16, 17, 18)]     # hits
    stats = state["stats"]
    # Of the cycles in which add waits, only the last one is due to the load-use hazard
    assert stats["waits"] == {"fetch": 0, "data": 10, "execute": 0} and stats["stalls"] == 1
    assert stats["cycles"] == 18 == accounted(state)
    assert {h["pc"]: h["cycles"] for h in stats["hot"]} == {TEXT_START: 11, TEXT_START + 4: 2, TEXT_START + 8: 1}


def test_an_access_of_two_blocks_can_miss_twice():
    state = run("""
        .data
        .word 0, 0, 0
        .align 3
        x: .double 1.5
        .text
        ldc1 $f0, x
    """, {"l1d": {"block": 4, "miss_penalty": 7}})
    assert state["stats"]["waits"]["data"] == 14


def test_a_fetch_that_misses_holds_if():
    source = "nop\n" * 6
    state = build(source, {"l1i": {"block": 16, "miss_penalty": 5}}).run()
    # A block holds 4 instructions: the first and the fifth miss
    assert rows(state) == [(1, 7, 8, 9, 10), (7, 8, 9, 10, 11), (8, 9, 10, 11, 12), (9, 10, 11, 12, 13),
                           (10, 16, 17, 18, 19), (16, 17, 18, 19, 20)]
    assert state["stats"]["waits"] == {"fetch": 10, "data": 0, "execute": 0}
    assert accounted(state) == 20


def test_cycles_lost_twice_count_once():
    # The fetch of the third instruction misses while the first divides: the pipeline waits for the division anyway
    source = "div $t0, $t1\nnop\nnop"
    config = {"l1i": {"block": 4, "miss_penalty": 3}, "ex_cycles": {"divide": 9}}
    state = build(source, config).run()
    assert rows(state) == [(1, 5, 6, 15, 16), (5, 9, 15, 16, 17), (9, 15, 16, 17, 18)]
    assert state["stats"]["waits"] == {"fetch": 3, "data": 0, "execute": 8}
    assert accounted(state) == 18


def test_no_waits_are_reported_where_nothing_waits():
    assert "waits" not in build("nop").run()["stats"]
    assert "waits" in build("nop", {"l1d": {"miss_penalty": 1}}).run()["stats"]


# --------------------------------------------------------------------------- one cycle of the pipeline diagram

def test_a_cycle_between_two_steps():
    sim = build("""
        lw $t0, -4($sp)
        add $t1, $t0, $t0
        bne $t1, $zero, away
        nop
        away: nop
    """, ONE_BLOCK)
    for _ in range(3):
        state = sim.step()

    def look(cycle):
        view = sim.read_pipeline(cycle)
        held = [(s["reason"] if s["bubble"] else (s["pc"] - TEXT_START) // 4) if s else None for s in view["stages"].values()]
        return held, view["hazard"]["text"], [(f["from"], f["to"]) for f in view["forwarding"]]

    #                 IF ID EX MEM WB
    # lw               1  2  3  4  5
    # add              2  3  5  6  7
    # bne              3  5  7  8  9, resolved in ID in cycle 6
    # nop              5  7  8  9 10
    assert state["pipeline"]["cycle"] == 3
    assert look(2) == ([1, 0, None, None, None], None, [])
    assert look(3) == ([2, 1, 0, None, None], "add needs $t0 from lw at 0x00400000; stalls 1 cycle", [])
    assert look(4) == ([2, 1, "stall", 0, None], None, [])
    assert look(5) == ([None, 2, 1, "stall", 0],
                       "bne needs $t1 from add at 0x00400004 (branch compares in ID); stalls 1 cycle",
                       [("MEM/WB", "A"), ("MEM/WB", "B")])
    assert look(6)[0] == [None, 2, "stall", 1, "stall"] and look(6)[2] == [("EX/MEM", "A")]
    assert look(9) == ([None, None, None, None, 2], None, [])
    assert sim.get_state() == state         # looking changes nothing
    sim.step()
    assert look(5)[0] == [3, 2, 1, "stall", 0]      # fetched since


def test_a_note_does_not_repeat_what_its_kind_says():
    source = "lw $t0, -4($sp)\nadd $t1, $t0, $t0\nbeq $zero, $zero, there\nnop\nthere: nop"
    for config, stalls in (({}, "stalls 1 cycle"), ({"forwarding": False}, "(forwarding off); stalls 2 cycles")):
        sim = build(source, {**ONE_BLOCK, **config})
        end = sim.run()["pipeline"]["trace"][-1]["wb"]
        notes = {h["kind"]: h["text"] for h in (sim.read_pipeline(cycle)["hazard"] for cycle in range(1, end + 1))}
        assert notes["load-use"] == f"add needs $t0 from lw at 0x00400000{'; ' if not config else ' '}{stalls}"
        assert notes["mispredict"] == "beq at 0x00400008 was predicted not taken; fetch at 0x0040000c squashed (1 cycle)"


# --------------------------------------------------------------------------- the stage that resolves branches

TAKEN = """
    beq $zero, $zero, there
    addi $t0, $zero, 1
    addi $t0, $zero, 2
    addi $t0, $zero, 3
there:
    addi $t0, $zero, 4
"""


@pytest.mark.parametrize("stage, lost, wrong", [
    ("ID", 1, [(2, None, None, None, None)]),
    ("EX", 2, [(2, 3, None, None, None), (3, None, None, None, None)]),
    ("MEM", 3, [(2, 3, 4, None, None), (3, 4, None, None, None), (4, None, None, None, None)])])
def test_a_later_stage_costs_more_and_fetches_more(stage, lost, wrong):
    state = run(TAKEN, {"branch_stage": stage})
    assert rows(state) == [(1, 2, 3, 4, 5), (2 + lost, 3 + lost, 4 + lost, 5 + lost, 6 + lost)]
    assert rows(state, flushed=True) == wrong
    assert state["stats"]["flushes"] == lost and state["stats"]["mispredicts"] == 1
    assert state["cache"]["l1i"]["stats"]["accesses"] == 2 + lost
    assert accounted(state) == state["stats"]["cycles"] == 6 + lost


@pytest.mark.parametrize("stage", ["EX", "MEM"])
def test_a_branch_that_was_predicted_right_costs_nothing(stage):
    state = run(TAKEN, {"branch_stage": stage, "predictor": "taken"})
    assert rows(state) == [(1, 2, 3, 4, 5), (2, 3, 4, 5, 6)] and state["stats"]["flushes"] == 0


def test_only_jumps_to_a_register_wait_for_the_stage():
    config = {"branch_stage": "MEM"}
    assert run("j there\nnop\nthere: nop", config)["stats"]["flushes"] == 1
    assert run("jal there\nnop\nthere: nop", config)["stats"]["flushes"] == 1
    source = "la $t0, there\nnop\nnop\njr $t0\nnop\nthere: nop"
    assert run(source, config)["stats"]["flushes"] == 3
    assert run(source, {})["stats"]["flushes"] == 1


def test_a_branch_in_ex_needs_its_operands_as_late_as_others():
    source = "addi $t0, $zero, 0\nbne $t0, $zero, there\nthere: nop"
    assert run(source, {})["stats"]["stalls"] == 1
    state = run(source, {"branch_stage": "EX"})
    assert state["stats"]["stalls"] == 0
    source = "lw $t0, -4($sp)\n" + source.partition("\n")[2]
    assert run(source, {})["stats"]["stalls"] == 2
    assert run(source, {"branch_stage": "EX"})["stats"]["stalls"] == 1


def test_a_squashed_fetch_that_misses_holds_nothing_up():
    config = {"l1i": {"block": 4, "miss_penalty": 6}, "branch_stage": "MEM"}
    state = build("beq $zero, $zero, there\nnop\nthere: nop", config).run()
    # The wrong fetch behind beq misses too, and is squashed before it gets out of IF, so there is no second one
    assert rows(state) == [(1, 8, 9, 10, 11), (11, 18, 19, 20, 21)]
    assert rows(state, flushed=True) == [(8, None, None, None, None)]
    assert state["cache"]["l1i"]["stats"]["misses"] == 3
    assert state["stats"]["flushes"] == 3 and state["stats"]["waits"]["fetch"] == 12
    assert accounted(state) == 21


# --------------------------------------------------------------------------- replacement

def reads(addresses, **cache):
    """Loads from these blocks through a data cache that is one set of 4 ways: which hit, and the ways after it."""
    source = "\n".join(f"lw $t0, {-0x1000 + 0x10 * a}($sp)" for a in addresses)
    cache = build(source, {"l1d": {"size": 64, "block": 16, "assoc": 4, **cache}}).run()["cache"]["l1d"]
    return "".join("h" if hit else "." for hit in cache["recent"]), cache["sets"][0]["ways"]


def test_lru_and_fifo_choose_differently():
    # Block 0 was used last, but came in first
    order = [0, 1, 2, 3, 0, 4, 0, 1]
    assert reads(order)[0] == "....h.h."
    hits, ways = reads(order, replacement="fifo")
    assert hits == "....h..."
    # Block 3 has been there longest, so it has the highest rank and goes next
    first = min(w["tag"] for w in ways)
    assert {w["tag"] - first: w["lru"] for w in ways} == {3: 3, 4: 2, 0: 1, 1: 0}


def test_random_replacement_repeats_itself():
    order = [n % 7 for n in range(60)]
    hits, ways = reads(order, replacement="random")
    assert (hits, ways) == reads(order, replacement="random")
    # Going round 7 blocks, a cache for 4 never hits with lru
    assert "h" not in reads(order)[0] and hits.count("h") > 10


def test_each_row_says_how_long_it_waits_by_itself():
    def waits(state):
        return [(t.get("fetch_wait"), t.get("busy")) for t in state["pipeline"]["trace"]]

    source = "div $t0, $t1\nnop\nnop"
    config = {"l1i": {"block": 8, "miss_penalty": 3}, "ex_cycles": {"divide": 9}}
    # The first and the third fetch miss. The third is held in IF for longer, by the division
    state = build(source, config).run()
    assert rows(state)[2][:2] == (6, 15) and waits(state) == [(3, 8), (None, None), (3, None)]
    # Where nothing costs cycles the rows have neither field
    assert waits(run(source, {})) == [(None, None)] * 3


# --------------------------------------------------------------------------- undo and replay

SLOW = {"branch_stage": "MEM", "ex_cycles": {"multiply": 6, "divide": 20}, "predictor": "2bit",
        "l1d": {"size": 32, "block": 8, "assoc": 2, "replacement": "random", "miss_penalty": 12},
        "l1i": {"size": 32, "block": 8, "assoc": 2, "replacement": "fifo", "miss_penalty": 9}}


@pytest.mark.parametrize("config", [SLOW, {**SLOW, "branch_stage": "EX", "forwarding": False}])
def test_step_back_and_a_change_of_options(config):
    sim = build(UNDO_PROG, config)
    states = [sim.get_state()]
    while sim.state not in ("finished", "error"):
        states.append(sim.step())
    assert sim.state == "finished" and accounted(states[-1]) == states[-1]["stats"]["cycles"]
    assert all(states[-1]["stats"]["waits"].values())
    for expected in reversed(states[:-1]):
        assert sim.step_backward() == expected
    for expected in states[1:]:
        assert sim.step() == expected
    # The same run, timed with these options only afterwards
    late = build(UNDO_PROG)
    late.run()
    late.apply_config(config)
    assert late.timing.view() == sim.timing.view()


def test_a_run_that_cannot_be_timed_again_says_that_its_options_are_pending(monkeypatch):
    monkeypatch.setattr("backend.isa.mips32.machine.MAX_RETAINED_TRACE", 3)
    sim = build(UNDO_PROG)
    sim.step(3)
    assert sim.apply_config({"ex_cycles": {"divide": 2}})["replayed"] and "config_pending" not in sim.get_state()
    sim.step()
    before = sim.timing.view()
    assert sim.apply_config({"ex_cycles": {"divide": 9}})["pending"]
    state = sim.get_state()
    assert state["config_pending"] is True and state["config"]["ex_cycles"]["divide"] == 9
    assert sim.timing.view() == before
    sim.reset()
    assert "config_pending" not in sim.get_state()
