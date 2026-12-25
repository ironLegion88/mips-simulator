"""The timing model run from a saved trace gives what it gave during the run."""
import json

import pytest

from backend import tracer
from backend.tests.test_mars_programs import PROGRAMS, _text
from backend.tests.test_tracer import DATA
from backend.timing_model import replay
from backend.trace import TraceError, compact

CONFIGS = [
    {},
    {"forwarding": False, "predictor": "2bit"},
    {"predictor": "taken", "l1d": {"size": 64, "block": 8, "assoc": 1, "write_policy": "write-through"},
     "l1i": {"size": 64, "block": 4, "assoc": 2}},
]


def same_after_replay(sim, lines, patch):
    """Applies patch on top of the configuration so far, and compares the two models under it."""
    sim.apply_config(patch)
    offline, live = replay(lines, sim.config).view(), sim.timing.view()
    assert json.dumps(offline) == json.dumps(live)
    return offline


@pytest.mark.parametrize("program", sorted(PROGRAMS.glob("*.asm")), ids=lambda p: p.stem)
def test_a_replayed_program_has_the_same_timing(program):
    given = program.with_suffix(".in")
    sim = tracer.load(_text(program))
    lines = list(tracer.run(sim, _text(given).splitlines() if given.exists() else [], limit=5000))
    for patch in CONFIGS:
        assert same_after_replay(sim, lines, patch)["stats"]["instructions"] == len(lines) - 2


def test_exceptions_doubles_and_a_failed_fetch():
    handler = "mfc0 $k0, $14\naddiu $k0, $k0, 4\nmtc0 $k0, $14\neret"
    source = f"""#! text_base: 0x80000000
.text
main:   lui   $t0, {DATA >> 16}
        ldc1  $f2, 8($t0)
        sdc1  $f2, 16($t0)
        lw    $t1, 1($t0)
        addiu $t1, $t1, 1
        jr    $t0
""" + "nop\n" * 90 + handler
    sim = tracer.load(source)
    lines = list(tracer.run(sim))
    assert sim.state == "error" and "insn" not in json.loads(lines[-2])
    for patch in CONFIGS:
        assert same_after_replay(sim, lines, patch)["stats"]["instructions"] == len(lines) - 3


def test_a_shortened_trace_cannot_be_replayed():
    lines = list(tracer.run(tracer.load(".text\nmain: b main"), limit=20))
    with pytest.raises(TraceError, match="shortened"):
        replay(compact(lines, keep=10))
