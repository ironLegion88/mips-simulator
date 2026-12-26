"""The boundary between an instruction set and the code that runs any of them (backend/isa/base.py)."""
import json
import pkgutil
import subprocess
import sys
from pathlib import Path

import pytest

import backend
from backend import isa, trace, tracer
from backend.isa import base
from backend.machine import MachineBase
from backend.session import Session
from backend.tests.rv32i import Rv32i
from backend.timing_model import TimingModel, decoder, default_config, replay
from backend.trace import RetireRecord, TraceError

ROOT = Path(__file__).resolve().parents[2]
RV32I = Rv32i()
FILES = [name for _, name, _ in pkgutil.walk_packages(backend.__path__, "backend.")
         if not name.startswith("backend.tests") and "venv" not in name]


def python(code, *args):
    done = subprocess.run([sys.executable, "-c", code, *args], cwd=ROOT, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout


# --- The registry --------------------------------------------------------------------------------

def test_the_instruction_sets_there_are():
    assert isa.DEFAULT in isa.MODULES
    assert isa.module() is isa.module(isa.DEFAULT)
    for name in isa.MODULES:
        assert isa.module(name).id == name


@pytest.mark.parametrize("use", [isa.module, lambda name: Session(isa=name), lambda name: tracer.load("nop", name)])
def test_an_unknown_instruction_set(use):
    with pytest.raises(ValueError, match="unknown instruction set 'rv32i'; there is mips32"):
        use("rv32i")


def members(protocol):
    return set(protocol.__annotations__) | {name for name in vars(protocol) if not name.startswith("_")}


@pytest.mark.parametrize("name", isa.MODULES)
def test_an_instruction_set_has_everything_the_core_uses(name):
    module = isa.module(name)
    for protocol, provided in [(base.IsaModule, module), (base.InstructionTable, module.table),
                               (base.Assembler, module.assembler()), (base.Disassembler, module.disassembler()),
                               (base.Machine, module.machine())]:
        assert [m for m in sorted(members(protocol)) if not hasattr(provided, m)] == [], protocol.__name__
    assert module.machine().isa is module
    assert "gpr" in module.registers


def test_every_file_can_be_the_first_one_imported():
    """A module of an instruction set and the registry need each other, so an import in the wrong place is a cycle
    that shows only when a certain file is imported first."""
    assert {"backend.session", "backend.timing_model", "backend.isa.mips32._table"} <= set(FILES)
    python("""
import importlib, sys
for name in sys.argv[1:]:
    for loaded in [m for m in sys.modules if m == "backend" or m.startswith("backend.")]:
        del sys.modules[loaded]
    try:
        importlib.import_module(name)
    except ImportError as e:
        sys.exit(f"{name}: {e}")
""", *FILES)


def test_the_generator_does_not_need_the_tables_it_writes():
    pytest.importorskip("tomllib")
    assert python("""
import sys
class NotYet:
    def find_spec(self, name, path=None, target=None):
        if name.endswith("._table"):
            raise ImportError(f"{name} does not exist yet")
sys.meta_path.insert(0, NotYet())
from tools import gen_isa
print(gen_isa.build(gen_isa.load("isa/mips32"))["id"])
""").split() == ["mips32"]


# --- The timing model runs another instruction set by its tables ------------------------------------

@pytest.mark.parametrize("word, name, kind, srcs, dests, resolved_in_id", [
    (0x002081b3, "add", "alu", [(1, "A"), (2, "B")], [3], False),       # add x3, x1, x2
    (0x00208033, "add", "alu", [(1, "A"), (2, "B")], [], False),        # add x0, x1, x2
    (0x00812283, "lw", "load", [(2, "A")], [5], False),                 # lw x5, 8(x2)
    (0x00208863, "beq", "branch", [(1, "A"), (2, "B")], [], True),      # beq x1, x2, 16
    (0x001000ef, "jal", "jump", [], [1], False),                        # jal x1, 2048
    (0x00008067, "jalr", "jump", [(1, "A")], [], True),                 # jalr x0, 0(x1)
    (0x340312f3, "csrrw", "other", [(6, "A")], [5], False),             # csrrw x5, mscratch, x6: CSRs are not tracked
    (0x10500073, "system", "other", [], [], False),                     # wfi: not in the table, but SYSTEM is
    (0xffffffff, "unknown", "other", [], [], False),
])
def test_what_an_instruction_of_rv32i_reads_and_writes(word, name, kind, srcs, dests, resolved_in_id):
    info = decoder(RV32I).analyze(word)
    assert (info.mnemonic, info.kind) == (name, kind)
    assert (list(info.srcs), list(info.dests), info.id_resolve) == (srcs, dests, resolved_in_id)
    assert (info.is_load, info.is_store) == (name == "lw", False)
    assert (info.is_branch, info.is_jump) == (kind == "branch", kind == "jump")


def test_a_jump_through_a_register_that_it_does_not_name():
    """It waits for the register in ID, as a jump does that has the register as an operand."""
    ret = {"name": "ret", "format": "I", "fixed": {"opcode": 0x67, "funct3": 1}, "syntax": "", "operands": {},
           "reads": ["gpr.ra"], "class": "jump", "path": "jalr"}
    machine = Rv32i(ret)
    load, named, implicit = 0x00012083, 0x00008067, 0x00001067      # lw x1, 0(x2); jalr x0, 0(x1); ret
    info = decoder(machine).analyze(implicit)
    assert (info.mnemonic, info.srcs, info.id_resolve) == ("ret", ((1, "A"),), True)

    def stalls(jump):
        model = TimingModel(machine)
        model.record(RetireRecord(0x00400000, load, 0x00400004, mem=(0x7fffeffc, 4, False, 0x00400100)))
        model.record(RetireRecord(0x00400004, jump, 0x00400100, taken=True))
        return model.stats_view()["stalls"]

    assert (stalls(named), stalls(implicit)) == (2, 2)


@pytest.mark.parametrize("word, target", [
    (0x00208863, 0x00400010),       # beq x1, x2, 16: counted in bytes from the branch itself
    (0xfe000ee3, 0x003ffffc),       # beq x0, x0, -4
    (0x001000ef, 0x00400800),       # jal x1, 2048
])
def test_branch_targets_of_rv32i(word, target):
    assert decoder(RV32I).analyze(word).branch_target(0x00400000) == target


def test_two_instruction_sets_do_not_share_decoded_words():
    mips = decoder(isa.module("mips32"))
    assert decoder(RV32I) is decoder(RV32I) is not mips
    assert decoder(RV32I).analyze(0x00812283).mnemonic == "lw"
    assert mips.analyze(0x00812283).mnemonic != "lw"
    assert (decoder(RV32I).register_name(2), mips.register_name(2)) == ("sp", "$v0")


def test_the_pipeline_of_rv32i():
    program = [0x00812283,          # 400000  lw   x5, 8(x2)
               0x00028463,          # 400004  beq  x5, x0, 8        waits for the load; not taken, predicted taken
               0x002081b3,          # 400008  add  x3, x1, x2
               0x00000013,          # 40000c  addi x0, x0, 0        where the branch would have gone
               ]
    model = TimingModel(RV32I, {**TimingModel(RV32I).config, "predictor": "taken"},
                        peek_word=lambda pc: program[(pc - 0x00400000) // 4])
    model.record(RetireRecord(0x00400000, program[0], 0x00400004, gpr=((5, 1),), mem=(0x7fff0008, 4, False, 1)))
    model.record(RetireRecord(0x00400004, program[1], 0x00400008))
    view = model.view()
    assert (view["stats"]["stalls"], view["stats"]["mispredicts"], view["stats"]["flushes"]) == (2, 1, 1)
    assert view["stats"]["mix"]["load"] == view["stats"]["mix"]["branch"] == 1
    squashed = view["pipeline"]["trace"][-1]
    assert (squashed["flushed"], squashed["pc"], squashed["word"]) == (True, 0x0040000c, program[3])
    model.record(RetireRecord(0x00400008, program[2], 0x0040000c, gpr=((3, 0),)))
    hazards = [e["hz"] for e in model.events if e["type"] == "instr" and e["hz"]]
    assert [(h["kind"], h["reg"], h["prod_mn"]) for h in hazards] == [("load-use", 5, "lw")]


# --- The run loop runs any machine -----------------------------------------------------------------

class Adder(MachineBase):
    """A machine of RV32I that has one instruction in all its memory: add x3, x1, x2."""
    isa = RV32I
    ADD = 0x002081b3

    def __init__(self):
        self.pc, self.state, self.error_message = 0x00400000, "loaded", None
        self.breakpoints, self.watchpoints, self.memory = set(), set(), dict(enumerate(b"\x01\x02\x03\x04", 0x1000))
        self.history, self.exec_trace, self.exec_trace_truncated = [], [], False
        self.config = default_config()
        self.timing = TimingModel(self.isa, self.config, peek_word=self._peek_word)

    def _peek_word(self, pc):
        return self.ADD

    def retire_next(self):
        record = RetireRecord(self.pc, self.ADD, self.pc + 4, gpr=((3, 0),))
        self.exec_trace.append(record)
        self.history.append({"registers_modified": {3: 0}, "memory_modified": {}, "blocks": [],
                             "timing": self.timing.record(record)})
        self.pc += 4
        self.state = "running" if self.state == "running" else "paused"
        return True

    def get_state(self):
        return {"pc": self.pc, "state": self.state, "error": self.error_message, "stats": self.timing.stats_view()}


def test_the_run_loop_runs_any_machine():
    machine = Adder()
    assert machine.step(3)["pc"] == 0x0040000c
    machine.breakpoints.add(0x00400020)
    state = machine.run()
    assert (state["pc"], state["state"], state["error"]) == (0x00400020, "paused", None)
    machine.watchpoints.add(3)          # a register's number
    assert machine.run()["pc"] == 0x00400024
    machine.watchpoints.clear()
    assert "Maximum simulation steps (10) exceeded" in machine.run(step_limit=10)["error"]
    assert machine.read_memory_window(0x1001, 2) == (0x1000, [0x04030201, 0])


def test_a_machine_is_replayed_with_a_new_configuration():
    machine = Adder()
    machine.step(5)
    before = machine.timing
    assert machine.apply_config({"forwarding": False})["replayed"]
    assert machine.timing is not before and machine.get_state()["stats"]["mix"]["alu"] == 5
    machine.timing.undo(machine.history.pop()["timing"])
    assert machine.get_state()["stats"]["instructions"] == 4


# --- Traces of any instruction set can be read; replaying one needs it ------------------------------

def test_a_trace_of_an_unknown_instruction_set():
    lines = list(tracer.run(tracer.load("li $v0, 10\nsyscall")))
    header = json.loads(lines[0])
    assert header["isa"] == "mips32"
    lines[0] = trace.canonical({**header, "isa": "rv32i"})
    assert [kind for kind, _ in trace.read(lines)] == ["header", "record", "record", "end"]
    assert trace.diff(lines, lines) is None
    with pytest.raises(TraceError, match="header.isa: unknown instruction set 'rv32i'"):
        replay(lines)


def test_the_name_in_a_record_comes_from_the_table():
    record = RetireRecord(0x00400000, 0x002081b3, 0x00400004, gpr=((3, 5),))
    assert trace.to_json(record, 0, RV32I.table)["name"] == "add"
    assert "name" not in trace.to_json(record, 0, None)
    assert "0x002081b3" in repr(record)
