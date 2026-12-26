# backend/tests/test_session.py
"""The rules for driving one simulator, whatever carries the requests."""
import json
import pathlib
import subprocess
import sys

import pytest

from backend.session import MAX_STEP_COUNT, Session

ROOT = pathlib.Path(__file__).resolve().parents[2]
INFINITE = ".text\nmain: li $t0, 0\nloop: addiu $t0, $t0, 1\n b loop\n"
SHORT = ".text\nmain: li $t0, 3\n li $v0, 10\n syscall\n"
READ = ".text\nmain: li $v0, 5\n syscall\n nop\n"


@pytest.fixture
def session():
    return Session(slice_seconds=0.001)


def ask(session, op, params=None, status=200):
    got, body = session.request(op, params)
    assert got == status, body
    return body


def load(session, source):
    built = ask(session, "assemble", {"assembly": source})
    assert not built["errors"], built["errors"]
    return ask(session, "load", built)


def start(session, **params):
    return ask(session, "run", params)["run"]


def drain(session, run, limit=100_000):
    """Every state a run still hands over."""
    states = []
    while session.is_running(run):
        state = session.advance(run)
        if state is not None:
            states.append(state)
        limit -= 1
        assert limit, "the run does not end"
    return states


def slices(session, run, count=3):
    for _ in range(count):
        session.advance(run)


# --- Runs ---

def test_a_run_hands_over_one_last_state(session):
    load(session, SHORT)
    run = start(session)
    states = drain(session, run)
    assert [s["state"] for s in states] == ["finished"] and states[0]["run"] == run
    assert session.advance(run) is None and not session.is_running(run)


def test_a_long_run_reports_on_the_way_and_stops_at_its_limit(session):
    load(session, INFINITE)
    states = drain(session, start(session, steps=30_000))
    assert {s["state"] for s in states[:-1]} == {"running"}
    assert states[-1]["state"] == "paused" and states[-1]["steps"] == 30_000
    assert "Maximum simulation steps" in states[-1]["error"]


def test_pause_settles_at_once_and_the_run_still_hands_over_its_last_state(session):
    load(session, INFINITE)
    run = start(session)
    slices(session, run)
    paused = ask(session, "pause")
    assert paused["state"] == "paused" and paused["steps"] > 0 and paused["run"] == run
    assert drain(session, run) == [paused]
    assert ask(session, "state")["steps"] == paused["steps"]


def test_pause_before_the_first_slice(session):
    load(session, INFINITE)
    run = start(session)
    assert ask(session, "pause")["steps"] == 0
    assert [s["state"] for s in drain(session, run)] == ["paused"]


@pytest.mark.parametrize("op", ["load", "reset"])
def test_load_and_reset_end_the_run_in_progress(session, op):
    built = ask(session, "assemble", {"assembly": INFINITE})
    ask(session, "load", built)
    first = start(session)
    slices(session, first)
    after = ask(session, op, built)
    assert after["state"] == {"load": "loaded", "reset": "idle"}[op] and after["steps"] == 0
    assert drain(session, first) == [after]


def test_a_run_that_was_replaced_cannot_step_the_new_program(session):
    load(session, INFINITE)
    first = start(session)
    slices(session, first)
    loaded = load(session, INFINITE)
    second = start(session)
    assert second != first
    # The loop driving the first run wakes up late: it gets that run's end, then nothing
    assert drain(session, first) == [loaded]
    assert session.simulator.steps_executed == 0
    slices(session, second)
    steps = session.simulator.steps_executed
    assert steps > 0 and session.advance(first) is None and session.simulator.steps_executed == steps
    assert ask(session, "pause")["state"] == "paused"


@pytest.mark.parametrize("program, message", [
    ({"machine_code": []}, "Missing 'machine_code' or 'data_segment' in request."),
    ({"machine_code": [{"hex": "0x0"}, {"hex": "0x123456789"}], "data_segment": ""},
     "Word 2 of the machine code is not a 32-bit hex number: '0x123456789'"),
])
def test_a_refused_load_leaves_the_program_and_its_run_alone(session, program, message):
    load(session, INFINITE)
    run = start(session)
    slices(session, run)
    before = ask(session, "state")
    assert ask(session, "load", program, status=400) == {"error": message}
    assert ask(session, "state") == before
    assert session.is_running(run) and before["state"] == "running"


FILES = "'files' must be a list of objects with the texts 'filename' and 'content'."
WORDS = "'machine_code' must be a list of objects with the text 'hex', as assembling a program gives."


@pytest.mark.parametrize("op, params, message", [
    ("assemble", {"assembly": 5}, "'assembly' must be text."),
    ("assemble", {"assembly": None}, "'assembly' must be text."),
    ("assemble", {"files": {}}, FILES), ("assemble", {"files": ["nop"]}, FILES),
    ("assemble", {"files": [{"filename": "a.s", "content": 5}]}, FILES),
    ("assemble", {"files": [{"content": "nop"}]}, FILES),
    ("load", {"machine_code": ["0x24020005"], "data_segment": ""}, WORDS),
    ("load", {"machine_code": 5, "data_segment": ""}, WORDS),
    ("load", {"machine_code": [{"hex": 5}], "data_segment": ""}, WORDS),
    ("load", {"machine_code": [], "data_segment": 5}, "'data_segment' must be a string of hex bytes."),
    ("load", {"machine_code": [], "data_segment": "", "entry_point": "main"}, "'entry_point' must be an address as a number, or null."),
    *[(op, params, "The request must be a JSON object.") for params in (5, "x", [1], True)
      for op in ("assemble", "disassemble", "load", "step", "run", "input", "config", "breakpoints")],
])
def test_requests_that_make_no_sense_are_refused(session, op, params, message):
    load(session, INFINITE)
    before = ask(session, "state")
    body = ask(session, op, params, status=400)
    assert body == ({"errors": [{"message": message}]} if op in ("assemble", "disassemble") else {"error": message})
    assert ask(session, "state") == before


def test_an_error_inside_a_run_is_its_last_state(session, monkeypatch):
    load(session, INFINITE)
    run = start(session)

    def broken():
        raise RuntimeError("out of order")

    monkeypatch.setattr(session.simulator, "retire_next", broken)
    states = drain(session, run)
    assert [s["state"] for s in states] == ["error"] and "out of order" in states[0]["error"]


def test_a_run_that_cannot_go_on_ends_in_an_error(session):
    load(session, INFINITE)
    run = start(session)
    slices(session, run)
    session.fail_run(run, OSError("nobody listens"))
    assert ask(session, "state")["state"] == "error"
    states = drain(session, run)
    assert [s["state"] for s in states] == ["error"] and "nobody listens" in states[0]["error"]
    load(session, SHORT)
    session.fail_run(run, OSError("again"))                     # over already: nothing changes
    assert ask(session, "state")["state"] == "loaded" and not session.is_running(run)


def test_a_run_waits_for_input_and_a_new_one_continues(session):
    load(session, READ)
    first = start(session)
    assert drain(session, first)[-1]["state"] == "input_wait"
    assert ask(session, "input", {"input_data": "7"})["registers"][2] == 7
    second = start(session)
    last = drain(session, second)[-1]
    assert last["state"] == "finished" and last["run"] == second != first


def test_run_ids_differ_between_sessions():
    ids = set()
    for _ in range(2):
        session = Session()
        load(session, SHORT)
        ids.add(start(session))
    assert len(ids) == 2


def test_requests_a_running_program_refuses(session):
    load(session, INFINITE)
    run = start(session)
    for op, status in (("step", 400), ("step_back", 400), ("run", 400), ("input", 400), ("config", 409)):
        ask(session, op, {"input_data": "1"} if op == "input" else {}, status=status)
    ask(session, "breakpoints", {"breakpoints": ["0x00400004"]})
    assert drain(session, run)[-1]["pc"] == 0x00400004          # set during the run, and it stops there


# --- Steps ---

def test_step_takes_a_count(session):
    load(session, INFINITE)
    assert ask(session, "step", {"count": 40})["steps"] == 40
    assert ask(session, "step")["steps"] == 41
    load(session, READ)
    assert ask(session, "step", {"count": MAX_STEP_COUNT})["state"] == "input_wait"


@pytest.mark.parametrize("count", [0, -1, MAX_STEP_COUNT + 1, "2", 1.5, True, None])
def test_step_refuses_a_bad_count(session, count):
    load(session, INFINITE)
    assert "count" in ask(session, "step", {"count": count}, status=400)["error"]
    assert ask(session, "state")["steps"] == 0


# --- Shapes ---

def test_every_state_names_the_latest_run(session):
    assert load(session, INFINITE)["run"] is None
    run = start(session)
    assert ask(session, "state")["run"] == run
    for op in ("pause", "step", "step_back", "state", "config", "reset"):
        assert ask(session, op, {})["run"] == run


def test_memory_takes_integers_and_text(session):
    load(session, ".data\nw: .word 5, 6\n.text\nmain: nop\n")
    window = {"base": 0x10010000, "words": [5, 6]}
    assert ask(session, "memory", {"addr": 0x10010000, "words": 2}) == window
    assert ask(session, "memory", {"addr": "0x10010000", "words": "2"}) == window
    assert len(ask(session, "memory", {"addr": 0})["words"]) == 64


def test_the_pipeline_in_another_cycle(session):
    load(session, INFINITE)
    assert "empty" in ask(session, "pipeline", {"cycle": 1}, status=400)["error"]
    state = ask(session, "step", {"count": 4})
    now, trace = state["pipeline"]["cycle"], state["pipeline"]["trace"]
    assert ask(session, "pipeline", {"cycle": now}) == ask(session, "pipeline", {"cycle": f" {now} "}) == state["pipeline"]
    before = ask(session, "pipeline", {"cycle": 2})
    assert (before["cycle"], before["trace"]) == (2, trace)
    assert [s and s["pc"] for s in before["stages"].values()] == [0x00400004, 0x00400000, None, None, None]
    assert ask(session, "pipeline", {"cycle": trace[-1]["wb"]})["stages"]["WB"]["pc"] == trace[-1]["pc"]
    for cycle in (0, trace[-1]["wb"] + 1):
        assert f"which shows cycles 1 to {trace[-1]['wb']}" in ask(session, "pipeline", {"cycle": cycle}, status=400)["error"]
    for params in ({}, {"cycle": "two"}, {"cycle": 2.0}, {"cycle": True}, {"cycle": None}):
        assert ask(session, "pipeline", params, status=400)["error"].startswith("Invalid 'cycle'")
    assert ask(session, "state") == state


def test_the_pipeline_can_be_looked_at_whenever_no_run_moves_it(session):
    load(session, INFINITE)
    run = start(session)
    slices(session, run)
    assert "Pause" in ask(session, "pipeline", {"cycle": 1}, status=409)["error"]
    assert ask(session, "pause")["state"] == "paused"
    assert drain(session, run)[-1]["state"] == "paused"
    for source, state in ((READ, "input_wait"), (SHORT, "finished"), (".text\nmain: lw $t0, 1($zero)\n", "error")):
        load(session, source)
        stopped = ask(session, "step", {"count": 10})
        assert stopped["state"] == state
        assert ask(session, "pipeline", {"cycle": stopped["pipeline"]["cycle"]}) == stopped["pipeline"]


def test_json_text_in_and_out(session):
    built = json.loads(session.request_json("assemble", json.dumps({"assembly": SHORT})))
    assert built["status"] == 200 and len(built["body"]["machine_code"]) == 3
    loaded = json.loads(session.request_json("load", json.dumps(built["body"])))
    assert loaded["status"] == 200 and set(loaded["body"]["memory_view"]) and loaded["body"]["state"] == "loaded"
    assert json.loads(session.request_json("run", "null"))["status"] == 200
    texts = []
    while session.is_running(session.run):
        texts.append(session.advance_json(session.run))
    assert json.loads(texts[-1])["state"] == "finished"
    assert json.loads(session.request_json("step", "{}"))["status"] == 400


def test_an_unknown_request_is_the_callers_mistake(session):
    with pytest.raises(KeyError):
        session.request("explode")


def test_the_session_needs_only_the_standard_library():
    # -S leaves out site-packages, -I the environment and the current directory
    code = f"import sys; sys.path.insert(0, {str(ROOT)!r}); import backend.session as s; s.Session(); print('ok')"
    done = subprocess.run([sys.executable, "-I", "-S", "-c", code], capture_output=True, text=True)
    assert done.stdout.strip() == "ok", done.stderr
