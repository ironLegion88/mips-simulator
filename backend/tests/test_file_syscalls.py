"""File syscalls 13 to 16. Each expected output was captured from MARS 4.5.

The programs are built from open, read, write and close steps that print $v0 after each call. close
returns nothing, so its line shows the 16 that selected the service."""
import pytest

from backend.isa.mips32.assembler import MipsAssembler
from backend.isa.mips32.machine import MipsSimulator

DATA = """.data
a:   .asciiz "a.txt"
b:   .asciiz "b.txt"
no:  .asciiz "missing.txt"
out: .asciiz "STDOUT"
m:   .asciiz "hello world"
buf: .space 64
.text
"""
BUF = 0x10010000 + 43     # the address of buf
SHOW_V0 = "move $a0, $v0\nli $v0, 1\nsyscall\nli $a0, 32\nli $v0, 11\nsyscall\n"
SHOW_BUF = "la $a0, buf\nli $v0, 4\nsyscall\n"


def open_(name, flags):
    return f"la $a0, {name}\nli $a1, {flags}\nli $a2, 0\nli $v0, 13\nsyscall\n" + SHOW_V0


def write(fd, length, source="m"):
    return f"li $a0, {fd}\nla $a1, {source}\nli $a2, {length}\nli $v0, 15\nsyscall\n" + SHOW_V0


def read(fd, length, buffer="buf"):
    return f"li $a0, {fd}\nla $a1, {buffer}\nli $a2, {length}\nli $v0, 14\nsyscall\n" + SHOW_V0


def close(fd):
    return f"li $a0, {fd}\nli $v0, 16\nsyscall\n" + SHOW_V0


def load(*steps):
    result = MipsAssembler().assemble(DATA + "".join(steps))
    assert not result["errors"], result["errors"]
    sim = MipsSimulator()
    assert sim.load_program([m["hex"] for m in result["machine_code"]], result["data_segment"])
    return sim


PROGRAMS = {
    "write, read back, read past the end": (
        [open_("a", 1), write(3, 5), write(3, 3), close(3), open_("a", 0), read(3, 6), SHOW_BUF,
         read(3, 20), SHOW_BUF, read(3, 4), close(3)],
        "3 5 3 16 3 6 helloh2 ellloh0 16 "),
    "append, then truncate by opening for writing": (
        [open_("a", 1), write(3, 5), close(3), open_("a", 9), write(3, 2), close(3), open_("a", 0),
         read(3, 20), SHOW_BUF, close(3), open_("a", 1), close(3), open_("a", 0), read(3, 20), close(3)],
        "3 5 16 3 2 16 3 7 hellohe16 3 16 3 0 16 "),
    "descriptor numbers and wrong uses": (
        [open_("a", 1), open_("b", 1), open_("a", 0), open_("a", 1), close(3), open_("no", 0), open_("a", 0),
         read(4, 3), write(3, 3), close(1), write(1, 2), close(0), close(40), read(40, 1), read(1, 2)],
        "3 4 -1 -1 16 -1 5 -1 -1 16 he2 16 16 -1 -1 "),
    "flags other than 0, 1 and 9, and a standard stream's name": (
        [open_("a", 2), open_("a", 8), open_("a", 10), open_("a", 3), open_("out", 1)],
        "-1 -1 -1 -1 -1 "),
    "a failed open keeps its descriptor and name": (
        [open_("no", 0), open_("no", 1), open_("a", 1)], "-1 -1 4 "),
    "zero bytes, and a descriptor that is not open": ([write(1, 0), read(3, 0)], "0 -1 "),
    "standard output": ([write(1, 5)], "hello5 "),
}


@pytest.mark.parametrize("name", PROGRAMS)
def test_file_syscalls_do_what_mars_does(name):
    steps, expected = PROGRAMS[name]
    state = load(*steps).run()
    assert state["state"] == "finished", state["error"]
    assert state["output"] == expected


@pytest.mark.parametrize("name", PROGRAMS)
def test_stepping_back_undoes_file_syscalls(name):
    sim = load(*PROGRAMS[name][0])

    def everything():
        files = {name: bytes(data) for name, data in sim.vfs.files.items()}
        return (sim.pc, sim.registers[:], sim.persistent_output, files, dict(sim.vfs.table),
                {a: v for a, v in sim.memory.items() if v})

    before = []
    while sim.state in ("loaded", "paused"):
        before.append(everything())
        sim.step()
    before.pop()                    # the step that ran off the end changed nothing
    for expected in reversed(before):
        sim.step_backward()
        assert everything() == expected


def test_standard_error_goes_to_the_console():
    assert load(write(2, 5)).run()["output"] == "hello5 "


def test_reading_descriptor_0_waits_for_a_line():
    sim = load(read(0, 20), SHOW_BUF, read(0, 3), read(0, 20), read(0, 1))
    state = sim.run()
    assert state["state"] == "input_wait" and state["input_kind"] == "string"
    assert sim.provide_input("abc")
    assert sim.run()["state"] == "input_wait"
    assert sim.registers[2] == 14 and sim.persistent_output == "abc\n4 abc\n"      # the line and its newline
    assert sim.provide_input("wxyz")
    assert sim.registers[2] == 3            # no more than $a2 bytes
    assert sim.run()["state"] == "input_wait"
    assert sim.persistent_output.endswith("wxyz\n3 2 ")       # the rest of the line came without asking


def test_stepping_back_over_console_reads_restores_the_unread_part():
    sim = load(read(0, 1), read(0, 1))
    sim.run()
    sim.provide_input("ab")
    assert sim.vfs.stdin == b"b\n"
    sim.run()
    assert sim.vfs.stdin == b"\n" and sim.persistent_output == "ab\n1 1 "
    while sim.history:
        sim.step_backward()
    assert sim.vfs.stdin == b"" and sim.persistent_output == ""
    assert not any(sim.memory[a] for a in range(BUF, BUF + 64))


@pytest.mark.parametrize("step", [read(3, -1), read(0, -1), write(1, -1), write(3, -1)])
def test_a_negative_length_returns_minus_1(step):
    state = load(open_("a", 0), step).run()
    assert state["state"] == "finished" and state["output"].endswith("-1 ")


def test_a_large_read_is_one_undo_entry():
    sim = load(open_("a", 0), read(3, 60000, "0x10020000"))
    sim.vfs.files["a.txt"] = bytearray(b"x" * 60000)
    assert sim.run()["output"] == "3 60000 "
    delta = next(d for d in sim.history if d["blocks"])
    assert len(delta["blocks"]) == 1 and not delta["memory_modified"] and len(delta["mem_writes"]) == 64
    while sim.history:
        sim.step_backward()
    assert not any(v for a, v in sim.memory.items() if a >= 0x10020000)


def test_a_watchpoint_inside_a_block_stops_the_run():
    sim = load(open_("a", 1), write(3, 5), close(3), open_("a", 0), read(3, 5))
    buf = BUF
    sim.watchpoints.add(buf + 3)
    assert sim.run()["state"] == "paused" and sim.registers[2] == 5
    assert sim.step_backward()["last_change"]["memory"] == []


@pytest.mark.parametrize("step, code, bad", [
    (write(1, 4, "0x103ffffe"), 4, 0x10400000), (read(3, 5, "0x103ffffe"), 5, 0x10400000),
    (write(1, 1, "0"), 4, 0)])
def test_a_bad_buffer_is_an_address_error(step, code, bad):
    sim = load(open_("a", 1), write(3, 5), close(3), open_("a", 0), step)
    state = sim.run()
    assert state["error"].endswith(f": address out of range 0x{bad:08x}")
    assert state["cp0"]["cause"] >> 2 & 0x1f == code and state["cp0"]["badvaddr"] == bad


def test_files_do_not_outlive_the_program():
    sim = load(open_("a", 1), write(3, 5), close(3))
    sim.run()
    assert sim.vfs.files == {"a.txt": bytearray(b"hello")}
    sim.load_program(["0x00000000"], "")
    assert sim.vfs.files == {}
