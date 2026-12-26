#!/usr/bin/env python3
"""Sends a Session (backend/session.py) every kind of request, good and bad, and prints each answer.

    python tools/session_script.py > answers.jsonl

There is one line of JSON per answer. The lines depend on nothing but the simulator, so another Python
must print the same ones: frontend/scripts/check-core.mjs compares CPython's with those of the Python
that runs in a browser. What depends on the clock (how many states a run reports, where a pause lands)
is reduced to what always holds. Long answers are given as a hash and where the machine is.
"""
import hashlib
import json
import logging
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.session import Session  # noqa: E402
from tools import traces  # noqa: E402

WALKED = ("count", "files", "exceptions_handled", "float_convert")     # besides every program that reads input
WALK_LIMIT = 150
INPUTS = {"int": "5", "float": "2.5", "double": "3.25", "string": "hello world", "char": "x"}

COUNT = """.data
w: .word 7, 8
.text
main: la $t1, w
 li $t0, 20
next: sw $t0, 0($t1)
 addiu $t0, $t0, -1
 bnez $t0, next
 li $v0, 17
 li $a0, 3
 syscall
"""
READ = ".text\nmain: li $v0, 5\n syscall\n move $a0, $v0\n li $v0, 1\n syscall\n li $v0, 10\n syscall\n"
LOOP = ".text\nmain: li $t0, 0\nloop: addiu $t0, $t0, 1\n b loop\n"
TRAP = ".text\nmain: li $t0, 1\n lw $t1, 0($t0)\n"


class Script:
    def __init__(self):
        self.session = Session()
        self.lines = []

    def note(self, name, value):
        self.lines.append(json.dumps([name, value], sort_keys=True))

    def ask(self, name, op, params=None, brief=False):
        """Sends one request, notes the answer and returns its body."""
        answer = json.loads(self.session.request_json(op, json.dumps(params)))
        status, body = answer["status"], answer["body"]
        shown = self.comparable(body)
        if brief:
            shown = [self.digest(shown)] + [body.get(k) for k in ("state", "pc", "steps") if k in body]
        self.note(name, [status, shown])
        return body

    @staticmethod
    def comparable(body):
        """A body without run ids, which never repeat, and without what Python itself says about an error:
        its wording changes from one version to the next."""
        shown = {k: v for k, v in body.items() if k != "run"}
        text = json.dumps(shown, sort_keys=True)
        return json.loads(re.sub(r'(Internal server error [a-z ]+|Invalid data segment hex format during load): (?:[^"\\]|\\.)*', r"\1", text))

    @staticmethod
    def digest(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:16]

    def load(self, name, source):
        program = self.ask(f"{name}: assemble", "assemble", {"assembly": source}, brief=True)
        self.ask(f"{name}: disassemble", "disassemble", {"machine_code": [w["hex"] for w in program["machine_code"]]}, brief=True)
        return self.ask(f"{name}: load", "load", {k: program[k] for k in ("machine_code", "data_segment", "entry_point")})

    def walk(self, name, source, lines):
        """Steps a program to its end, or WALK_LIMIT steps, and then all the way back."""
        state, lines, steps = self.load(name, source), list(lines), 0
        while state["state"] in ("loaded", "paused", "input_wait") and steps < WALK_LIMIT:
            if state["state"] == "input_wait":
                line = lines.pop(0) if lines else INPUTS[state["input_kind"]]
                state = self.ask(f"{name}: input at {state['steps']}", "input", {"input_data": line}, brief=True)
            else:
                state = self.ask(f"{name}: step from {state['steps']}", "step", brief=True)
                steps += 1
        self.note(f"{name}: end", self.comparable(state))
        while state["history_depth"]:
            state = self.ask(f"{name}: back from {state['steps']}", "step_back", brief=True)

    def run(self, name, params=None, ended_by=None):
        """Runs the program until it ends or, after a few slices, a request (op, params) ends it."""
        run = self.ask(f"{name}: run", "run", params)["run"]
        states, slices = [], 0
        while self.session.is_running(run):
            text = self.session.advance_json(run)
            states += [json.loads(text)] if text else []
            slices += 1
            if ended_by and slices == 5:
                body = self.session.request(*ended_by)[1]
                self.note(f"{name}: {ended_by[0]}", [body["state"], body["error"], sorted(body)])
        self.note(f"{name}: all but the last state", sorted({s["state"] for s in states[:-1]} - {"running"}))
        last = states[-1]
        self.note(f"{name}: last state", [last["state"], last["error"]] if ended_by else self.comparable(last))

    def everything(self):
        ask = self.ask
        ask("config", "get_config")
        ask("idle: state", "state")
        for op in ("step", "step_back", "run", "pause", "input", "reset"):
            ask(f"idle: {op}", op)
        ask("idle: a cycle", "pipeline", {"cycle": 1})
        for op in ("assemble", "disassemble", "load", "input", "config", "breakpoints", "memory", "pipeline"):
            for params in ({}, {"nothing": 1}) + (([1],) if op != "memory" else ()):
                ask(f"{op}: {json.dumps(params)}", op, params)
        ask("assemble: a number", "assemble", {"assembly": 5})
        ask("assemble: errors", "assemble", {"assembly": "main: nosuch $t0\n li $t0\n .word 1\nmain: add $1, $2\n"})
        ask("assemble: files", "assemble", {"files": [{"filename": "a.s", "content": ".text\nmain: jal f\n"},
                                                      {"filename": "b.s", "content": ".text\nf: jr $ra\n"}]})
        ask("disassemble: words", "disassemble", {"machine_code": ["0x24020005", "8d090004", "0xffffffff", "zz", ""]})
        ask("load: bad hex", "load", {"machine_code": [{"hex": "0xzz"}], "data_segment": ""})
        ask("load: bad data", "load", {"machine_code": [{"hex": "0x0"}], "data_segment": "abc"})
        ask("load: a bad entry", "load", {"machine_code": [{"hex": "0x0"}], "data_segment": "", "entry_point": 8})

        for name, path in traces.programs().items():
            given = path.with_suffix(".in")
            if given.exists() or name in WALKED:
                self.walk(name, traces.text(path), traces.text(given).splitlines() if given.exists() else [])
        self.walk("trap", TRAP, [])
        ask("trap: step after the error", "step")

        self.load("read", READ)
        self.run("read: until it reads")
        for op in ("step", "run"):
            ask(f"read: {op} while waiting", op)
        for line in ("abc", "", "99999999999", " 42 "):
            ask(f"read: {line!r}", "input", {"input_data": line})
        self.run("read: to its end")

        self.load("count", COUNT)
        ask("count: seven steps", "step", {"count": 7})
        for count in (0, -1, 5001, "3", True, 2.0):
            ask(f"count: {count!r} steps", "step", {"count": count})
        for cycle in (*range(16), "9", " 9 ", "nine", 9.0, True, None, -1):
            ask(f"count: cycle {cycle!r}", "pipeline", {"cycle": cycle})
        self.run("count: five more", {"steps": 5})
        self.run("count: to its end", {"steps": "many"})
        shown = ask("count: at its end", "state")["pipeline"]["trace"]
        for cycle in range(shown[0]["if"] - 1, shown[-1]["wb"] + 2):
            ask(f"count: cycle {cycle} at its end", "pipeline", {"cycle": cycle}, brief=True)
        self.load("break", COUNT)
        ask("break: set", "breakpoints", {"breakpoints": [0x00400010, "0x00400014"], "watchpoints": []})
        for i in range(3):
            self.run(f"break: stop {i}")
        ask("break: a bad address", "breakpoints", {"breakpoints": ["here"]})
        ask("break: watch", "breakpoints", {"breakpoints": [], "watchpoints": [0x10010000]})
        self.run("break: a watched store")
        ask("break: clear", "breakpoints", {"breakpoints": [], "watchpoints": []})
        for patch in ({"predictor": "2bit"}, {"config": {"forwarding": False}}, {"l1d": {"size": 1000}}, {"nope": 1}, {"forwarding": 1}):
            ask(f"config: {json.dumps(patch)}", "config", patch)
        for params in ({"addr": "0x10010002", "words": "3"}, {"addr": 268500992}, {"addr": "zz"}, {"words": 4}, {"addr": -4},
                       {"addr": 0, "words": 0}, {"addr": 0, "words": 257}, {"addr": "0xffffffff", "words": 2}):
            ask(f"memory: {json.dumps(params)}", "memory", params)

        self.load("loop", LOOP)
        ask("loop: run", "run")
        for op, params in (("run", None), ("step", None), ("step_back", None), ("input", {"input_data": "1"}),
                           ("config", {"forwarding": True}), ("pipeline", {"cycle": 1})):
            ask(f"loop: {op} while running", op, params)
        self.session.request("reset")
        for ended_by in (("pause",), ("reset",), ("load", {"machine_code": [{"hex": "0x0"}], "data_segment": ""})):
            self.load("loop", LOOP)
            self.run(f"loop: ended by {ended_by[0]}", ended_by=ended_by)
        return self.lines


def answers():
    """Every answer, as lines of JSON."""
    logging.disable(logging.CRITICAL)       # the internal errors asked for on purpose
    try:
        return Script().everything()
    finally:
        logging.disable(logging.NOTSET)


if __name__ == "__main__":
    print("\n".join(answers()))
