"""What an instruction set must provide for the rest of the core to use it.

session.py, tracer.py, trace.py and timing_model.py know an instruction set only through these interfaces.
The tables come from the TOML files in isa/<id>/ through tools/gen_isa.py; the top of each file says what its
keys mean. docs/spec/isa-module-v1.md explains how the parts of an instruction set fit together.
"""
from typing import Any, Iterable, Iterator, Optional, Protocol

MAX_STEPS = 1000000     # steps after which a run stops, unless it is told otherwise: the program may never end


class LoadError(ValueError):
    """A program that cannot be loaded, because of what the message says."""


class InstructionTable(Protocol):
    """The generated tables about instructions, backend/isa/<id>/_table.py."""
    BYTE_ORDER: str             # "little" or "big"
    OPCODE_NAMES: dict          # opcode -> name of a group of instructions
    UNMATCHED_CLASSES: dict     # opcode -> class of a word that matches no instruction
    FORMATS: dict               # name -> the fields of a word, and which of them identify an instruction
    OPERAND_TYPES: dict         # name -> what an operand can be
    INSTRUCTIONS: tuple         # one dict per instruction and pseudo-instruction
    DECODE: tuple               # what codec.lookup() needs to find a word's instruction


class Assembler(Protocol):
    def assemble(self, source) -> dict:
        """What the "assemble" request answers, for one text or a list of files."""


class Disassembler(Protocol):
    def disassemble(self, machine_code_hex_lines: Iterable[str]) -> dict:
        """What the "disassemble" request answers."""


class Machine(Protocol):
    """A simulator of the instruction set, with the program it runs."""
    isa: "IsaModule"
    state: str                      # idle, loaded, running, paused, input_wait, finished or error
    error_message: Optional[str]
    exit_code: Optional[int]
    termination_reason: Optional[str]
    breakpoints: set                # addresses; the caller fills these two sets
    watchpoints: set
    config: dict                    # the timing model's configuration
    pc: int
    instructions: list              # the loaded words
    text_base: int
    data_segment: bytearray         # the loaded data
    data_base: int
    program_break: int              # the end of the heap
    retired: Any                    # the RetireRecord of the last step, or None if nothing retired

    def load_program(self, machine_code_hex, data_segment_hex, base_text: int = ..., base_data: int = ...,
                     entry_point: Optional[int] = None) -> bool:
        """Loads a program, or raises LoadError and leaves the machine as it was."""

    def start_registers(self) -> dict:
        """{register file: [(number, value), ...]} of the registers that are not 0."""

    def step(self, count: int = 1) -> dict:
        """Executes up to count instructions and returns the state."""

    def step_backward(self) -> dict: ...

    def retire_next(self) -> bool:
        """Executes one instruction without building the state that step() returns. False if it could not."""

    def prepare_run(self) -> bool:
        """Gets ready for yield_state(); False if the machine is not in a state that can run."""

    def yield_state(self, step_limit: int = MAX_STEPS, min_interval: Optional[float] = None, clock=...,
                    idle_interval: Optional[float] = None, prepared: bool = False) -> Iterator[Optional[dict]]:
        """Runs the program and yields its states, and None where the caller may do something else."""

    def provide_input(self, input_data: str) -> bool:
        """Answers a syscall that waits for input. False if it was not waiting or the input is refused."""

    def reset(self) -> None: ...

    def get_state(self) -> dict: ...

    def apply_config(self, patch: dict) -> dict: ...

    def read_memory_window(self, address: int, words: int) -> tuple:
        """(address of the first word, the words)."""

    def read_pipeline(self, cycle: int) -> dict:
        """The pipeline of the state, but in one cycle of its diagram. Raises CycleError for any other cycle."""


class IsaModule(Protocol):
    id: str                         # also the name of its directories
    name: str                       # "MIPS32"
    table: InstructionTable
    registers: dict                 # REGISTERS of the generated tables
    environment: dict               # ENVIRONMENT of the generated tables

    def assembler(self) -> Assembler: ...

    def disassembler(self) -> Disassembler: ...

    def machine(self) -> Machine: ...
