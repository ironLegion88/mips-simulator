# backend/mips_simulator.py
import copy
import logging
import math
import re
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN
import struct # For packing/unpacking bytes to/from byte representations
import time # For run loop timing/throttling
from collections import defaultdict, deque # defaultdict for efficient sparse memory representation
from backend.mips_coproc0 import MipsCoproc0
from backend.mips_fpu import MipsFPU
from backend.mips_consts import DATA_SEGMENT_LIMIT, HEAP_START, float_to_bits32, double_to_bits64
from backend.isa import codec
from backend.isa.base import MAX_STEPS, LoadError
from backend.isa.mips32 import MODULE
from backend.isa.mips32._table import DECODE, ENVIRONMENT, REGISTERS
from backend.isa.mips32.semantics import (  # noqa: F401 (AddressError and to_signed_32 are re-exported)
    DISPATCH, AddressError, EXC_ADEL, EXC_ADES, EXC_SYSCALL, EXC_BREAK, EXC_RI, EXC_OV,
    _float_to_word, _signed_bits, to_signed_32, unimplemented,
)
from backend.vfs import STDERR, STDIN, STDOUT, VirtualFileSystem
from backend.trace import RetireRecord
from backend.timing_model import CACHE_LIMIT, TimingModel, default_config, merge_config, ConfigError  # noqa: F401 (re-exported)

class HardwareException(Exception):
    """Raised internally once an exception has been recorded in CP0; execute() stops at it."""
    pass

# Set up logger for this module
logger = logging.getLogger(__name__)

TEXT_START, DATA_START = ENVIRONMENT["start"]["text"], ENVIRONMENT["start"]["data"]
STACK_POINTER = REGISTERS["gpr"]["pointers"]["stack"]
STACK_START = REGISTERS["gpr"]["at_load"][STACK_POINTER]    # the stack grows downwards from here
EXCEPTION_VECTOR = ENVIRONMENT["exception_vector"]
# (first, last) address of the segments that allow each kind of access; anything else is out of range.
# A PC in one that holds instructions, but not there, means the program ran off its end.
LOADABLE, STORABLE, FETCHABLE = (
    tuple((s["first"], s["last"]) for s in ENVIRONMENT["segments"] if access in s["access"])
    for access in ("load", "store", "fetch"))
MASK32 = 0xFFFFFFFF
# Executed-instruction records retained (since load) so a config change can be replayed.
MAX_RETAINED_TRACE = 200000
HISTORY_DEPTH = 1000
CONSOLE_LIMIT = 100_000     # characters of output kept, because every state carries them
# Memory writes of the last step that get_state lists, for the "what changed" highlight
SHOWN_WRITES = 64

# The register with the syscall code, and code -> kind of input that a pending read syscall wants
SYSCALL_NUMBER = int(ENVIRONMENT["syscall_number"].removeprefix("gpr."))
INPUT_SYSCALLS = {s["number"]: s["input"] for s in ENVIRONMENT["syscalls"] if s["input"]}
# What each read syscall accepts, for the message shown when input is rejected
INPUT_EXPECTED = {5: "an integer", 6: "a number", 7: "a number", 12: "a character"}


def _within(ranges, address):
    """Whether the address is in one of the (first, last) ranges."""
    return any(first <= address <= last for first, last in ranges)


class RejectedInput(ValueError):
    """Input a read syscall cannot accept; the message is shown to the learner as is."""


# The numbers MARS accepts, which are the ones Java's Integer.parseInt and Double.parseDouble do.
# Python's int() and float() also take digit separators (1_000) and lower-case nan and inf.
# parseInt takes the digits of any script (up to U+FFFF), parseDouble only 0 to 9.
_INT_INPUT = re.compile(r"[+-]?\d+")
_FLOAT_INPUT = re.compile(r"([+-]?(?:NaN|Infinity|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?))|"
                          r"([+-]?0[xX](?:[0-9a-fA-F]+\.?[0-9a-fA-F]*|\.[0-9a-fA-F]+)[pP][+-]?\d+)", re.ASCII)
# What Java's trim() drops around a number. Python's strip() would also drop other spaces, such as U+00A0.
_TRIMMED = "".join(map(chr, range(0x21)))


def _parse_int_input(text):
    if not _INT_INPUT.fullmatch(text) or max(text) > "\uffff":
        raise ValueError(f"not an integer: {text!r}")
    return int(text)


def _parse_float_input(text):
    match = _FLOAT_INPUT.fullmatch(text)
    if match is None and text[-1:] in ("f", "F", "d", "D"):     # a Java suffix, as in 1.5f
        match = _FLOAT_INPUT.fullmatch(text[:-1])
        if match and match.group().endswith(("NaN", "Infinity")):
            match = None
    if match is None:
        raise ValueError(f"not a number: {text!r}")
    try:
        return float(match[1]) if match[1] else float.fromhex(match[2])
    except OverflowError:       # only fromhex raises it; a decimal that is too big reads as infinity
        return -math.inf if match[2].startswith("-") else math.inf


def _word_align(address):
    """Rounds an address up to the next multiple of 4."""
    return (address + 3) & ~3


def bits_to_float32(bits):
    return struct.unpack('<f', struct.pack('<I', bits & MASK32))[0]


def bits_to_double(bits64):
    return struct.unpack('<d', struct.pack('<Q', bits64 & 0xFFFFFFFFFFFFFFFF))[0]


def _format_special(value):
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "Infinity" if value > 0 else "-Infinity"
    return None


def _java_text(value, shortest, round_trips):
    """value laid out as Java's Float.toString/Double.toString, which MARS prints with.
    shortest: the shortest decimal text that round-trips; round_trips(text) checks a candidate.
    Java writes at least two significant digits, using plain notation for magnitudes from
    1e-3 up to 1e7 and d.dddE<n> otherwise, always with a digit after the point."""
    if value == 0:
        return "-0.0" if math.copysign(1.0, value) < 0 else "0.0"
    d = Decimal(shortest)
    if len(d.normalize().as_tuple().digits) == 1:
        # Of the two-digit decimals, Java picks the one closest to the exact value; it differs
        # from d.0 only for the least precise subnormals (Float.MIN_VALUE prints as 1.4E-45)
        exact = Decimal(value)
        two = exact.quantize(Decimal(1).scaleb(exact.adjusted() - 1), rounding=ROUND_HALF_EVEN)
        if round_trips(str(two)):
            d = two
    sign, digits, _ = d.normalize().as_tuple()
    digits = "".join(map(str, digits))
    point = d.normalize().adjusted()                   # power of ten of the first digit
    if 1e-3 <= abs(value) < 1e7:
        if point >= 0:
            whole = digits[:point + 1].ljust(point + 1, "0")
            text = f"{whole}.{digits[point + 1:] or '0'}"
        else:
            text = "0." + "0" * (-point - 1) + digits
    else:
        text = f"{digits[0]}.{digits[1:] or '0'}E{point}"
    return ("-" if sign else "") + text


def format_float32(bits):
    """A single-precision value as MARS prints it."""
    value = bits_to_float32(bits)
    special = _format_special(value)
    if special:
        return special

    def round_trips(text):
        return bits_to_float32(float_to_bits32(float(text))) == value

    # The nearest decimal of each length is tried first, then its neighbours on both sides: next to a
    # power of two the nearest one can fail where the one on the other side round-trips
    exact = Decimal(value)
    candidates = (str(exact.quantize(Decimal(1).scaleb(exact.adjusted() - precision + 1), rounding=rounding))
                  for precision in range(1, 10)     # nine digits always do
                  for rounding in (ROUND_HALF_EVEN, ROUND_FLOOR, ROUND_CEILING))
    return _java_text(value, next(filter(round_trips, candidates)), round_trips)


def format_double(bits64):
    """A double-precision value as MARS prints it."""
    value = bits_to_double(bits64)
    return _format_special(value) or _java_text(value, repr(value), lambda t: float(t) == value)


# Semantic function of each instruction word seen lately; emptied when it has CACHE_LIMIT words
_SEMANTIC_CACHE = {}


class MipsSimulator:
    """
    Runs MIPS32 programs one instruction at a time, without branch delay slots, as MARS does by default.
    Holds the machine's state (registers, memory, coprocessors, files, console) and can step back.
    """
    isa = MODULE

    def __init__(self):
        """Initializes the simulator."""
        self.config = default_config()
        self.config_pending = False
        self.reset()

    def reset(self):
        """Resets the simulator to its initial state before loading a program."""
        from backend.mips_mmu import MipsMMU
        self.history = deque(maxlen=HISTORY_DEPTH)
        self.current_delta = None

        self.vfs = VirtualFileSystem()
        self.mmu = MipsMMU(self)
        self.coproc0 = MipsCoproc0()
        self.fpu = MipsFPU()
        # General Purpose Registers (GPRs) initialized to 0
        self.registers = [0] * 32
        # Program Counter: starts at the typical text segment base
        self.pc = TEXT_START
        # Special registers for multiplication/division results
        self.hi = 0
        self.lo = 0
        # Memory: Using defaultdict for sparse memory. Uninitialized bytes default to 0.
        # Keys are byte addresses, values are integer byte values (0-255).
        self.memory = defaultdict(lambda: 0)

        # Breakpoints and Watchpoints
        if not hasattr(self, 'breakpoints'):
            self.breakpoints = set()
        if not hasattr(self, 'watchpoints'):
            self.watchpoints = set()

        # Program storage
        self.instructions = [] # Holds the loaded machine code as integers
        self.instruction_map = {} # Maps PC address -> index in self.instructions for quick fetching

        # Store loaded segments info (optional, but useful for context/debugging)
        self.text_segment = bytearray() # Raw bytes of the text segment
        self.data_segment = bytearray() # Raw bytes of the initial data segment
        self.text_base = TEXT_START     # Starting address of loaded text
        self.data_base = DATA_START     # Starting address of loaded data

        # Simulation state flags
        self.state = "idle" # Possible states: idle, loaded, running, paused, finished, error, input_wait
        self.error_message = None # Stores description if state becomes 'error'
        self.exit_code = None # Stores exit code if program finishes via exit syscall
        self.termination_reason = None # Stores reason for 'finished' state

        # For handling simulated I/O (syscalls)
        self.persistent_output = "" # What the console shows
        self.output_dropped = 0     # Characters printed before that and no longer kept
        self.output_buffer = ""     # Per-step output (used by get_state)
        self.input_needed = False   # Flag set when a read syscall is encountered
        self.input_buffer = ""      # Buffer to hold input provided by external source (e.g., frontend)

        # Heap simulation for sbrk syscall
        # program_break marks the end of the allocated data/heap area
        self.program_break = HEAP_START

        # For run loop control
        self.steps_executed = 0
        self.pause_requested = False

        # Timing model (pipeline + caches) and the trace that feeds it
        self.timing = TimingModel(self.isa, self.config, peek_word=self._peek_word)
        self.config_pending = False
        self.exec_trace = []
        self.exec_trace_truncated = False
        self._clear_effects()
        # The RetireRecord of the last step: None if nothing retired. While a read syscall waits for
        # input it is incomplete; provide_input fills it in.
        self.retired = None

        logger.info("Simulator reset complete.")

    def _sign_extend_imm(self, imm, bits=16):
        """ Sign extend a 'bits'-bit immediate value represented as an integer. """
        sign_bit = 1 << (bits - 1) # Calculate the mask for the sign bit
        # Check if the sign bit is set within the original number of bits
        if (imm & sign_bit) != 0:
            # If set, extend the sign by subtracting 2^bits
            return imm - (1 << bits)
        else:
            # If not set, the value is positive and already correct
            return imm

    def _peek_word(self, pc):
        """Instruction word at pc without side effects (0 if outside the loaded program)."""
        idx = self.instruction_map.get(pc & MASK32)
        return self.instructions[idx] if idx is not None else 0

    # --- Memory Access Methods ---

    def _check_address(self, address, num_bytes, is_read=True):
        """Raises AddressError for an access MARS rejects: not aligned to its size, to a text segment,
        or outside every segment (a null pointer, say). Messages follow MARS."""
        addr = address & MASK32
        if num_bytes in (2, 4) and addr % num_bytes:
            unit = "word" if num_bytes == 4 else "halfword"
            raise AddressError(addr, is_read, f"{'fetch' if is_read else 'store'} address not aligned on {unit} boundary 0x{addr:08x}")
        for first, last in LOADABLE if is_read else STORABLE:
            if first <= addr <= last:
                return True
        if _within(FETCHABLE, addr):
            raise AddressError(addr, is_read, f"Cannot {'read directly from' if is_read else 'write directly to'} text segment! 0x{addr:08x}")
        raise AddressError(addr, is_read, f"address out of range 0x{addr:08x}")

    def read_memory(self, address, num_bytes):
        return self.mmu.read_memory(address, num_bytes)

    def read_memory_unsigned(self, address, num_bytes):
        return self.mmu.read_memory_unsigned(address, num_bytes)

    def write_memory(self, address, value, num_bytes):
        return self.mmu.write_memory(address, value, num_bytes)

    def read_memory_window(self, address, words):
        """Reads `words` aligned 32-bit words starting at address rounded down to 4 (no side effects)."""
        base = address & ~3 & MASK32
        out = []
        for i in range(words):
            a = (base + 4 * i) & MASK32
            out.append(int.from_bytes(bytes(self.memory.get((a + j) & MASK32, 0) & 0xFF for j in range(4)),
                                      'little'))
        return base, out

    def _read_memory_raw(self, address, num_bytes):
        """
        Reads 1, 2, or 4 bytes from memory as a SIGNED value.
        Raises AddressError for an address MARS rejects. Returns integer value or 0 on error.
        """
        self._check_address(address, num_bytes, is_read=True)

        try:
            # Read the required bytes from the memory dictionary
            value_bytes = bytearray(self.memory[address + i] for i in range(num_bytes))

            # Unpack bytes into a signed integer based on size (using little-endian format '<')
            if num_bytes == 1: return struct.unpack('<b', value_bytes)[0] # lb
            elif num_bytes == 2: return struct.unpack('<h', value_bytes)[0] # lh
            elif num_bytes == 4: return struct.unpack('<i', value_bytes)[0] # lw
            else: raise ValueError(f"Invalid number of bytes to read: {num_bytes}")

        except KeyError: # Should not happen with defaultdict
             logger.warning(f"Reading potentially uninitialized memory at 0x{address:08x}")
             return 0
        except Exception as e:
             self.state = "error"
             self.error_message = f"Memory read error at 0x{address:08x}: {e}"
             logger.error(self.error_message, exc_info=True)
             return 0

    def _read_memory_unsigned_raw(self, address, num_bytes):
         """
         Reads 1, 2, or 4 bytes from memory as an UNSIGNED value.
         Raises AddressError for an address MARS rejects. Returns integer value or 0 on error.
         """
         self._check_address(address, num_bytes, is_read=True)

         try:
             value_bytes = bytearray(self.memory[address + i] for i in range(num_bytes))
             # Unpack bytes into an unsigned integer based on size (using little-endian format '<')
             if num_bytes == 1: return struct.unpack('<B', value_bytes)[0] # lbu
             elif num_bytes == 2: return struct.unpack('<H', value_bytes)[0] # lhu
             elif num_bytes == 4: return struct.unpack('<I', value_bytes)[0] # lwu (often pseudo)
             else: raise ValueError(f"Invalid number of bytes to read unsigned: {num_bytes}")

         except KeyError:
             logger.warning(f"Reading potentially uninitialized memory at 0x{address:08x}")
             return 0
         except Exception as e:
             self.state = "error"
             self.error_message = f"Memory read error at 0x{address:08x}: {e}"
             logger.error(self.error_message, exc_info=True)
             return 0

    def _write_memory_raw(self, address, value, num_bytes):
        """
        Writes 1, 2, or 4 bytes to memory. Raises AddressError for an address MARS rejects.
        The provided 'value' is treated according to the size specifier (b, h, i).
        Returns True on success, False on error.
        """
        self._check_address(address, num_bytes, is_read=False)

        try:
            # Pack the integer value into bytes based on size (using little-endian format '<')
            value_bytes = None
            if num_bytes == 1: value_bytes = struct.pack('<b', value) # sb
            elif num_bytes == 2: value_bytes = struct.pack('<h', value) # sh
            elif num_bytes == 4: value_bytes = struct.pack('<i', value) # sw
            else: raise ValueError(f"Invalid number of bytes to write: {num_bytes}")

            delta = self.current_delta
            if delta is not None:
                old = int.from_bytes(bytes(self.memory.get(address + i, 0) & 0xFF for i in range(num_bytes)), 'little')
                delta["mem_writes"].append({"addr": address & MASK32, "size": num_bytes, "old": old,
                                            "new": int.from_bytes(value_bytes, 'little')})

            # Write the packed bytes into the memory dictionary
            for i in range(num_bytes):
                addr = address + i
                if delta is not None and addr not in delta["memory_modified"]:
                    delta["memory_modified"][addr] = self.memory[addr]
                self.memory[addr] = value_bytes[i]
            return True # Indicate success

        except struct.error as e:
            # Catch packing errors (value out of range for the specified type)
            self.state = "error"
            self.error_message = f"Memory write error at 0x{address:08x}: Value '{value}' out of range for {num_bytes} byte(s). ({e})"
            logger.error(self.error_message)
            return False
        except Exception as e:
             # Catch other potential errors
             self.state = "error"
             self.error_message = f"Memory write error at 0x{address:08x}: {e}"
             logger.error(self.error_message, exc_info=True)
             return False

    # --- Program Loading ---

    def load_program(self, machine_code_hex, data_segment_hex, base_text=TEXT_START, base_data=DATA_START, entry_point=None):
        """Replaces the machine with a new one that holds assembled code (a list of hex words) and data
        (a hex string). entry_point: the address to start at (the assembler's entry_point, i.e. a global
        main); None starts at the first instruction. Returns True.

        Raises LoadError if any of it is wrong; the machine is then as it was."""
        words = []
        for i, text in enumerate(machine_code_hex):
            if not text:
                continue
            try:
                word = int(text, 16)
            except ValueError:
                word = -1
            if not 0 <= word <= MASK32:
                raise LoadError(f"Word {i + 1} of the machine code is not a 32-bit hex number: '{text}'")
            words.append(word)
        try:
            data = bytes.fromhex(data_segment_hex or '')
        except ValueError:
            raise LoadError("The data segment is not a string of hex bytes") from None
        start = base_text if entry_point is None else entry_point & MASK32
        if entry_point is not None and ((start - base_text) % 4 or not 0 <= start - base_text < 4 * len(words)):
            raise LoadError(f"Entry point 0x{start:08x} is not the address of a loaded instruction")

        self.reset() # Ensure clean state
        self.text_base = base_text
        self.data_base = base_data
        self.pc = start
        self.instructions = words
        self.instruction_map = {base_text + 4 * i: i for i in range(len(words))}
        self.text_segment = bytearray(b"".join(word.to_bytes(4, "little") for word in words))
        self.data_segment = bytearray(data)
        self.memory.update(enumerate(self.text_segment, base_text))
        # Memory that was never written reads as zero, so a large .space costs nothing
        self.memory.update((base_data + i, byte) for i, byte in enumerate(self.data_segment) if byte)
        for number, value in REGISTERS["gpr"]["at_load"].items(): # $gp and $sp
            self.registers[number] = value
        self.state = "loaded" # Ready to run/step
        logger.info(f"Loaded {len(words)} instructions at 0x{base_text:08x} and {len(data)} bytes of data at 0x{base_data:08x}.")
        return True

    def start_registers(self):
        """{register file: [(number, value), ...]} of the registers that are not 0, for the header of a trace."""
        files = {"gpr": enumerate(self.registers), "fpr": enumerate(self.fpu.registers),
                 "cp0": sorted(self.coproc0.registers.items())}
        return {file: [(number, value) for number, value in registers if value] for file, registers in files.items()}

    # --- Configuration (timing model) ---

    def apply_config(self, patch):
        """Validates and applies a (partial) config. Rebuilds the timing model and replays the
        retained instruction trace when possible. Raises ConfigError on invalid input."""
        new_cfg = merge_config(self.config, patch)
        self.config = new_cfg
        if self.exec_trace_truncated:
            self.config_pending = True
            return {"replayed": False, "pending": True,
                    "message": (f"Config saved, but this run has executed more than {MAX_RETAINED_TRACE} "
                                f"instructions so it cannot be replayed; the new settings apply from the next "
                                f"load or reset.")}
        model = TimingModel(self.isa, new_cfg, peek_word=self._peek_word)
        timing_deltas = [d for d in self.history if d.get("timing") is not None]
        n = len(self.exec_trace)
        start = max(0, n - len(timing_deltas))
        tokens = []
        for i, rec in enumerate(self.exec_trace):
            tok = model.record(rec, want_undo=i >= start)
            if i >= start:
                tokens.append(tok)
        for delta, tok in zip(timing_deltas[len(timing_deltas) - len(tokens):], tokens):
            delta["timing"] = tok
        self.timing = model
        self.config_pending = False
        return {"replayed": True, "pending": False,
                "message": f"Config applied; replayed {n} executed instruction(s) through the new model."}

    # --- Simulation Control ---

    def step(self, count=1):
        """
        Executes the MIPS instruction located at the current PC, or up to count instructions:
        fewer if the program needs input, ends or fails first. Breakpoints do not stop it.
        Updates simulator state (PC, registers, memory, status).
        Returns the updated state dictionary.
        """
        self.retire_next()
        while count > 1 and self.state == "paused":
            self.retire_next()
            count -= 1
        return self.get_state()

    def retire_next(self):
        """Executes one instruction without building the state dictionary. Returns True if a
        history entry was recorded."""
        if self.state not in ["loaded", "paused", "running"]:
            # input_wait: the pending read syscall completes via provide_input(), not by stepping
            if self.state != "input_wait":
                logger.warning(f"Cannot step, simulator state is '{self.state}'")
            return False

        pc_before = self.pc
        self.current_delta = {
            "pc": self.pc,
            "state": self.state,
            "hi": self.hi,
            "lo": self.lo,
            "printed": "",      # what the instruction added to the console
            "dropped": "",      # and what the console dropped for it
            "exit_code": self.exit_code,
            "termination_reason": self.termination_reason,
            "error_message": self.error_message,
            "input_needed": self.input_needed,
            "steps": self.steps_executed,
            "program_break": self.program_break,
            "fcc": self.fpu.fcc,
            "cp0": dict(self.coproc0.registers),
            "registers_modified": {},
            "memory_modified": {},
            "fpu_modified": {},
            "mem_writes": [],
            "blocks": [],       # (address, old bytes) for each block a syscall stored
            "hi_w": False,
            "lo_w": False,
        }
        self._clear_effects()
        self.retired = None
        instruction = None

        try:
            instruction = self.fetch()
            if instruction is None:
                if self._last_trap is not None:         # the fetch failed, which is a record of its own
                    self.retired = RetireRecord(pc_before & MASK32, None, self.pc & MASK32)
                    self._complete_record(self.retired, self.current_delta)
                self.current_delta = None
                return False

            decoded = self.decode(instruction)
            self.execute(decoded)
        except HardwareException:
            pass # recorded in CP0; the PC is at the handler, or the program stopped

        delta = self.current_delta
        self.current_delta = None
        if delta is None:
            return False
        if instruction is not None:
            record = self.retired = delta["record"] = RetireRecord(
                pc_before & MASK32, instruction, self.pc, self._last_taken, mem=self._last_mem)
            if self.state != "input_wait":
                self._complete_record(record, delta)
            delta["timing"] = self.timing.record(record)
            if not self.exec_trace_truncated:
                if delta["blocks"]:
                    # Replaying needs no syscall data, and a loop reading a file would fill the memory with it
                    record = RetireRecord(record.pc, instruction, record.next_pc)
                self.exec_trace.append(record)
                if len(self.exec_trace) > MAX_RETAINED_TRACE:
                    self.exec_trace_truncated = True
                    self.exec_trace = []
        self.history.append(delta)
        return True

    def _clear_effects(self):
        """Forgets the last instruction's effects that the undo delta does not keep."""
        self._last_mem = None       # (address, size, is_write, data)
        self._last_taken = False
        self._last_trap = None      # exception code
        self._last_fcc = None
        self._last_env = {}         # what a syscall reports of itself: in, rejected, brk
        self.coproc0.written.clear()

    def _complete_record(self, record, delta):
        """Fills in what the instruction did, from its undo delta and the state it left."""
        record.next_pc = self.pc & MASK32
        written = delta["registers_modified"]
        if written:
            registers = self.registers
            record.gpr = tuple([(n, registers[n]) for n in (sorted(written) if len(written) > 1 else written)])
        written = delta["fpu_modified"]
        if written:
            registers = self.fpu.registers
            record.fpr = tuple([(n, registers[n]) for n in sorted(written)])
        if delta["hi_w"]:
            record.hi = self.hi
        if delta["lo_w"]:
            record.lo = self.lo
        record.fcc = self._last_fcc
        if self.coproc0.written:
            record.cp0 = tuple([(n, self.coproc0.registers[n]) for n in sorted(self.coproc0.written)])
        record.trap = self._last_trap
        env = self._last_env
        if delta["printed"]:    # Only the console adds text while an input line is taken in
            env["echo" if "in" in env else "out"] = delta["printed"]
        if delta["blocks"]:
            env["mem"] = tuple((start, bytes(self.memory[start + i] for i in range(len(old))))
                               for start, old in delta["blocks"])
        record.env = env or None
        if self.state in ("finished", "error"):
            record.halt = self.state

    def step_backward(self):
        """
        Pops the last state delta from history and restores the previous state.
        Returns the updated state dictionary.
        """
        if not self.history:
            logger.warning("Cannot step backward, history is empty.")
            return self.get_state()

        delta = self.history.pop()
        self.pc = delta["pc"]
        self.state = delta["state"]
        self.hi = delta["hi"]
        self.lo = delta["lo"]
        if delta["printed"]:
            shown = delta["dropped"] + self.persistent_output
            self.persistent_output = shown[:len(shown) - len(delta["printed"])]
            self.output_dropped -= len(delta["dropped"])
        self.exit_code = delta["exit_code"]
        self.termination_reason = delta["termination_reason"]
        self.error_message = delta.get("error_message")
        self.input_needed = delta.get("input_needed", False)
        self.steps_executed = delta.get("steps", self.steps_executed)
        self.program_break = delta.get("program_break", self.program_break)

        for reg_index, old_val in delta["registers_modified"].items():
            self.registers[reg_index] = old_val

        for addr, old_val in delta["memory_modified"].items():
            self.memory[addr] = old_val

        for start, old in reversed(delta["blocks"]):
            self.memory.update(zip(range(start, start + len(old)), old))

        for reg_index, old_val in delta.get("fpu_modified", {}).items():
            self.fpu.registers[reg_index] = old_val
        if "fcc" in delta:
            self.fpu.fcc = delta["fcc"]
        if "cp0" in delta:
            self.coproc0.registers = dict(delta["cp0"])
        if "files" in delta:
            self.vfs.restore(delta["files"])

        if delta.get("timing") is not None:
            self.timing.undo(delta["timing"])
            if not self.exec_trace_truncated and self.exec_trace:
                self.exec_trace.pop()
        self.retired = None

        # Ensure simulator is in a ready state
        if self.state in ["running", "input_wait"]:
            self.state = "paused"

        return self.get_state()

    def fetch(self):
        pc = self.pc & MASK32
        instr_index = self.instruction_map.get(pc) if pc % 4 == 0 else None
        if instr_index is not None:
            return self.instructions[instr_index]

        if pc % 4 == 0 and _within(FETCHABLE, pc):
            # Inside a text segment but past the loaded code (MARS: "dropped off bottom")
            self.state = "finished"
            self.exit_code = 0
            self.termination_reason = "Execution ran off the end of the program."
            logger.info(self.termination_reason)
        else:
            # Outside the text segments or unaligned: MARS stops with this message, recording an
            # address error on fetch without running a handler.
            self._last_trap = EXC_ADEL
            self.coproc0.trigger_exception(EXC_ADEL, pc, pc)
            self._runtime_error(f"invalid program counter value: 0x{pc:08x}")
        return None

    def decode(self, instruction):
        return {
            'opcode': (instruction >> 26) & 0x3F,
            'rs': (instruction >> 21) & 0x1F,
            'rt': (instruction >> 16) & 0x1F,
            'rd': (instruction >> 11) & 0x1F,
            'shamt': (instruction >> 6) & 0x1F,
            'funct': instruction & 0x3F,
            'imm': instruction & 0xFFFF,
            'imm_signed': self._sign_extend_imm(instruction & 0xFFFF, 16),
            'addr': instruction & 0x03FFFFFF,
            'instruction': instruction
        }

    def execute(self, decoded):
        """Runs one decoded instruction through its semantic function (backend/isa/mips32/semantics.py),
        then moves the PC on: to the target the function returns, or to PC + 4."""
        instruction = decoded['instruction']

        pc_next = self.pc + 4
        self.output_buffer = ""
        self.error_message = None
        branch_taken = False
        self.steps_executed += 1
        self.coproc0.tick() # CP0 Count advances once per executed instruction

        prev_pc = self.pc

        try:
            semantic = _SEMANTIC_CACHE.get(instruction)
            if semantic is None:
                index = codec.lookup(DECODE, instruction)
                semantic = DISPATCH[index] if index is not None else unimplemented
                if len(_SEMANTIC_CACHE) >= CACHE_LIMIT:
                    _SEMANTIC_CACHE.clear()
                _SEMANTIC_CACHE[instruction] = semantic
            target = semantic(self, decoded)
            if target is not None:
                pc_next = target
                branch_taken = True

            self._last_taken = branch_taken
            self.registers[0] = 0
            if self.state not in ["error", "finished", "input_wait"]:
                self.pc = pc_next & MASK32
                if self.state != "running":
                     self.state = "paused"

        except HardwareException:
             pass # recorded in CP0 by _raise_exception
        except AddressError as e:
             self.pc = prev_pc
             self._raise_exception(EXC_ADEL if e.is_read else EXC_ADES, str(e), bad_vaddr=e.address)
        except Exception as e:
             self._runtime_error(f"Runtime exception: {e}")
             logger.error(f"Runtime exception at PC 0x{prev_pc:08x}", exc_info=True)
             self.pc = prev_pc

    # --- FPU helpers ---

    def _set_fpr(self, reg_index, bits):
        """Writes a raw 32-bit pattern to an FP register, recording the old value for undo."""
        reg_index &= 31
        if self.current_delta is not None and reg_index not in self.current_delta["fpu_modified"]:
            self.current_delta["fpu_modified"][reg_index] = self.fpu.registers[reg_index]
        self.fpu.registers[reg_index] = bits & MASK32

    def _fpr_single(self, reg):
        return bits_to_float32(self.fpu.registers[reg])

    def _fpr_double(self, reg):
        return bits_to_double(self.fpu.registers[reg] | (self.fpu.registers[reg + 1] << 32))

    def _set_fpr_double(self, reg, value):
        bits = double_to_bits64(value)
        self._set_fpr(reg, bits & MASK32)
        self._set_fpr(reg + 1, bits >> 32)

    def _set_fcc(self, value):
        """Writes the FP condition flag (the undo delta always holds the old one)."""
        self.fpu.fcc = self._last_fcc = value

    # --- Register helpers ---

    def _set_register(self, reg_index, value):
        """Internal helper to set a register value, ensuring $zero ($0) is ignored and value is 32-bit."""
        if 0 < reg_index < 32:
             unsigned_value = value & 0xFFFFFFFF # Mask to 32 bits
             if self.current_delta is not None and reg_index not in self.current_delta["registers_modified"]:
                 self.current_delta["registers_modified"][reg_index] = self.registers[reg_index]
             self.registers[reg_index] = unsigned_value
        elif reg_index == 0: pass # Ignore writes to $zero
        else: logger.error(f"Attempted to write to invalid register index {reg_index}")

    def _set_hi(self, value):
        self.hi = value & MASK32
        if self.current_delta is not None:
            self.current_delta["hi_w"] = True

    def _set_lo(self, value):
        self.lo = value & MASK32
        if self.current_delta is not None:
            self.current_delta["lo_w"] = True

    def _unimplemented_instruction(self, instruction, kind, **fields):
        detail = ", ".join(f"{k}=0x{v:02x}" for k, v in fields.items())
        self._raise_exception(EXC_RI, f"unimplemented {kind} instruction 0x{instruction:08x}" + (f" ({detail})" if detail else ""))

    def _raise_exception(self, exc_code, message, bad_vaddr=None):
        """Records an exception in CP0 as MARS does: Cause.ExcCode, EPC (the faulting instruction),
        Status.EXL and, for address errors, BadVAddr. If an instruction is loaded at the exception
        vector, execution continues there; otherwise the program stops with MARS's message and the
        PC stays on the faulting instruction. Always raises HardwareException to end execute()."""
        epc = self.pc & MASK32
        self._last_trap = exc_code
        self.coproc0.trigger_exception(exc_code, epc, bad_vaddr)
        if EXCEPTION_VECTOR in self.instruction_map:
            logger.info(f"Exception {exc_code} at 0x{epc:08x}: {message}; continuing at the handler")
            self.pc = EXCEPTION_VECTOR
            if self.state == "loaded": self.state = "paused"
        else:
            self._runtime_error(f"Runtime exception at 0x{epc:08x}: {message}")
        raise HardwareException()

    def _runtime_error(self, message):
        """Sets the simulator state to error."""
        self.state = "error"
        self.error_message = message
        logger.error(f"Runtime Error at PC 0x{self.pc:08x}: {message}")

    def _files(self):
        """The file system, about to change: keeps a copy in the undo delta first."""
        if self.current_delta is not None:
            self.current_delta.setdefault("files", self.vfs.snapshot())
        return self.vfs

    def _store_bytes(self, address, data):
        """Stores a syscall's data byte by byte, with one undo entry for the whole block. Raises
        AddressError at the first bad address, after storing the bytes before it."""
        stored = 0
        try:
            for stored in range(len(data)):
                self._check_address(address + stored, 1, is_read=False)
            stored = len(data)
        finally:
            old = bytes(self.memory.get(address + i, 0) for i in range(stored))
            self.memory.update(zip(range(address, address + stored), data))
            if self.current_delta is not None and stored:
                self.current_delta["blocks"].append((address, old))
                self.current_delta["mem_writes"] += [
                    {"addr": address + i, "size": 1, "old": old[i], "new": data[i]}
                    for i in range(min(stored, SHOWN_WRITES))]

    def _read_c_string(self, address, into):
        """Appends the bytes from address up to a NUL to the bytearray `into`. Raises AddressError when
        the string runs out of its segment; `into` then holds the bytes before that."""
        while True:
            self._check_address(address, 1)
            byte = self.memory.get(address, 0)
            if byte == 0:
                return
            into.append(byte)
            address += 1

    def _execute_syscall(self):
        """Handles MIPS syscalls based on $v0. Returns next PC."""
        syscall_code = self.registers[SYSCALL_NUMBER]
        pc_next = self.pc + 4 # Default: PC advances after syscall

        logger.debug(f"Syscall triggered: code={syscall_code}")

        try:
            if syscall_code == 1: # print_int ($a0)
                val_to_print = to_signed_32(self.registers[4])
                output_str = str(val_to_print); self._print(output_str)
                logger.info(f"Syscall print_int: {val_to_print}")
            elif syscall_code == 2: # print_float ($f12)
                self._print(format_float32(self.fpu.registers[12]))
            elif syscall_code == 3: # print_double ($f12/$f13)
                self._print(format_double(self.fpu.registers[12] | (self.fpu.registers[13] << 32)))
            elif syscall_code == 4: # print_string (address in $a0)
                 # No length limit, as in MARS: a string with no NUL runs into an address error at the
                 # end of its segment, after the characters before it are printed
                 string_bytes = bytearray()
                 try:
                     self._read_c_string(self.registers[4], string_bytes)
                 finally:
                     self._print(string_bytes.decode('latin-1')) # one character per byte, as print_char
            elif syscall_code in (5, 6, 7, 12): # read_int / read_float / read_double / read_char
                 logger.info(f"Syscall {syscall_code}: Waiting for {INPUT_SYSCALLS[syscall_code]} input.")
                 self.state = "input_wait"; self.input_needed = True; pc_next = self.pc # Halt PC
            elif syscall_code == 8: # read_string (addr in $a0, len in $a1)
                 logger.info(f"Syscall read_string: Waiting for input (buffer @ 0x{self.registers[4]:08x}, max len {self.registers[5]}).")
                 self.state = "input_wait"; self.input_needed = True; pc_next = self.pc # Halt PC
            elif syscall_code == 9: # sbrk (allocate heap memory, amount in $a0)
                 amount = to_signed_32(self.registers[4])
                 logger.info(f"Syscall sbrk: Requesting {amount} bytes.")
                 # Round the new break up to a word boundary, as MARS does, so the next block is aligned too
                 new_break = _word_align(self.program_break + amount)
                 if amount < 0:
                     self._raise_exception(EXC_SYSCALL, f"request ({amount}) is negative heap amount (syscall 9)")
                 if new_break >= DATA_SEGMENT_LIMIT:
                     self._raise_exception(EXC_SYSCALL, f"request ({amount}) exceeds available heap storage (syscall 9)")
                 self._set_register(2, self.program_break) # $v0 = start of the new block
                 self.program_break = self._last_env["brk"] = new_break
            elif syscall_code == 10: # exit
                 self.state = "finished"; self.exit_code = 0; self.termination_reason = "Program exited via syscall 10."
                 logger.info(self.termination_reason); pc_next = self.pc # Stop PC
            elif syscall_code == 11: # print_char ($a0)
                 char_val = self.registers[4] & 0xFF # Lower byte
                 output_char = chr(char_val); self._print(output_char)
                 logger.info(f"Syscall print_char: '{output_char}' (ASCII {char_val})")
            elif syscall_code == 17: # exit2 (with exit code in $a0)
                 self.state = "finished"; self.exit_code = to_signed_32(self.registers[4])
                 self.termination_reason = f"Program exited via syscall 17 with code {self.exit_code}."
                 logger.info(self.termination_reason); pc_next = self.pc # Stop PC
            elif syscall_code == 13: # open (filename in $a0, flags in $a1; MARS ignores the mode in $a2)
                 name = bytearray()
                 self._read_c_string(self.registers[4], name)
                 self._set_register(2, self._files().open(name.decode('latin-1'), self.registers[5]))
            elif syscall_code in (14, 15) and to_signed_32(self.registers[6]) < 0:
                 self._set_register(2, -1) # no such length; MARS itself crashes here
            elif syscall_code == 14 and self.registers[4] == STDIN and self.registers[6] and not self.vfs.stdin:
                 # The last console line has been used up: ask for another
                 self.state = "input_wait"; self.input_needed = True; pc_next = self.pc # Halt PC
            elif syscall_code == 14: # read (fd in $a0, buffer in $a1, length in $a2)
                 data = self._files().read(self.registers[4], self.registers[6])
                 self._set_register(2, -1 if data is None else len(data))
                 self._store_bytes(self.registers[5], data or b"")
            elif syscall_code == 15: # write (fd in $a0, buffer in $a1, length in $a2)
                 fd, buf = self.registers[4], self.registers[5]
                 data = bytearray()
                 for i in range(self.registers[6]):
                     self._check_address(buf + i, 1)
                     data.append(self.memory.get(buf + i, 0))
                 written = self._files().write(fd, bytes(data))
                 if fd in (STDOUT, STDERR):
                     self._print(data.decode('latin-1'))
                 self._set_register(2, written)
            elif syscall_code == 16: # close (fd in $a0); returns nothing, as in MARS
                 self._files().close(self.registers[4])
            else:
                 self._raise_exception(EXC_SYSCALL, f"invalid or unimplemented syscall service: {syscall_code}")

        except (AddressError, HardwareException):
             raise # handled by execute() as an exception, as MARS does
        except KeyError: # Should not happen with defaultdict
             self._runtime_error(f"Syscall accessed potentially invalid memory address")
             pc_next = self.pc # Stop PC
        except Exception as e:
             self._runtime_error(f"Error during syscall {syscall_code}: {e}")
             pc_next = self.pc # Stop PC

        return pc_next # Return the calculated next PC value

    def _print(self, text):
        """Adds text to the console. When that has more than CONSOLE_LIMIT characters, the oldest go until
        nine tenths are left, as in MARS, which keeps ten times as many."""
        shown = self.persistent_output + text
        extra = len(shown) - CONSOLE_LIMIT * 9 // 10 if len(shown) > CONSOLE_LIMIT else 0
        self.persistent_output = shown[extra:]
        self.output_dropped += extra
        delta = self.current_delta
        if delta is not None:
            delta["printed"] += text
            delta["dropped"] += shown[:extra]

    def provide_input(self, input_data):
        """Provides input data to the simulator when it's waiting.
        Effects are recorded into the pending syscall's history entry so step_backward undoes them."""
        if self.state != "input_wait" or not self.input_needed:
            logger.warning("Provide_input called when simulator was not waiting for input.")
            return False # Indicate input was not processed

        delta = self.current_delta = self.history[-1]
        try:
            taken = self._provide_input(input_data)
        finally:
            self.current_delta = None
        if self.state == "input_wait":
            self._last_env.setdefault("rejected", []).append(input_data)
        else:
            self._last_env["in"] = input_data
            self._complete_record(delta["record"], delta)
        return taken

    def _provide_input(self, input_data):
        syscall_code = self.registers[SYSCALL_NUMBER] # Check which syscall was waiting
        success = False
        try:
            if syscall_code == 5: # read_int
                value = _parse_int_input(input_data.strip(_TRIMMED))
                if not (-(1 << 31) <= value < (1 << 31)):
                    raise RejectedInput(f"{value} does not fit in 32 bits. Enter an integer from {-(1 << 31)} to {(1 << 31) - 1}.")
                self._set_register(2, value) # Store result in $v0
                self._print(input_data.strip(_TRIMMED) + "\n") # Echo input
                success = True
                logger.info(f"Syscall read_int: Received '{input_data}', stored {value} in $v0.")
            elif syscall_code == 6: # read_float -> $f0
                value = _parse_float_input(input_data.strip(_TRIMMED))
                self._set_fpr(0, float_to_bits32(value))
                self._print(input_data.strip(_TRIMMED) + "\n")
                success = True
            elif syscall_code == 7: # read_double -> $f0/$f1
                value = _parse_float_input(input_data.strip(_TRIMMED))
                self._set_fpr_double(0, value)
                self._print(input_data.strip(_TRIMMED) + "\n")
                success = True
            elif syscall_code == 12: # read_char -> $v0
                if not input_data:
                    raise RejectedInput("Enter a character.")
                self._set_register(2, ord(input_data[0]) & 0xFF)
                self._print(input_data[0])
                success = True
            elif syscall_code == 8: # read_string
                 # As MARS: at most $a1 - 1 characters, then a newline if there is room, then a NUL.
                 # With $a1 = 1 only the NUL is stored; with $a1 <= 0, nothing.
                 buffer_addr = self.registers[4]
                 room = to_signed_32(self.registers[5]) - 1
                 text = input_data[:max(room, 0)]
                 stored = text + ("\n" if len(text) < room else "") + ("\0" if room >= 0 else "")
                 self._print(input_data + "\n") # Echo the line as typed
                 logger.info(f"Syscall read_string: Received '{input_data}', storing {stored!r}")
                 self._store_bytes(buffer_addr, bytes(ord(char) & 0xFF for char in stored))
                 success = True
            elif syscall_code == 14: # read from descriptor 0: up to $a2 bytes of the line and its
                 # newline; the next reads get the rest
                 files = self._files()
                 files.stdin = bytes(ord(char) & 0xFF for char in input_data + "\n")   # as read_string stores it
                 data = files.read(STDIN, self.registers[6])
                 self._print(input_data + "\n")
                 self._set_register(2, len(data))
                 self._store_bytes(self.registers[5], data)
                 success = True
            else:
                 logger.error(f"Provide_input called while waiting, but syscall code {syscall_code} is not a read syscall.")
                 self.error_message = f"Input provided for non-input syscall {syscall_code}"

            if success:
                 self.input_needed = False
                 self.state = "paused" # Ready for next step
                 self.pc += 4 # Advance PC past the syscall instruction
                 self.error_message = None # Clear any previous input format error message
                 return True # Indicate input was successfully processed

        except ValueError as e: # Catch parsing errors (e.g., int("abc"))
            logger.error(f"Invalid input provided for syscall {syscall_code}: '{input_data}'. Error: {e}")
            expected = INPUT_EXPECTED.get(syscall_code, "valid input")
            shown = input_data.strip(_TRIMMED)
            if isinstance(e, RejectedInput): self.error_message = str(e)
            elif shown: self.error_message = f'"{shown}" is not {expected}. Enter {expected}.'
            else: self.error_message = f"Enter {expected}."
            # $v0 still holds the syscall code, so the read stays pending and a retry can complete it
            self.input_needed = True # Still need input
            self.state = "input_wait" # Remain waiting
            return False # Indicate input was NOT successfully processed
        except AddressError as e: # read_string into a bad buffer: an exception on the syscall, as in MARS
            self.input_needed = False
            self.state = "paused" # if a handler is loaded, execution continues there
            try:
                self._raise_exception(EXC_ADES, str(e), bad_vaddr=e.address)
            except HardwareException:
                return True # the input was taken; the program faulted
        except Exception as e:
            self._runtime_error(f"Error processing provided input for syscall {syscall_code}: {e}")
            return False # Indicate input processing failed

        return False

    # --- Run loop ---

    def prepare_run(self):
        """Switches to 'running' if the program can run. Returns False otherwise."""
        if self.state not in ["loaded", "paused"]:
            logger.warning(f"Cannot run, simulator state is '{self.state}'")
            return False
        self.state = "running"
        self.pause_requested = False
        return True

    def _watch_or_break_hit(self):
        if self.history and self.watchpoints:
            last_delta = self.history[-1]
            for addr in last_delta["memory_modified"]:
                if addr in self.watchpoints:
                    logger.info(f"Watchpoint hit at memory address 0x{addr:08x}")
                    return True
            for start, old in last_delta["blocks"]:
                if any(start <= addr < start + len(old) for addr in self.watchpoints):
                    logger.info(f"Watchpoint hit in the block stored at 0x{start:08x}")
                    return True
            for reg in last_delta["registers_modified"]:
                if reg in self.watchpoints:
                    logger.info(f"Watchpoint hit at register ${reg}")
                    return True
        if self.pc in self.breakpoints:
            logger.info(f"Breakpoint hit at PC 0x{self.pc:08x}")
            return True
        return False

    def yield_state(self, step_limit=MAX_STEPS, min_interval=None, clock=time.monotonic,
                    idle_interval=None, prepared=False):
        """Generator that runs the program and yields simulator states.

        min_interval=None: yield after every instruction.
        min_interval=<seconds>: yield at most once per interval while running, and always
        yield the final state (paused / finished / error / input_wait / breakpoint).
        idle_interval=<seconds>: also yield None about that often, so the caller can serve
        other requests (e.g. a pause request) during a long run.
        prepared=True: prepare_run() was already called by the caller."""
        if not prepared:
            if not self.prepare_run():
                yield self.get_state()
                return
        elif self.state != "running":
            yield self.get_state()
            return

        throttled = min_interval is not None
        steps_taken_this_run = 0
        last_emit = last_idle = clock()

        while steps_taken_this_run < step_limit:
            if self.state != "running":
                if throttled:
                    yield self.get_state()
                return
            if self.pause_requested:
                self.state = "paused"
                self.pause_requested = False
                yield self.get_state()
                return

            self.retire_next()
            steps_taken_this_run += 1

            if self.state == "running" and self._watch_or_break_hit():
                self.state = "paused"

            if self.state != "running":
                yield self.get_state()
                return

            if not throttled:
                yield self.get_state()
            else:
                now = clock()
                if now - last_emit >= min_interval:
                    last_emit = now
                    yield self.get_state()
                if idle_interval is not None and now - last_idle >= idle_interval:
                    yield None
                    last_idle = clock()

        if steps_taken_this_run >= step_limit and self.state == "running":
            self.state = "paused"
            self.error_message = f"Run stopped: Maximum simulation steps ({step_limit}) exceeded."
            logger.warning(self.error_message)
            yield self.get_state()

    def run(self, step_limit=MAX_STEPS):
        """Runs the simulation continuously until pause, finish, error, etc."""
        last_state = None
        for state in self.yield_state(step_limit, min_interval=float('inf')):
            last_state = state
        return last_state if last_state is not None else self.get_state()

    def request_pause(self):
        """Signals the run loop to pause at the next convenient point."""
        if self.state == "running":
            self.pause_requested = True
            logger.info("Pause requested for running simulation.")

    # --- State ---

    def _last_change(self):
        if not self.history:
            return {"pc_from": None, "registers": [], "old_registers": {}, "fpu": [],
                    "hi": False, "lo": False, "memory": []}
        d = self.history[-1]
        regs = sorted(d["registers_modified"])
        return {
            "pc_from": d["pc"],
            "registers": regs,
            "old_registers": {str(r): d["registers_modified"][r] for r in regs},
            "fpu": sorted(d.get("fpu_modified", {})),
            "hi": bool(d.get("hi_w", False)),
            "lo": bool(d.get("lo_w", False)),
            "memory": [dict(m) for m in d.get("mem_writes", [])[:SHOWN_WRITES]],
        }

    def get_state(self):
        """Returns a dictionary representing the current state of the simulator."""
        # --- Prepare Memory View ---
        mem_view = {}
        MAX_MEM_WORDS = 256 # Limit total words shown
        # Define desired view ranges, limit sizes
        data_view_start = self.data_base
        data_view_end_desired = min(self.data_base + 256, _word_align(self.data_base + len(self.data_segment)) + 128)
        data_view_end = min(data_view_end_desired, data_view_start + (MAX_MEM_WORDS // 2) * 4)
        stack_view_top = STACK_START + 4
        sp_val = self.registers[STACK_POINTER]
        # Calculate stack bottom safely
        if sp_val <= 0 or sp_val > STACK_START + 4: stack_view_bottom_desired = STACK_START - 128
        else: stack_view_bottom_desired = sp_val - 128
        stack_view_bottom = max(0, stack_view_bottom_desired)
        stack_view_bottom = min(stack_view_bottom, stack_view_top)
        if (stack_view_top - stack_view_bottom) // 4 > (MAX_MEM_WORDS // 2):
             stack_view_bottom = stack_view_top - (MAX_MEM_WORDS // 2) * 4
             stack_view_bottom = max(0, stack_view_bottom)

        # Add data segment view words (aligned)
        word_count = 0
        for addr in range(data_view_start, data_view_end, 4):
             if addr % 4 == 0 :
                # Reading memory might fail, handle gracefully
                try: mem_view[addr] = self.read_memory_unsigned(addr, 4)
                except: mem_view[addr] = 0 # Default on error?
                word_count += 1
                if word_count >= (MAX_MEM_WORDS // 2): break

        # Add stack view words (aligned)
        stack_word_count = 0
        max_stack_words = MAX_MEM_WORDS - word_count
        addr_range = range(stack_view_bottom, stack_view_top, 4)
        for addr in addr_range:
             if addr % 4 == 0 and addr >= 0 and addr < 0x80000000 and stack_word_count < max_stack_words:
                 if addr not in mem_view:
                      try: mem_view[addr] = self.read_memory_unsigned(addr, 4)
                      except: mem_view[addr] = 0
                      stack_word_count += 1
             if stack_word_count >= max_stack_words: break

        # --- Return State Dictionary ---
        state_data = {
            "pc": self.pc,
            "registers": self.registers[:], # Return a copy
            "hi": self.hi,
            "lo": self.lo,
            "state": self.state,
            "error": self.error_message,
            "exit_code": self.exit_code,
            "output": self.persistent_output, # What the console shows
            "output_dropped": self.output_dropped, # Characters before that which are no longer kept
            "input_needed": self.input_needed,
            "memory_view": mem_view,
            "steps": self.steps_executed,
            "history_depth": len(self.history),
            "input_kind": INPUT_SYSCALLS.get(self.registers[SYSCALL_NUMBER]) if self.state == "input_wait" else None,
            "last_change": self._last_change(),
            "cp0": self.coproc0.to_dict(),
            "fpu": {"registers": [r & MASK32 for r in self.fpu.registers], "fcc": bool(self.fpu.fcc)},
        }
        timing_view = self.timing.view()
        state_data["pipeline"] = timing_view["pipeline"]
        state_data["stats"] = timing_view["stats"]
        state_data["cache"] = timing_view["cache"]
        state_data["config"] = copy.deepcopy(self.config)
        # Add termination reason only if finished
        if self.state == "finished":
            state_data["termination_reason"] = self.termination_reason

        return state_data

# --- End MipsSimulator Class ---
