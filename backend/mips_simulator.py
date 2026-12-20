# backend/mips_simulator.py
import copy
import logging
import math
from decimal import Decimal, ROUND_HALF_EVEN
import struct # For packing/unpacking bytes to/from byte representations
import time # For run loop timing/throttling
from collections import defaultdict, deque # defaultdict for efficient sparse memory representation
from backend.mips_coproc0 import MipsCoproc0
from backend.mips_fpu import MipsFPU
from backend.mips_consts import COP1_REV, ERET_WORD, float_to_bits32, double_to_bits64
from backend.timing_model import TimingModel, default_config, merge_config, ConfigError  # noqa: F401 (re-exported)

class AddressError(Exception):
    """A load or store the memory system rejects (MIPS address error: exception 4 on load, 5 on store)."""
    def __init__(self, address, is_read, message):
        self.address = address & 0xFFFFFFFF
        self.is_read = is_read
        super().__init__(message)

class HardwareException(Exception):
    """Raised internally once an exception has been recorded in CP0; execute() stops at it."""
    pass

# Set up logger for this module
logger = logging.getLogger(__name__)

# Define common memory region start addresses (MIPS convention)
TEXT_START = 0x00400000
DATA_START = 0x10010000
STACK_START = 0x7ffffffc # Stack grows downwards from just below 0x80000000
# Text segments, as in MARS: a PC inside one with no instruction there means the program ran off its end
TEXT_LIMIT = 0x10000000
KTEXT_START, KTEXT_LIMIT = 0x80000000, 0x90000000
EXCEPTION_VECTOR = 0x80000180
# Cause.ExcCode values (the numbers MARS uses)
EXC_ADEL, EXC_ADES, EXC_SYSCALL, EXC_BREAK, EXC_RI, EXC_OV = 4, 5, 8, 9, 10, 12
MAX_STEPS = 1000000 # Safety limit for run loop to prevent accidental infinite loops
MASK32 = 0xFFFFFFFF
# Executed-instruction records retained (since load) so a config change can be replayed.
MAX_RETAINED_TRACE = 200000
HISTORY_DEPTH = 1000

# Syscall code -> kind of input the pending read syscall wants
INPUT_SYSCALLS = {5: "int", 6: "float", 7: "double", 8: "string", 12: "char"}
# What each read syscall accepts, for the message shown when input is rejected
INPUT_EXPECTED = {5: "an integer", 6: "a number", 7: "a number", 12: "a character"}


class RejectedInput(ValueError):
    """Input a read syscall cannot accept; the message is shown to the learner as is."""


def _word_align(address):
    """Rounds an address up to the next multiple of 4."""
    return (address + 3) & ~3


def _signed_bits(value, bits):
    """Low `bits` of value interpreted as a signed integer (for packing into memory)."""
    value &= (1 << bits) - 1
    return value - (1 << bits) if value >> (bits - 1) else value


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
    text = repr(value)
    for precision in range(1, 10):
        candidate = '%.*g' % (precision, value)
        if bits_to_float32(float_to_bits32(float(candidate))) == value:
            text = candidate
            break
    return _java_text(value, text, lambda t: bits_to_float32(float_to_bits32(float(t))) == value)


def format_double(bits64):
    """A double-precision value as MARS prints it."""
    value = bits_to_double(bits64)
    return _format_special(value) or _java_text(value, repr(value), lambda t: float(t) == value)


def _float_to_word(value):
    """cvt.w.*: round to nearest (ties to even); NaN/inf/out of range -> 0x7FFFFFFF."""
    if math.isnan(value) or math.isinf(value):
        return 0x7FFFFFFF
    result = int(round(value))
    if not (-(1 << 31) <= result < (1 << 31)):
        return 0x7FFFFFFF
    return result & MASK32


class MipsSimulator:
    """
    Simulates the execution of MIPS R3000 instructions.
    Manages registers, memory, and program counter.
    Handles a common subset of instructions and syscalls.
    """
    def __init__(self):
        """Initializes the simulator."""
        self.config = default_config()
        self.config_pending = False
        self.reset()

    def reset(self):
        """Resets the simulator to its initial state before loading a program."""
        from backend.vfs import VirtualFileSystem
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
        self.persistent_output = "" # Accumulates output across steps
        self.output_buffer = ""     # Per-step output (used by get_state)
        self.input_needed = False   # Flag set when a read syscall is encountered
        self.input_buffer = ""      # Buffer to hold input provided by external source (e.g., frontend)

        # Heap simulation for sbrk syscall
        # program_break marks the end of the allocated data/heap area
        self.program_break = DATA_START # Initially set, updated after loading data

        # For run loop control
        self.steps_executed = 0
        self.pause_requested = False

        # Timing model (pipeline + caches) and the trace that feeds it
        self.timing = TimingModel(self.config, peek_word=self._peek_word)
        self.config_pending = False
        self.exec_trace = []
        self.exec_trace_truncated = False
        self._last_mem = None
        self._last_taken = False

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
        """Raises AddressError for an access MARS rejects: below the text segment (a null pointer, say)
        or not aligned to its size. Messages follow MARS."""
        addr = address & MASK32
        store = "" if is_read else "store "
        if addr < TEXT_START:
            raise AddressError(addr, is_read, f"{store}address out of range 0x{addr:08x}")
        if num_bytes in (2, 4) and addr % num_bytes:
            unit = "word" if num_bytes == 4 else "halfword"
            raise AddressError(addr, is_read, f"{store}address not aligned on {unit} boundary 0x{addr:08x}")
        return True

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
        """Loads assembled code (list of hex strings) and data (hex string) into the simulator.
        entry_point: the address to start at (the assembler's entry_point, i.e. a global main);
        None starts at the first instruction."""
        self.reset() # Ensure clean state
        self.text_base = base_text
        self.data_base = base_data
        self.pc = self.text_base # Set initial PC
        self.instruction_map = {}
        self.text_segment = bytearray()

        logger.info(f"Loading program. Text base: 0x{base_text:08x}, Data base: 0x{base_data:08x}")

        # Load instructions into instruction list and memory
        current_addr = self.text_base
        try:
            for i, hex_code in enumerate(machine_code_hex):
                if not hex_code: continue
                hex_code_clean = hex_code if hex_code.startswith('0x') else '0x' + hex_code
                int_code = int(hex_code_clean, 16)
                self.instructions.append(int_code)
                self.instruction_map[current_addr] = len(self.instructions) - 1
                instr_bytes = int_code.to_bytes(4, byteorder='little', signed=False) # Store as unsigned bytes
                for j in range(4):
                    self.memory[current_addr + j] = instr_bytes[j]
                self.text_segment.extend(instr_bytes)
                current_addr += 4
            logger.info(f"Loaded {len(self.instructions)} instructions into text segment (0x{self.text_base:08x} - 0x{current_addr:08x}).")
        except ValueError as e:
            self.state = "error"
            self.error_message = f"Invalid machine code hex format during load: '{e}'"
            logger.error(self.error_message)
            return False

        # Load data segment into memory
        try:
            self.data_segment = bytearray.fromhex(data_segment_hex if data_segment_hex else '')
            current_addr = self.data_base
            for i in range(len(self.data_segment)):
                self.memory[current_addr + i] = self.data_segment[i]
            # The heap starts at the first word boundary after the data, so sbrk returns aligned addresses
            self.program_break = _word_align(self.data_base + len(self.data_segment))
            logger.info(f"Loaded {len(self.data_segment)} bytes into data segment (0x{self.data_base:08x} - 0x{self.program_break:08x}).")
        except ValueError as e:
            self.state = "error"
            self.error_message = f"Invalid data segment hex format during load: '{e}'"
            logger.error(self.error_message)
            return False

        if entry_point is not None:
            if (entry_point & MASK32) not in self.instruction_map:
                self.state = "error"
                self.error_message = f"Entry point 0x{entry_point & MASK32:08x} is not the address of a loaded instruction"
                logger.error(self.error_message)
                return False
            self.pc = entry_point & MASK32

        # Initialize stack pointer
        self.registers[29] = STACK_START # $sp

        self.state = "loaded" # Ready to run/step
        self.steps_executed = 0 # Reset step count
        self.pause_requested = False # Clear pause flag
        return True # Loading successful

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
        model = TimingModel(new_cfg, peek_word=self._peek_word)
        timing_deltas = [d for d in self.history if d.get("timing") is not None]
        n = len(self.exec_trace)
        start = max(0, n - len(timing_deltas))
        tokens = []
        for i, rec in enumerate(self.exec_trace):
            tok = model.record(*rec, want_undo=i >= start)
            if i >= start:
                tokens.append(tok)
        for delta, tok in zip(timing_deltas[len(timing_deltas) - len(tokens):], tokens):
            delta["timing"] = tok
        self.timing = model
        self.config_pending = False
        return {"replayed": True, "pending": False,
                "message": f"Config applied; replayed {n} executed instruction(s) through the new model."}

    # --- Simulation Control ---

    def step(self):
        """
        Executes a single MIPS instruction located at the current PC.
        Updates simulator state (PC, registers, memory, status).
        Returns the updated state dictionary.
        """
        self._step_internal()
        return self.get_state()

    def _step_internal(self):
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
            "persistent_output": self.persistent_output,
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
            "hi_w": False,
            "lo_w": False,
        }
        self._last_mem = None
        self._last_taken = False
        instruction = None

        try:
            instruction = self.fetch()
            if instruction is None:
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
            record = (pc_before, instruction, self._last_taken, self._last_mem)
            delta["timing"] = self.timing.record(*record)
            if not self.exec_trace_truncated:
                self.exec_trace.append(record)
                if len(self.exec_trace) > MAX_RETAINED_TRACE:
                    self.exec_trace_truncated = True
                    self.exec_trace = []
        self.history.append(delta)
        return True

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
        self.persistent_output = delta["persistent_output"]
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

        for reg_index, old_val in delta.get("fpu_modified", {}).items():
            self.fpu.registers[reg_index] = old_val
        if "fcc" in delta:
            self.fpu.fcc = delta["fcc"]
        if "cp0" in delta:
            self.coproc0.registers = dict(delta["cp0"])

        if delta.get("timing") is not None:
            self.timing.undo(delta["timing"])
            if not self.exec_trace_truncated and self.exec_trace:
                self.exec_trace.pop()

        # Ensure simulator is in a ready state
        if self.state in ["running", "input_wait"]:
            self.state = "paused"

        return self.get_state()

    def fetch(self):
        pc = self.pc & MASK32
        instr_index = self.instruction_map.get(pc) if pc % 4 == 0 else None
        if instr_index is not None:
            return self.instructions[instr_index]

        if pc % 4 == 0 and (TEXT_START <= pc < TEXT_LIMIT or KTEXT_START <= pc < KTEXT_LIMIT):
            # Inside a text segment but past the loaded code (MARS: "dropped off bottom")
            self.state = "finished"
            self.exit_code = 0
            self.termination_reason = "Execution ran off the end of the program."
            logger.info(self.termination_reason)
        else:
            # Outside the text segments or unaligned: MARS stops with this message, recording an
            # address error on fetch without running a handler.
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
        opcode = decoded['opcode']
        rs = decoded['rs']
        rt = decoded['rt']
        rd = decoded['rd']
        shamt = decoded['shamt']
        funct = decoded['funct']
        imm = decoded['imm']
        imm_signed = decoded['imm_signed']
        addr = decoded['addr']
        instruction = decoded['instruction']

        pc_next = self.pc + 4
        self.output_buffer = ""
        self.error_message = None
        branch_taken = False
        self.steps_executed += 1
        self.coproc0.tick() # CP0 Count advances once per executed instruction

        prev_pc = self.pc
        logger.debug(f"Step {self.steps_executed}: PC=0x{self.pc:08x}, Instr=0x{instruction:08x}, Opcode=0x{opcode:02x}")

        reg_rs_val = self.registers[rs]
        reg_rt_val = self.registers[rt]
        # No branch delay slots are simulated, so linking instructions return to PC+4 (as in MARS)
        link_addr = (self.pc + 4) & MASK32

        try:
            # --- R-Type Instructions (opcode == 0) ---
            if opcode == 0:
                if funct == 0x20: # add
                    result = reg_rs_val + reg_rt_val
                    if (reg_rs_val ^ result) & (reg_rt_val ^ result) & 0x80000000: self._raise_exception(EXC_OV, "arithmetic overflow")
                    else: self._set_register(rd, to_signed_32(result))
                elif funct == 0x21: self._set_register(rd, (reg_rs_val + reg_rt_val))
                elif funct == 0x22: # sub
                    result = reg_rs_val - reg_rt_val
                    if (reg_rs_val ^ reg_rt_val) & (reg_rs_val ^ result) & 0x80000000: self._raise_exception(EXC_OV, "arithmetic overflow")
                    else: self._set_register(rd, to_signed_32(result))
                elif funct == 0x23: self._set_register(rd, (reg_rs_val - reg_rt_val))
                elif funct == 0x24: self._set_register(rd, reg_rs_val & reg_rt_val)
                elif funct == 0x25: self._set_register(rd, reg_rs_val | reg_rt_val)
                elif funct == 0x26: self._set_register(rd, reg_rs_val ^ reg_rt_val)
                elif funct == 0x27: self._set_register(rd, ~(reg_rs_val | reg_rt_val))
                elif funct == 0x2a: self._set_register(rd, 1 if to_signed_32(reg_rs_val) < to_signed_32(reg_rt_val) else 0)
                elif funct == 0x2b: self._set_register(rd, 1 if (reg_rs_val & 0xFFFFFFFF) < (reg_rt_val & 0xFFFFFFFF) else 0)
                elif funct == 0x00:
                     if instruction != 0: self._set_register(rd, reg_rt_val << shamt)
                elif funct == 0x02: self._set_register(rd, (reg_rt_val & 0xFFFFFFFF) >> shamt)
                elif funct == 0x03: self._set_register(rd, to_signed_32(reg_rt_val) >> shamt)
                elif funct == 0x04: self._set_register(rd, reg_rt_val << (reg_rs_val & 0x1F))
                elif funct == 0x06: self._set_register(rd, (reg_rt_val & 0xFFFFFFFF) >> (reg_rs_val & 0x1F))
                elif funct == 0x07: self._set_register(rd, to_signed_32(reg_rt_val) >> (reg_rs_val & 0x1F))
                elif funct == 0x08: # jr
                     target_addr = reg_rs_val
                     if target_addr % 4 != 0:
                          self._raise_exception(EXC_ADEL, f"jump target not aligned on word boundary 0x{target_addr & MASK32:08x}", bad_vaddr=target_addr)
                     else: pc_next = target_addr; branch_taken = True
                elif funct == 0x09: # jalr
                     target_addr = reg_rs_val
                     if target_addr % 4 != 0:
                          self._raise_exception(EXC_ADEL, f"jump target not aligned on word boundary 0x{target_addr & MASK32:08x}", bad_vaddr=target_addr)
                     else:
                          dest_reg = rd if rd != 0 else 31
                          self._set_register(dest_reg, link_addr)
                          pc_next = target_addr; branch_taken = True
                elif funct == 0x10: self._set_register(rd, self.hi)
                elif funct == 0x11: self._set_hi(reg_rs_val)
                elif funct == 0x12: self._set_register(rd, self.lo)
                elif funct == 0x13: self._set_lo(reg_rs_val)
                elif funct == 0x18: # mult
                     result = to_signed_32(reg_rs_val) * to_signed_32(reg_rt_val)
                     self._set_lo(result & 0xFFFFFFFF); self._set_hi((result >> 32) & 0xFFFFFFFF)
                elif funct == 0x19: # multu
                     result = (reg_rs_val & 0xFFFFFFFF) * (reg_rt_val & 0xFFFFFFFF)
                     self._set_lo(result & 0xFFFFFFFF); self._set_hi((result >> 32) & 0xFFFFFFFF)
                elif funct == 0x1a: # div
                     rs_signed = to_signed_32(reg_rs_val); rt_signed = to_signed_32(reg_rt_val)
                     if rt_signed == 0: pass # no exception, as in MIPS and MARS: HI and LO keep their values
                     else:
                          # Truncate toward zero; remainder takes the sign of the dividend (MIPS semantics)
                          quotient = abs(rs_signed) // abs(rt_signed)
                          if (rs_signed < 0) != (rt_signed < 0): quotient = -quotient
                          remainder = rs_signed - quotient * rt_signed
                          self._set_lo(quotient & 0xFFFFFFFF); self._set_hi(remainder & 0xFFFFFFFF)
                elif funct == 0x1b: # divu
                     rs_unsigned = reg_rs_val & 0xFFFFFFFF; rt_unsigned = reg_rt_val & 0xFFFFFFFF
                     if rt_unsigned == 0: pass # no exception; HI and LO keep their values
                     else:
                          self._set_lo((rs_unsigned // rt_unsigned) & 0xFFFFFFFF)
                          self._set_hi((rs_unsigned % rt_unsigned) & 0xFFFFFFFF)
                elif funct == 0x0c: pc_next = self._execute_syscall()
                elif funct == 0x0d: # break
                     code = (instruction >> 6) & 0xFFFFF
                     self._raise_exception(EXC_BREAK, f"break instruction executed; code = {code}." if code else "break instruction executed; no code given.")
                else: self._unimplemented_instruction(instruction, "R-Type", funct=funct)

            # --- SPECIAL2: mul rd, rs, rt. rd and LO get the low 32 bits of the signed product, HI the
            # high 32 bits, as in MARS and SPIM (MIPS32 leaves HI and LO unpredictable) ---
            elif opcode == 0x1C:
                if funct == 0x02:
                    product = to_signed_32(reg_rs_val) * to_signed_32(reg_rt_val)
                    self._set_register(rd, product & MASK32)
                    self._set_hi((product >> 32) & MASK32)
                    self._set_lo(product & MASK32)
                else: self._unimplemented_instruction(instruction, "SPECIAL2", funct=funct)

            # --- J-Type ---
            elif opcode in [0x2, 0x3]:
                target_addr = (addr << 2) | (self.pc & 0xF0000000)
                if opcode == 0x3: self._set_register(31, link_addr)
                pc_next = target_addr; branch_taken = True

            # --- Branch Instructions ---
            elif opcode == 0x4:
                 if reg_rs_val == reg_rt_val: pc_next = self.pc + 4 + (imm_signed * 4); branch_taken = True
            elif opcode == 0x5:
                 if reg_rs_val != reg_rt_val: pc_next = self.pc + 4 + (imm_signed * 4); branch_taken = True
            elif opcode == 0x6:
                 if to_signed_32(reg_rs_val) <= 0: pc_next = self.pc + 4 + (imm_signed * 4); branch_taken = True
            elif opcode == 0x7:
                 if to_signed_32(reg_rs_val) > 0: pc_next = self.pc + 4 + (imm_signed * 4); branch_taken = True
            elif opcode == 0x1:
                 if rt == 0x0:
                     if to_signed_32(reg_rs_val) < 0: pc_next = self.pc + 4 + (imm_signed * 4); branch_taken = True
                 elif rt == 0x1:
                     if to_signed_32(reg_rs_val) >= 0: pc_next = self.pc + 4 + (imm_signed * 4); branch_taken = True
                 elif rt == 0x10:
                     if to_signed_32(reg_rs_val) < 0:
                         self._set_register(31, link_addr); pc_next = self.pc + 4 + (imm_signed * 4); branch_taken = True
                 elif rt == 0x11:
                     if to_signed_32(reg_rs_val) >= 0:
                         self._set_register(31, link_addr); pc_next = self.pc + 4 + (imm_signed * 4); branch_taken = True
                 else: self._unimplemented_instruction(instruction, "REGIMM", rt=rt)

            # --- Other I-Type Instructions ---
            elif opcode == 0x8:
                 result = reg_rs_val + imm_signed
                 if (reg_rs_val ^ result) & (imm_signed ^ result) & 0x80000000: self._raise_exception(EXC_OV, "arithmetic overflow")
                 else: self._set_register(rt, to_signed_32(result))
            elif opcode == 0x9: self._set_register(rt, reg_rs_val + imm_signed)
            elif opcode == 0xa: self._set_register(rt, 1 if to_signed_32(reg_rs_val) < imm_signed else 0)
            elif opcode == 0xb: self._set_register(rt, 1 if (reg_rs_val & 0xFFFFFFFF) < (imm_signed & 0xFFFFFFFF) else 0)
            elif opcode == 0xc: self._set_register(rt, reg_rs_val & imm)
            elif opcode == 0xd: self._set_register(rt, reg_rs_val | imm)
            elif opcode == 0xe: self._set_register(rt, reg_rs_val ^ imm)
            elif opcode == 0xf: self._set_register(rt, imm << 16)
            elif opcode in (0x20, 0x21, 0x23, 0x24, 0x25): # lb, lh, lw, lbu, lhu
                 size = {0x20: 1, 0x21: 2, 0x23: 4, 0x24: 1, 0x25: 2}[opcode]
                 mem_addr = (reg_rs_val + imm_signed) & MASK32
                 if opcode in (0x24, 0x25): value = self.read_memory_unsigned(mem_addr, size)
                 else: value = self.read_memory(mem_addr, size)
                 self._last_mem = (mem_addr, size, False)
                 if self.state != 'error': self._set_register(rt, value)
            elif opcode in (0x28, 0x29, 0x2b): # sb, sh, sw (store the low bits of rt)
                 size = {0x28: 1, 0x29: 2, 0x2b: 4}[opcode]
                 mem_addr = (reg_rs_val + imm_signed) & MASK32
                 self.write_memory(mem_addr, _signed_bits(reg_rt_val, size * 8), size)
                 self._last_mem = (mem_addr, size, True)

            # --- FPU loads/stores ---
            elif opcode in (0x31, 0x35, 0x39, 0x3D):
                 mem_addr = (reg_rs_val + imm_signed) & MASK32
                 is_double = opcode in (0x35, 0x3D)
                 is_store = opcode in (0x39, 0x3D)
                 if is_double and rt % 2 != 0:
                     self._runtime_error(f"Double-precision access needs an even FP register, got $f{rt}")
                 elif is_double and mem_addr % 8 != 0:
                     raise AddressError(mem_addr, not is_store, f"{'store ' if is_store else ''}address not aligned on doubleword boundary 0x{mem_addr:08x}")
                 elif opcode == 0x31: # lwc1
                     value = self.read_memory_unsigned(mem_addr, 4)
                     self._last_mem = (mem_addr, 4, False)
                     if self.state != 'error': self._set_fpr(rt, value)
                 elif opcode == 0x35: # ldc1
                     low = self.read_memory_unsigned(mem_addr, 4)
                     high = self.read_memory_unsigned(mem_addr + 4, 4)
                     self._last_mem = (mem_addr, 8, False)
                     if self.state != 'error': self._set_fpr(rt, low); self._set_fpr(rt + 1, high)
                 elif opcode == 0x39: # swc1
                     self.write_memory(mem_addr, to_signed_32(self.fpu.registers[rt]), 4)
                     self._last_mem = (mem_addr, 4, True)
                 else: # sdc1
                     self.write_memory(mem_addr, to_signed_32(self.fpu.registers[rt]), 4)
                     self.write_memory(mem_addr + 4, to_signed_32(self.fpu.registers[rt + 1]), 4)
                     self._last_mem = (mem_addr, 8, True)

            # --- Coprocessor 1 (FPU) ---
            elif opcode == 0x11:
                 if rs == 0x00: # mfc1 rt, fs
                     self._set_register(rt, self.fpu.registers[rd])
                 elif rs == 0x04: # mtc1 rt, fs
                     self._set_fpr(rd, reg_rt_val)
                 elif rs == 0x08: # bc1f / bc1t
                     if self.fpu.fcc == bool(rt & 1):
                         pc_next = self.pc + 4 + (imm_signed * 4); branch_taken = True
                 elif rs in (0x10, 0x11, 0x14):
                     self._execute_cop1_fmt(rs, rt, rd, shamt, funct, instruction)
                 else: self._unimplemented_instruction(instruction, "COP1", rs=rs)

            # --- Coprocessor 0 ---
            elif opcode == 0x10:
                 if instruction == ERET_WORD:
                     pc_next = self.coproc0.eret(); branch_taken = True
                 elif rs == 0x00: # mfc0 rt, rd
                     self._set_register(rt, self.coproc0.read_reg(rd))
                 elif rs == 0x04: # mtc0 rt, rd
                     self.coproc0.write_reg(rd, reg_rt_val)
                 else: self._unimplemented_instruction(instruction, "COP0", rs=rs)
            else:
                 self._unimplemented_instruction(instruction, "I/J-Type", opcode=opcode)

            self._last_taken = branch_taken
            self.registers[0] = 0
            if self.state not in ["error", "finished", "input_wait"]:
                self.pc = pc_next & MASK32
                if self.state != "running":
                     self.state = "paused"

            if branch_taken: logger.debug(f"Branch/Jump taken. New PC=0x{self.pc:08x}")
            elif self.state == "paused" or self.state == "running": logger.debug(f"Instruction executed. New PC=0x{self.pc:08x}")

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

    def _execute_cop1_fmt(self, fmt, ft, fs, fd, funct, instruction):
        """COP1 arithmetic / move / convert / compare with fmt S (0x10), D (0x11) or W (0x14)."""
        name = COP1_REV.get((fmt, funct))
        if name is None:
            self._unimplemented_instruction(instruction, "COP1", fmt=fmt, funct=funct)
            return
        is_d = fmt == 0x11
        if is_d:
            odd = [r for r in ((fd, fs, ft) if funct <= 0x03 or funct >= 0x30 else (fd, fs)) if r % 2]
            if funct in (0x20, 0x24):  # cvt.s.d / cvt.w.d: only the source is a double
                odd = [fs] if fs % 2 else []
            if odd:
                self._runtime_error(f"'{name}' needs even-numbered FP registers (got $f{odd[0]})")
                return
        if funct == 0x21 and fd % 2:  # cvt.d.*: destination is a double
            self._runtime_error(f"'{name}' needs an even-numbered destination register (got $f{fd})")
            return

        def read(reg):
            return self._fpr_double(reg) if is_d else self._fpr_single(reg)

        def write(reg, value):
            if is_d: self._set_fpr_double(reg, value)
            else: self._set_fpr(reg, float_to_bits32(value))

        regs = self.fpu.registers
        if funct <= 0x03: # add, sub, mul, div
            a, b = read(fs), read(ft)
            if funct == 0x00: result = a + b
            elif funct == 0x01: result = a - b
            elif funct == 0x02: result = a * b
            else: result = self.fpu._do_div(a, b)
            write(fd, result)
        elif funct in (0x05, 0x06, 0x07): # abs, mov, neg: operate on the bit pattern
            hi_reg = fs + 1 if is_d else fs
            sign_src = regs[hi_reg]
            if funct == 0x05: sign_val = sign_src & 0x7FFFFFFF
            elif funct == 0x07: sign_val = sign_src ^ 0x80000000
            else: sign_val = sign_src
            if is_d:
                low = regs[fs]
                self._set_fpr(fd, low)
                self._set_fpr(fd + 1, sign_val)
            else:
                self._set_fpr(fd, sign_val)
        elif funct == 0x20: # cvt.s.d / cvt.s.w
            value = self._fpr_double(fs) if is_d else float(to_signed_32(regs[fs]))
            self._set_fpr(fd, float_to_bits32(value))
        elif funct == 0x21: # cvt.d.s / cvt.d.w
            value = self._fpr_single(fs) if fmt == 0x10 else float(to_signed_32(regs[fs]))
            self._set_fpr_double(fd, value)
        elif funct == 0x24: # cvt.w.s / cvt.w.d
            self._set_fpr(fd, _float_to_word(read(fs)))
        elif funct >= 0x30: # c.cond.fmt
            a, b = read(fs), read(ft)
            cond = funct & 0xF
            unordered = math.isnan(a) or math.isnan(b)
            if unordered:
                result = bool(cond & 0x1)
            else:
                result = bool((cond & 0x2 and a == b) or (cond & 0x4 and a < b))
            self.fpu.fcc = result
        else:
            self._unimplemented_instruction(instruction, "COP1", fmt=fmt, funct=funct)

    # --- Register helpers ---

    def _set_register(self, reg_index, value):
        """Internal helper to set a register value, ensuring $zero ($0) is ignored and value is 32-bit."""
        if 0 < reg_index < 32:
             unsigned_value = value & 0xFFFFFFFF # Mask to 32 bits
             if self.current_delta is not None and reg_index not in self.current_delta["registers_modified"]:
                 self.current_delta["registers_modified"][reg_index] = self.registers[reg_index]
             self.registers[reg_index] = unsigned_value
             logger.debug(f"Set Register ${reg_index} = 0x{unsigned_value:08x} ({to_signed_32(unsigned_value)})")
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

    def _execute_syscall(self):
        """Handles MIPS syscalls based on $v0. Appends to persistent_output. Returns next PC."""
        syscall_code = self.registers[2] # Get syscall code from $v0
        pc_next = self.pc + 4 # Default: PC advances after syscall

        logger.debug(f"Syscall triggered: code={syscall_code}")
        # Note: persistent_output is appended to, output_buffer (per-step) is cleared in step()

        try:
            if syscall_code == 1: # print_int ($a0)
                val_to_print = to_signed_32(self.registers[4])
                output_str = str(val_to_print); self.persistent_output += output_str
                logger.info(f"Syscall print_int: {val_to_print}")
            elif syscall_code == 2: # print_float ($f12)
                self.persistent_output += format_float32(self.fpu.registers[12])
            elif syscall_code == 3: # print_double ($f12/$f13)
                self.persistent_output += format_double(self.fpu.registers[12] | (self.fpu.registers[13] << 32))
            elif syscall_code == 4: # print_string (address in $a0)
                 address = self.registers[4]; string_bytes = bytearray(); max_len = 1024; count = 0
                 self._check_address(address, 1)
                 while count < max_len:
                     byte_val = self.memory[address + count];
                     if byte_val == 0: break
                     string_bytes.append(byte_val); count += 1
                 else: self._runtime_error(f"Syscall print_string exceeded max length ({max_len}) or no null terminator found starting at 0x{address:08x}")
                 if self.state != "error":
                      decoded_string = string_bytes.decode('ascii') # Assume ASCII
                      self.persistent_output += decoded_string
                      logger.info(f"Syscall print_string: '{decoded_string}'")
            elif syscall_code in (5, 6, 7, 12): # read_int / read_float / read_double / read_char
                 logger.info(f"Syscall {syscall_code}: Waiting for {INPUT_SYSCALLS[syscall_code]} input.")
                 self.state = "input_wait"; self.input_needed = True; pc_next = self.pc # Halt PC
            elif syscall_code == 8: # read_string (addr in $a0, len in $a1)
                 logger.info(f"Syscall read_string: Waiting for input (buffer @ 0x{self.registers[4]:08x}, max len {self.registers[5]}).")
                 self.state = "input_wait"; self.input_needed = True; pc_next = self.pc # Halt PC
            elif syscall_code == 9: # sbrk (allocate heap memory, amount in $a0)
                 amount = to_signed_32(self.registers[4])
                 logger.info(f"Syscall sbrk: Requesting {amount} bytes.")
                 allocated_address = self.program_break # Return current break
                 # Round the new break up to a word boundary, as MARS does, so the next block is aligned too
                 self.program_break = _word_align(self.program_break + amount)
                 self._set_register(2, allocated_address) # $v0 = allocated address
                 if self.program_break >= self.registers[29]: # Basic heap/stack collision check
                     self._runtime_error(f"sbrk failed: Heap collided with stack (break=0x{self.program_break:08x}, sp=0x{self.registers[29]:08x})")
            elif syscall_code == 10: # exit
                 self.state = "finished"; self.exit_code = 0; self.termination_reason = "Program exited via syscall 10."
                 logger.info(self.termination_reason); pc_next = self.pc # Stop PC
            elif syscall_code == 11: # print_char ($a0)
                 char_val = self.registers[4] & 0xFF # Lower byte
                 output_char = chr(char_val); self.persistent_output += output_char
                 logger.info(f"Syscall print_char: '{output_char}' (ASCII {char_val})")
            elif syscall_code == 17: # exit2 (with exit code in $a0)
                 self.state = "finished"; self.exit_code = to_signed_32(self.registers[4])
                 self.termination_reason = f"Program exited via syscall 17 with code {self.exit_code}."
                 logger.info(self.termination_reason); pc_next = self.pc # Stop PC
            elif syscall_code == 13: # open (filename in $a0, flags in $a1, mode in $a2)
                 address = self.registers[4]; string_bytes = bytearray(); max_len = 1024; count = 0
                 while count < max_len:
                     byte_val = self.memory[address + count];
                     if byte_val == 0: break
                     string_bytes.append(byte_val); count += 1
                 filename = string_bytes.decode('ascii')
                 fd = self.vfs.open(filename, self.registers[5], self.registers[6])
                 self._set_register(2, fd)
                 logger.info(f"Syscall open: '{filename}' -> fd {fd}")
            elif syscall_code == 14: # read (fd in $a0, buffer in $a1, length in $a2)
                 fd = self.registers[4]
                 buf = self.registers[5]
                 length = self.registers[6]
                 data = self.vfs.read(fd, length)
                 if isinstance(data, str):
                     for i, char in enumerate(data):
                         self.write_memory(buf + i, _signed_bits(ord(char), 8), 1)
                     self._set_register(2, len(data))
                 else:
                     self._set_register(2, -1)
                 logger.info(f"Syscall read: fd {fd} -> {len(data) if isinstance(data, str) else -1} bytes")
            elif syscall_code == 15: # write (fd in $a0, buffer in $a1, length in $a2)
                 fd = self.registers[4]
                 buf = self.registers[5]
                 length = self.registers[6]
                 # Read data from memory
                 out_bytes = bytearray()
                 for i in range(length):
                     out_bytes.append(self.memory[buf + i])
                 written = self.vfs.write(fd, out_bytes.decode('ascii', errors='replace'))
                 self._set_register(2, written)
                 logger.info(f"Syscall write: fd {fd} -> {written} bytes")
            elif syscall_code == 16: # close (fd in $a0)
                 fd = self.registers[4]
                 res = self.vfs.close(fd)
                 self._set_register(2, res)
                 logger.info(f"Syscall close: fd {fd}")
            else:
                 self._raise_exception(EXC_SYSCALL, f"invalid or unimplemented syscall service: {syscall_code}")

        except (AddressError, HardwareException):
             raise # handled by execute() as an exception, as MARS does
        # Catch exceptions during syscall execution (e.g., memory access errors in print_string)
        except UnicodeDecodeError:
             self._runtime_error(f"Syscall print_string found non-ASCII data at address 0x{self.registers[4]:08x}")
             pc_next = self.pc # Stop PC
        except KeyError: # Should not happen with defaultdict
             self._runtime_error(f"Syscall accessed potentially invalid memory address")
             pc_next = self.pc # Stop PC
        except Exception as e:
             self._runtime_error(f"Error during syscall {syscall_code}: {e}")
             pc_next = self.pc # Stop PC

        return pc_next # Return the calculated next PC value

    def provide_input(self, input_data):
        """Provides input data to the simulator when it's waiting.
        Effects are recorded into the pending syscall's history entry so step_backward undoes them."""
        if self.state != "input_wait" or not self.input_needed:
            logger.warning("Provide_input called when simulator was not waiting for input.")
            return False # Indicate input was not processed

        self.current_delta = self.history[-1] if self.history else None
        try:
            return self._provide_input(input_data)
        finally:
            self.current_delta = None

    def _provide_input(self, input_data):
        syscall_code = self.registers[2] # Check which syscall was waiting
        success = False
        try:
            if syscall_code == 5: # read_int
                value = int(input_data.strip()) # Attempt to parse integer
                if not (-(1 << 31) <= value < (1 << 31)):
                    raise RejectedInput(f"{value} does not fit in 32 bits. Enter an integer from {-(1 << 31)} to {(1 << 31) - 1}.")
                self._set_register(2, value) # Store result in $v0
                self.persistent_output += input_data.strip() + "\n" # Echo input
                success = True
                logger.info(f"Syscall read_int: Received '{input_data}', stored {value} in $v0.")
            elif syscall_code == 6: # read_float -> $f0
                value = float(input_data.strip())
                self._set_fpr(0, float_to_bits32(value))
                self.persistent_output += input_data.strip() + "\n"
                success = True
            elif syscall_code == 7: # read_double -> $f0/$f1
                value = float(input_data.strip())
                self._set_fpr_double(0, value)
                self.persistent_output += input_data.strip() + "\n"
                success = True
            elif syscall_code == 12: # read_char -> $v0
                if not input_data:
                    raise RejectedInput("Enter a character.")
                self._set_register(2, ord(input_data[0]) & 0xFF)
                self.persistent_output += input_data[0]
                success = True
            elif syscall_code == 8: # read_string
                 # As MARS: at most $a1 - 1 characters, then a newline if there is room, then a NUL.
                 # With $a1 = 1 only the NUL is stored; with $a1 <= 0, nothing.
                 buffer_addr = self.registers[4]
                 room = to_signed_32(self.registers[5]) - 1
                 text = input_data[:max(room, 0)]
                 stored = text + ("\n" if len(text) < room else "") + ("\0" if room >= 0 else "")
                 self.persistent_output += input_data + "\n" # Echo the line as typed
                 logger.info(f"Syscall read_string: Received '{input_data}', storing {stored!r}")
                 for i, char in enumerate(stored):
                     if not self.write_memory(buffer_addr + i, _signed_bits(ord(char), 8), 1): raise MemoryError("Failed to write character")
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
            shown = input_data.strip()
            if isinstance(e, RejectedInput): self.error_message = str(e)
            elif shown: self.error_message = f'"{shown}" is not {expected}. Enter {expected}.'
            else: self.error_message = f"Enter {expected}."
            # $v0 still holds the syscall code, so the read stays pending and a retry can complete it
            self.input_needed = True # Still need input
            self.state = "input_wait" # Remain waiting
            return False # Indicate input was NOT successfully processed
        except Exception as e: # Catch memory errors or others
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
            for reg in last_delta["registers_modified"]:
                if reg in self.watchpoints:
                    logger.info(f"Watchpoint hit at register ${reg}")
                    return True
        if self.pc in self.breakpoints:
            logger.info(f"Breakpoint hit at PC 0x{self.pc:08x}")
            return True
        return False

    def yield_state(self, step_limit=MAX_STEPS, min_interval=None, clock=time.monotonic,
                    on_idle=None, idle_interval=0.005, prepared=False):
        """Generator that runs the program and yields simulator states.

        min_interval=None: yield after every instruction.
        min_interval=<seconds>: yield at most once per interval while running, and always
        yield the final state (paused / finished / error / input_wait / breakpoint).
        on_idle: called about every idle_interval seconds so a cooperative server can
        service other requests (e.g. a pause request) during a long run.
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

            self._step_internal()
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
                if on_idle is not None and now - last_idle >= idle_interval:
                    on_idle()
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
            "memory": [dict(m) for m in d.get("mem_writes", [])[:64]],
        }

    def get_state(self):
        """Returns a dictionary representing the current state of the simulator."""
        # --- Prepare Memory View ---
        mem_view = {}
        MAX_MEM_WORDS = 256 # Limit total words shown
        # Define desired view ranges, limit sizes
        data_view_start = self.data_base
        data_view_end_desired = min(self.data_base + 256, self.program_break + 128)
        data_view_end = min(data_view_end_desired, data_view_start + (MAX_MEM_WORDS // 2) * 4)
        stack_view_top = STACK_START + 4
        sp_val = self.registers[29]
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
            "output": self.persistent_output, # Return accumulated output
            "input_needed": self.input_needed,
            "memory_view": mem_view,
            "steps": self.steps_executed,
            "history_depth": len(self.history),
            "input_kind": INPUT_SYSCALLS.get(self.registers[2]) if self.state == "input_wait" else None,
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

# Helper function to convert unsigned 32-bit int to signed int
def to_signed_32(unsigned_val):
    """Converts a 32-bit unsigned value (0 to 0xFFFFFFFF) to its signed equivalent."""
    # Ensure value is treated as 32-bit unsigned first
    unsigned_val &= 0xFFFFFFFF
    if unsigned_val >= (1 << 31): # Check if sign bit (bit 31) is set
        # Calculate two's complement negative value
        return unsigned_val - (1 << 32)
    else:
        # Value is positive
        return unsigned_val
