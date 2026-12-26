"""What each MIPS32 instruction does: one function per instruction name.

A semantic function takes the simulator and the decoded fields of the word (the dict that
MipsSimulator.decode returns) and changes machine state only through the simulator's undoable
setters (_set_register, _set_hi, _set_lo, _set_fpr, _set_fcc, write_memory) and coproc0's methods,
which is how the undo history and the retirement record learn of it. A load or store leaves its
access in sim._last_mem as (address, size, is_write, data), data an unsigned number of size bytes.
A function returns the target address when it transfers control, and None when execution continues at
PC + 4. Every operand is read before anything is written, so `jalr $t0, $t0` jumps to the old $t0.

DISPATCH lines up with the generated table's INSTRUCTIONS: entry i of DISPATCH runs entry i of the
table, so the simulator turns a decoded word straight into a call.
"""
import math

from backend.isa.mips32._table import ENVIRONMENT, INSTRUCTIONS
from backend.isa.mips32.fpu import float_to_bits32

MASK32 = 0xFFFFFFFF

# CP0 Cause.ExcCode values
_CODES = {cause["name"]: cause["code"] for cause in ENVIRONMENT["exception_causes"]}
EXC_ADEL, EXC_ADES, EXC_SYSCALL, EXC_BREAK, EXC_RI, EXC_OV = (_CODES[name] for name in ("AdEL", "AdES", "Sys", "Bp", "RI", "Ov"))


class AddressError(Exception):
    """A load or store the memory system rejects (MIPS address error: exception 4 on load, 5 on store)."""
    def __init__(self, address, is_read, message):
        self.address = address & 0xFFFFFFFF
        self.is_read = is_read
        super().__init__(message)


def to_signed_32(unsigned_val):
    """Converts a 32-bit unsigned value (0 to 0xFFFFFFFF) to its signed equivalent."""
    unsigned_val &= 0xFFFFFFFF
    return unsigned_val - (1 << 32) if unsigned_val >= (1 << 31) else unsigned_val


def _signed_bits(value, bits):
    """Low `bits` of value interpreted as a signed integer (for packing into memory)."""
    value &= (1 << bits) - 1
    return value - (1 << bits) if value >> (bits - 1) else value


def _float_to_word(value):
    """cvt.w.*: round to nearest (ties to even); NaN/inf/out of range -> 0x7FFFFFFF."""
    if math.isnan(value) or math.isinf(value):
        return 0x7FFFFFFF
    result = int(round(value))
    if not (-(1 << 31) <= result < (1 << 31)):
        return 0x7FFFFFFF
    return result & MASK32


def _link(sim):
    # No branch delay slots are simulated, so linking instructions return to PC+4 (as in MARS)
    return (sim.pc + 4) & MASK32


def _branch_target(sim, d):
    return sim.pc + 4 + (d['imm_signed'] * 4)


# --- Arithmetic and logic ------------------------------------------------------------------------

def add(sim, d):
    a, b = sim.registers[d['rs']], sim.registers[d['rt']]
    result = a + b
    if (a ^ result) & (b ^ result) & 0x80000000:
        sim._raise_exception(EXC_OV, "arithmetic overflow")
    else:
        sim._set_register(d['rd'], to_signed_32(result))


def addu(sim, d):
    sim._set_register(d['rd'], sim.registers[d['rs']] + sim.registers[d['rt']])


def sub(sim, d):
    a, b = sim.registers[d['rs']], sim.registers[d['rt']]
    result = a - b
    if (a ^ b) & (a ^ result) & 0x80000000:
        sim._raise_exception(EXC_OV, "arithmetic overflow")
    else:
        sim._set_register(d['rd'], to_signed_32(result))


def subu(sim, d):
    sim._set_register(d['rd'], sim.registers[d['rs']] - sim.registers[d['rt']])


def and_(sim, d):
    sim._set_register(d['rd'], sim.registers[d['rs']] & sim.registers[d['rt']])


def or_(sim, d):
    sim._set_register(d['rd'], sim.registers[d['rs']] | sim.registers[d['rt']])


def xor(sim, d):
    sim._set_register(d['rd'], sim.registers[d['rs']] ^ sim.registers[d['rt']])


def nor(sim, d):
    sim._set_register(d['rd'], ~(sim.registers[d['rs']] | sim.registers[d['rt']]))


def slt(sim, d):
    sim._set_register(d['rd'], 1 if to_signed_32(sim.registers[d['rs']]) < to_signed_32(sim.registers[d['rt']]) else 0)


def sltu(sim, d):
    sim._set_register(d['rd'], 1 if (sim.registers[d['rs']] & MASK32) < (sim.registers[d['rt']] & MASK32) else 0)


def sll(sim, d):
    sim._set_register(d['rd'], sim.registers[d['rt']] << d['shamt'])


def srl(sim, d):
    sim._set_register(d['rd'], (sim.registers[d['rt']] & MASK32) >> d['shamt'])


def sra(sim, d):
    sim._set_register(d['rd'], to_signed_32(sim.registers[d['rt']]) >> d['shamt'])


def sllv(sim, d):
    sim._set_register(d['rd'], sim.registers[d['rt']] << (sim.registers[d['rs']] & 0x1F))


def srlv(sim, d):
    sim._set_register(d['rd'], (sim.registers[d['rt']] & MASK32) >> (sim.registers[d['rs']] & 0x1F))


def srav(sim, d):
    sim._set_register(d['rd'], to_signed_32(sim.registers[d['rt']]) >> (sim.registers[d['rs']] & 0x1F))


def addi(sim, d):
    a, imm = sim.registers[d['rs']], d['imm_signed']
    result = a + imm
    if (a ^ result) & (imm ^ result) & 0x80000000:
        sim._raise_exception(EXC_OV, "arithmetic overflow")
    else:
        sim._set_register(d['rt'], to_signed_32(result))


def addiu(sim, d):
    sim._set_register(d['rt'], sim.registers[d['rs']] + d['imm_signed'])


def slti(sim, d):
    sim._set_register(d['rt'], 1 if to_signed_32(sim.registers[d['rs']]) < d['imm_signed'] else 0)


def sltiu(sim, d):
    # The immediate is sign-extended like slti's; only the comparison is unsigned
    sim._set_register(d['rt'], 1 if (sim.registers[d['rs']] & MASK32) < (d['imm_signed'] & MASK32) else 0)


def andi(sim, d):
    sim._set_register(d['rt'], sim.registers[d['rs']] & d['imm'])


def ori(sim, d):
    sim._set_register(d['rt'], sim.registers[d['rs']] | d['imm'])


def xori(sim, d):
    sim._set_register(d['rt'], sim.registers[d['rs']] ^ d['imm'])


def lui(sim, d):
    sim._set_register(d['rt'], d['imm'] << 16)


def clz(sim, d):
    # 32 minus the position of the highest 1 bit; 32 for a zero register
    sim._set_register(d['rd'], 32 - sim.registers[d['rs']].bit_length())


def clo(sim, d):
    sim._set_register(d['rd'], 32 - (~sim.registers[d['rs']] & MASK32).bit_length())


# --- Multiply and divide -------------------------------------------------------------------------

def mult(sim, d):
    result = to_signed_32(sim.registers[d['rs']]) * to_signed_32(sim.registers[d['rt']])
    sim._set_lo(result & 0xFFFFFFFF)
    sim._set_hi((result >> 32) & 0xFFFFFFFF)


def multu(sim, d):
    result = (sim.registers[d['rs']] & 0xFFFFFFFF) * (sim.registers[d['rt']] & 0xFFFFFFFF)
    sim._set_lo(result & 0xFFFFFFFF)
    sim._set_hi((result >> 32) & 0xFFFFFFFF)


def div(sim, d):
    rs_signed, rt_signed = to_signed_32(sim.registers[d['rs']]), to_signed_32(sim.registers[d['rt']])
    if rt_signed == 0:
        return      # no exception, as in MIPS and MARS: HI and LO keep their values
    # Truncate toward zero; the remainder takes the sign of the dividend
    quotient = abs(rs_signed) // abs(rt_signed)
    if (rs_signed < 0) != (rt_signed < 0):
        quotient = -quotient
    remainder = rs_signed - quotient * rt_signed
    sim._set_lo(quotient & 0xFFFFFFFF)
    sim._set_hi(remainder & 0xFFFFFFFF)


def divu(sim, d):
    rs_unsigned, rt_unsigned = sim.registers[d['rs']] & 0xFFFFFFFF, sim.registers[d['rt']] & 0xFFFFFFFF
    if rt_unsigned == 0:
        return      # no exception; HI and LO keep their values
    sim._set_lo((rs_unsigned // rt_unsigned) & 0xFFFFFFFF)
    sim._set_hi((rs_unsigned % rt_unsigned) & 0xFFFFFFFF)


def mul(sim, d):
    # rd and LO get the low 32 bits of the signed product, HI the high 32 bits, as in MARS and
    # SPIM (MIPS32 leaves HI and LO unpredictable)
    product = to_signed_32(sim.registers[d['rs']]) * to_signed_32(sim.registers[d['rt']])
    sim._set_register(d['rd'], product & MASK32)
    sim._set_hi((product >> 32) & MASK32)
    sim._set_lo(product & MASK32)


def mfhi(sim, d):
    sim._set_register(d['rd'], sim.hi)


def mflo(sim, d):
    sim._set_register(d['rd'], sim.lo)


def mthi(sim, d):
    sim._set_hi(sim.registers[d['rs']])


def mtlo(sim, d):
    sim._set_lo(sim.registers[d['rs']])


# --- Loads and stores ----------------------------------------------------------------------------

def _load(size, signed):
    ones = (1 << 8 * size) - 1

    def load(sim, d):
        mem_addr = (sim.registers[d['rs']] + d['imm_signed']) & MASK32
        value = sim.read_memory(mem_addr, size) if signed else sim.read_memory_unsigned(mem_addr, size)
        sim._last_mem = (mem_addr, size, False, value & ones)
        if sim.state != 'error':
            sim._set_register(d['rt'], value)
    return load


def _store(size):
    ones = (1 << 8 * size) - 1

    def store(sim, d):
        value = sim.registers[d['rt']]
        mem_addr = (sim.registers[d['rs']] + d['imm_signed']) & MASK32
        sim.write_memory(mem_addr, _signed_bits(value, size * 8), size)    # the low bits of rt
        sim._last_mem = (mem_addr, size, True, value & ones)
    return store


lb, lh, lw, lbu, lhu = _load(1, True), _load(2, True), _load(4, True), _load(1, False), _load(2, False)
sb, sh, sw = _store(1), _store(2), _store(4)


def lwc1(sim, d):
    mem_addr = (sim.registers[d['rs']] + d['imm_signed']) & MASK32
    value = sim.read_memory_unsigned(mem_addr, 4)
    sim._last_mem = (mem_addr, 4, False, value)
    if sim.state != 'error':
        sim._set_fpr(d['rt'], value)


def swc1(sim, d):
    mem_addr = (sim.registers[d['rs']] + d['imm_signed']) & MASK32
    value = sim.fpu.registers[d['rt']]
    sim.write_memory(mem_addr, to_signed_32(value), 4)
    sim._last_mem = (mem_addr, 4, True, value)


def _double_access_ok(sim, ft, mem_addr, is_store):
    if ft % 2 != 0:
        sim._runtime_error(f"Double-precision access needs an even FP register, got $f{ft}")
        return False
    if mem_addr % 8 != 0:
        raise AddressError(mem_addr, not is_store,
                           f"address not aligned on doubleword boundary 0x{mem_addr:08x}")
    return True


def ldc1(sim, d):
    ft = d['rt']
    mem_addr = (sim.registers[d['rs']] + d['imm_signed']) & MASK32
    if _double_access_ok(sim, ft, mem_addr, False):
        low = sim.read_memory_unsigned(mem_addr, 4)
        high = sim.read_memory_unsigned(mem_addr + 4, 4)
        sim._last_mem = (mem_addr, 8, False, high << 32 | low)
        if sim.state != 'error':
            sim._set_fpr(ft, low)
            sim._set_fpr(ft + 1, high)


def sdc1(sim, d):
    ft = d['rt']
    mem_addr = (sim.registers[d['rs']] + d['imm_signed']) & MASK32
    if _double_access_ok(sim, ft, mem_addr, True):
        low, high = sim.fpu.registers[ft], sim.fpu.registers[ft + 1]
        sim.write_memory(mem_addr, to_signed_32(low), 4)
        sim.write_memory(mem_addr + 4, to_signed_32(high), 4)
        sim._last_mem = (mem_addr, 8, True, high << 32 | low)


# --- Branches and jumps --------------------------------------------------------------------------

def beq(sim, d):
    if sim.registers[d['rs']] == sim.registers[d['rt']]:
        return _branch_target(sim, d)


def bne(sim, d):
    if sim.registers[d['rs']] != sim.registers[d['rt']]:
        return _branch_target(sim, d)


def blez(sim, d):
    if to_signed_32(sim.registers[d['rs']]) <= 0:
        return _branch_target(sim, d)


def bgtz(sim, d):
    if to_signed_32(sim.registers[d['rs']]) > 0:
        return _branch_target(sim, d)


def bltz(sim, d):
    if to_signed_32(sim.registers[d['rs']]) < 0:
        return _branch_target(sim, d)


def bgez(sim, d):
    if to_signed_32(sim.registers[d['rs']]) >= 0:
        return _branch_target(sim, d)


def bltzal(sim, d):
    if to_signed_32(sim.registers[d['rs']]) < 0:
        sim._set_register(31, _link(sim))
        return _branch_target(sim, d)


def bgezal(sim, d):
    if to_signed_32(sim.registers[d['rs']]) >= 0:
        sim._set_register(31, _link(sim))
        return _branch_target(sim, d)


def j(sim, d):
    return (d['addr'] << 2) | (sim.pc & 0xF0000000)


def jal(sim, d):
    sim._set_register(31, _link(sim))
    return (d['addr'] << 2) | (sim.pc & 0xF0000000)


# A jump to a misaligned address completes, link included; the fetch from it then fails

def jr(sim, d):
    return sim.registers[d['rs']]


def jalr(sim, d):
    sim._set_register(d['rd'], _link(sim))      # rd = $zero throws the link away
    return sim.registers[d['rs']]               # with rd = rs, which MIPS32 leaves open, the link itself, as in MARS


def bc1t(sim, d):
    if sim.fpu.fcc == bool(d['rt'] & 1):
        return _branch_target(sim, d)


bc1f = bc1t     # the tf bit (rt & 1) says which value of the condition flag branches


# --- System --------------------------------------------------------------------------------------

def syscall(sim, d):
    # The service sets the PC itself when it stops the program or waits for input
    sim._execute_syscall()


def break_(sim, d):
    code = (d['instruction'] >> 6) & 0xFFFFF
    sim._raise_exception(EXC_BREAK, f"break instruction executed; code = {code}." if code
                         else "break instruction executed; no code given.")


def nop(sim, d):
    pass


def mfc0(sim, d):
    sim._set_register(d['rt'], sim.coproc0.read_reg(d['rd']))


def mtc0(sim, d):
    sim.coproc0.write_reg(d['rd'], sim.registers[d['rt']])


def eret(sim, d):
    return sim.coproc0.eret()


# --- Coprocessor 1 -------------------------------------------------------------------------------

def mfc1(sim, d):
    sim._set_register(d['rt'], sim.fpu.registers[d['rd']])


def mtc1(sim, d):
    sim._set_fpr(d['rd'], sim.registers[d['rt']])


def _fp_registers_ok(sim, name, d):
    """The even-register checks of the FP format instructions. A double occupies an even register
    and the next one; for .d arithmetic and compares all three register fields are checked."""
    fmt, ft, fs, fd, funct = d['rs'], d['rt'], d['rd'], d['shamt'], d['funct']
    if fmt == 0x11:
        odd = [r for r in ((fd, fs, ft) if funct <= 0x03 or funct >= 0x30 else (fd, fs)) if r % 2]
        if funct in (0x20, 0x24):  # cvt.s.d / cvt.w.d: only the source is a double
            odd = [fs] if fs % 2 else []
        if odd:
            sim._runtime_error(f"'{name}' needs even-numbered FP registers (got $f{odd[0]})")
            return False
    if funct == 0x21 and fd % 2:  # cvt.d.*: the destination is a double
        sim._runtime_error(f"'{name}' needs an even-numbered destination register (got $f{fd})")
        return False
    return True


def _reader(double):
    return (lambda sim, reg: sim._fpr_double(reg)) if double else (lambda sim, reg: sim._fpr_single(reg))


def _writer(double):
    if double:
        return lambda sim, reg, value: sim._set_fpr_double(reg, value)
    return lambda sim, reg, value: sim._set_fpr(reg, float_to_bits32(value))


def _fp_arithmetic(name, operation):
    double = name.endswith(".d")
    read, write = _reader(double), _writer(double)

    def arithmetic(sim, d):
        if _fp_registers_ok(sim, name, d):
            a, b = read(sim, d['rd']), read(sim, d['rt'])
            write(sim, d['shamt'], operation(sim, a, b))
    return arithmetic


def _fp_sign(name, change):
    """abs, mov and neg work on the bit pattern: only the sign bit of the (high) word changes."""
    double = name.endswith(".d")

    def sign(sim, d):
        if not _fp_registers_ok(sim, name, d):
            return
        fs, fd = d['rd'], d['shamt']
        regs = sim.fpu.registers
        sign_val = change(regs[fs + 1 if double else fs])
        if double:
            sim._set_fpr(fd, regs[fs])
            sim._set_fpr(fd + 1, sign_val)
        else:
            sim._set_fpr(fd, sign_val)
    return sign


def _fp_compare(name):
    read = _reader(name.endswith(".d"))

    def compare(sim, d):
        if not _fp_registers_ok(sim, name, d):
            return
        a, b = read(sim, d['rd']), read(sim, d['rt'])
        cond = d['funct'] & 0xF     # the low funct bits: 1 unordered, 2 equal, 4 less than
        if math.isnan(a) or math.isnan(b):
            sim._set_fcc(bool(cond & 0x1))      # unordered
        else:
            sim._set_fcc(bool((cond & 0x2 and a == b) or (cond & 0x4 and a < b)))
    return compare


def _from_word(sim, reg):
    return float(to_signed_32(sim.fpu.registers[reg]))


def _cvt_to_single(name):
    read = _reader(True) if name.endswith(".d") else _from_word

    def cvt(sim, d):
        if _fp_registers_ok(sim, name, d):
            sim._set_fpr(d['shamt'], float_to_bits32(read(sim, d['rd'])))
    return cvt


def _cvt_to_double(name):
    read = _reader(False) if name.endswith(".s") else _from_word

    def cvt(sim, d):
        if _fp_registers_ok(sim, name, d):
            sim._set_fpr_double(d['shamt'], read(sim, d['rd']))
    return cvt


def _cvt_to_word(name):
    read = _reader(name.endswith(".d"))

    def cvt(sim, d):
        if _fp_registers_ok(sim, name, d):
            sim._set_fpr(d['shamt'], _float_to_word(read(sim, d['rd'])))
    return cvt


_FP_OPERATIONS = {
    "add": lambda sim, a, b: a + b,
    "sub": lambda sim, a, b: a - b,
    "mul": lambda sim, a, b: a * b,
    "div": lambda sim, a, b: sim.fpu._do_div(a, b),
}
_SIGN_CHANGES = {"abs": lambda w: w & 0x7FFFFFFF, "mov": lambda w: w, "neg": lambda w: w ^ 0x80000000}

SEMANTICS = {
    "add": add, "addu": addu, "sub": sub, "subu": subu, "and": and_, "or": or_, "xor": xor, "nor": nor,
    "slt": slt, "sltu": sltu, "sll": sll, "srl": srl, "sra": sra, "sllv": sllv, "srlv": srlv, "srav": srav,
    "addi": addi, "addiu": addiu, "slti": slti, "sltiu": sltiu, "andi": andi, "ori": ori, "xori": xori, "lui": lui,
    "clz": clz, "clo": clo,
    "mult": mult, "multu": multu, "div": div, "divu": divu, "mul": mul,
    "mfhi": mfhi, "mflo": mflo, "mthi": mthi, "mtlo": mtlo,
    "lb": lb, "lh": lh, "lw": lw, "lbu": lbu, "lhu": lhu, "sb": sb, "sh": sh, "sw": sw,
    "lwc1": lwc1, "swc1": swc1, "ldc1": ldc1, "sdc1": sdc1,
    "beq": beq, "bne": bne, "blez": blez, "bgtz": bgtz, "bltz": bltz, "bgez": bgez,
    "bltzal": bltzal, "bgezal": bgezal, "j": j, "jal": jal, "jr": jr, "jalr": jalr, "bc1t": bc1t, "bc1f": bc1f,
    "syscall": syscall, "break": break_, "nop": nop, "mfc0": mfc0, "mtc0": mtc0, "eret": eret,
    "mfc1": mfc1, "mtc1": mtc1,
    **{f"{op}.{fmt}": _fp_arithmetic(f"{op}.{fmt}", fn) for op, fn in _FP_OPERATIONS.items() for fmt in "sd"},
    **{f"{op}.{fmt}": _fp_sign(f"{op}.{fmt}", fn) for op, fn in _SIGN_CHANGES.items() for fmt in "sd"},
    **{f"c.{cond}.{fmt}": _fp_compare(f"c.{cond}.{fmt}") for cond in ("eq", "lt", "le") for fmt in "sd"},
    "cvt.s.d": _cvt_to_single("cvt.s.d"), "cvt.s.w": _cvt_to_single("cvt.s.w"),
    "cvt.d.s": _cvt_to_double("cvt.d.s"), "cvt.d.w": _cvt_to_double("cvt.d.w"),
    "cvt.w.s": _cvt_to_word("cvt.w.s"), "cvt.w.d": _cvt_to_word("cvt.w.d"),
}


def unimplemented(sim, d):
    """A word that matches no instruction: a reserved-instruction exception, described by its opcode group."""
    opcode, rs = d['opcode'], d['rs']
    instruction = d['instruction']
    if opcode == 0:
        sim._unimplemented_instruction(instruction, "R-Type", funct=d['funct'])
    elif opcode == 0x1C:
        sim._unimplemented_instruction(instruction, "SPECIAL2", funct=d['funct'])
    elif opcode == 0x1:
        sim._unimplemented_instruction(instruction, "REGIMM", rt=d['rt'])
    elif opcode == 0x11 and rs in (0x10, 0x11, 0x14):
        sim._unimplemented_instruction(instruction, "COP1", fmt=rs, funct=d['funct'])
    elif opcode == 0x11:
        sim._unimplemented_instruction(instruction, "COP1", rs=rs)
    elif opcode == 0x10:
        sim._unimplemented_instruction(instruction, "COP0", rs=rs)
    else:
        sim._unimplemented_instruction(instruction, "I/J-Type", opcode=opcode)


def _dispatch():
    table = []
    for entry in INSTRUCTIONS:
        if entry["base"] is None:           # a pseudo-instruction that is not a word of its own
            table.append(None)
        elif entry["name"] in SEMANTICS:
            table.append(SEMANTICS[entry["name"]])
        else:
            raise LookupError(f"instruction {entry['name']!r} is in the table but has no semantic function")
    return tuple(table)


# Semantic function of each entry of the generated table's INSTRUCTIONS, by index
DISPATCH = _dispatch()
