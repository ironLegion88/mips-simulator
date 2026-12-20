# backend/mips_consts.py

# MIPS Register Map (Name to Number)
REGISTER_MAP = {
    "$zero": 0, "$0": 0,
    "$at": 1, "$1": 1,
    "$v0": 2, "$2": 2,
    "$v1": 3, "$3": 3,
    "$a0": 4, "$4": 4,
    "$a1": 5, "$5": 5,
    "$a2": 6, "$6": 6,
    "$a3": 7, "$7": 7,
    "$t0": 8, "$8": 8,
    "$t1": 9, "$9": 9,
    "$t2": 10, "$10": 10,
    "$t3": 11, "$11": 11,
    "$t4": 12, "$12": 12,
    "$t5": 13, "$13": 13,
    "$t6": 14, "$14": 14,
    "$t7": 15, "$15": 15,
    "$s0": 16, "$16": 16,
    "$s1": 17, "$17": 17,
    "$s2": 18, "$18": 18,
    "$s3": 19, "$19": 19,
    "$s4": 20, "$20": 20,
    "$s5": 21, "$21": 21,
    "$s6": 22, "$22": 22,
    "$s7": 23, "$23": 23,
    "$t8": 24, "$24": 24,
    "$t9": 25, "$25": 25,
    "$k0": 26, "$26": 26,
    "$k1": 27, "$27": 27,
    "$gp": 28, "$28": 28,
    "$sp": 29, "$29": 29,
    "$fp": 30, "$30": 30,
    "$ra": 31, "$31": 31,
}

# Reverse map for disassembler (Number to Preferred Name)
REGISTER_MAP_REV = {v: k for k, v in REGISTER_MAP.items() if k.startswith('$') and k not in ['$0', '$1', '$2', '$3', # etc - choose one canonical name per number
                                                                                                 '$4', '$5', '$6', '$7',
                                                                                                 '$8', '$9', '$10','$11',
                                                                                                 '$12','$13','$14','$15',
                                                                                                 '$16','$17','$18','$19',
                                                                                                 '$20','$21','$22','$23',
                                                                                                 '$24','$25','$26','$27',
                                                                                                 '$28','$29','$30','$31']}
REGISTER_MAP_REV[0] = '$zero' # Ensure $zero is preferred name for 0

# --- Define Formats ---
# R-Type: Specify order of rd, rs, rt, shamt
R_TYPE_FORMATS = {
    # rd, rs, rt
    "add": ["rd", "rs", "rt"], "addu": ["rd", "rs", "rt"], "sub": ["rd", "rs", "rt"],
    "subu": ["rd", "rs", "rt"], "and": ["rd", "rs", "rt"], "or": ["rd", "rs", "rt"],
    "xor": ["rd", "rs", "rt"], "nor": ["rd", "rs", "rt"], "slt": ["rd", "rs", "rt"],
    "sltu": ["rd", "rs", "rt"],
    # rd, rt, rs
    "sllv": ["rd", "rt", "rs"], "srlv": ["rd", "rt", "rs"], "srav": ["rd", "rt", "rs"],
    # rd, rt, shamt
    "sll": ["rd", "rt", "shamt"], "srl": ["rd", "rt", "shamt"], "sra": ["rd", "rt", "shamt"],
    # rs
    "jr": ["rs"], "mthi": ["rs"], "mtlo": ["rs"],
    # rd
    "mfhi": ["rd"], "mflo": ["rd"],
    # rs, rt
    "mult": ["rs", "rt"], "multu": ["rs", "rt"], "div": ["rs", "rt"], "divu": ["rs", "rt"],
    # jalr: rd, rs (or just rs, rd defaults to $ra=31)
    "jalr": ["rd", "rs"],
    "syscall": [], # R-type format, funct 0x0c
    "break": [],   # R-type format, funct 0x0d
}

# I-Type: Specify order of rt, rs, imm/label
I_TYPE_FORMATS = {
    # rt, rs, imm
    "addi": ["rt", "rs", "imm"], "addiu": ["rt", "rs", "imm"], "slti": ["rt", "rs", "imm"],
    "sltiu": ["rt", "rs", "imm"], "andi": ["rt", "rs", "imm"], "ori": ["rt", "rs", "imm"],
    "xori": ["rt", "rs", "imm"],
    # rt, imm(rs) -> parsed as rt, imm, rs
    "lw": ["rt", "imm", "rs"], "sw": ["rt", "imm", "rs"], "lb": ["rt", "imm", "rs"],
    "lbu": ["rt", "imm", "rs"], "lh": ["rt", "imm", "rs"], "lhu": ["rt", "imm", "rs"],
    "sb": ["rt", "imm", "rs"], "sh": ["rt", "imm", "rs"],
    # rt, imm
    "lui": ["rt", "imm"],
    # rs, rt, label
    "beq": ["rs", "rt", "label"], "bne": ["rs", "rt", "label"],
    # rs, label (rt field used for opcode variant)
    "blez": ["rs", "label"], "bgtz": ["rs", "label"], "bltz": ["rs", "label"], "bgez": ["rs", "label"],
    "bltzal": ["rs", "label"], "bgezal": ["rs", "label"],
}

# J-Type: Specify order of target
J_TYPE_FORMATS = {
    "j": ["target"], "jal": ["target"],
}


# --- Update Opcode/Funct Maps ---
R_TYPE_FUNCT = {
    "add": 0x20, "addu": 0x21, "sub": 0x22, "subu": 0x23,
    "and": 0x24, "or": 0x25, "xor": 0x26, "nor": 0x27,
    "slt": 0x2a, "sltu": 0x2b,
    "sll": 0x00, "srl": 0x02, "sra": 0x03,
    "sllv": 0x04, "srlv": 0x06, "srav": 0x07,
    "jr": 0x08, "jalr": 0x09,
    "syscall": 0x0c, "break": 0x0d, # Added syscall, break
    "mfhi": 0x10, "mthi": 0x11, "mflo": 0x12, "mtlo": 0x13,
    "mult": 0x18, "multu": 0x19, "div": 0x1a, "divu": 0x1b,
}

I_TYPE_OPCODE = {
    "addi": 0x8, "addiu": 0x9, "slti": 0xa, "sltiu": 0xb,
    "andi": 0xc, "ori": 0xd, "xori": 0xe, "lui": 0xf,
    "lw": 0x23, "lb": 0x20, "lh": 0x21, "lbu": 0x24, "lhu": 0x25,
    "sw": 0x2b, "sb": 0x28, "sh": 0x29,
    "beq": 0x4, "bne": 0x5,
    "blez": 0x6, # rt = 0
    "bgtz": 0x7, # rt = 0
    # REGIMM (opcode 0x1) instructions have rt field specifying variant
    "bltz": 0x1, # rt = 0
    "bgez": 0x1, # rt = 1
    "bltzal": 0x1, # rt = 16 (0x10)
    "bgezal": 0x1, # rt = 17 (0x11)
}

J_TYPE_OPCODE = {
    "j": 0x2, "jal": 0x3,
}

# --- Reverse Maps for Disassembler ---
OPCODE_MAP_REV = {
    0x0: "R-type",
    0x1: "REGIMM",
    **{v: k for k, v in I_TYPE_OPCODE.items() if k not in ["bltz", "bgez", "bltzal", "bgezal"]}, # Use opcode 1 map
    **{v: k for k, v in J_TYPE_OPCODE.items()},
}
OPCODE_MAP_REV[0x6] = 'blez'
OPCODE_MAP_REV[0x7] = 'bgtz'

FUNCT_MAP_REV = {v: k for k, v in R_TYPE_FUNCT.items()}
# Note: syscall/break already added via R_TYPE_FUNCT

REGIMM_RT_MAP_REV = { # For Opcode 0x1
    0x0: 'bltz',
    0x1: 'bgez',
    0x10: 'bltzal', # Added
    0x11: 'bgezal', # Added
}

# --- Pseudo Instructions and Handlers ---
# Map pseudo instruction name to a handler function in MipsAssembler
# These functions will take (parsed_line, symbol_table, current_address)
# and return a list of *base* instruction dictionaries or None on error.

# Placeholder: Define the actual functions in MipsAssembler class
def _expand_move(parsed_line, symbol_table, current_address):
    # move $dst, $src -> addu $dst, $zero, $src (as MARS expands it)
    ops = parsed_line["operands"]
    if len(ops) != 2: return None # Error should be added by caller
    dst, src = ops
    return [{"instruction": "addu", "operands": [dst, "$zero", src]}]

def _expand_clear(parsed_line, symbol_table, current_address):
    # clear $dst -> add $dst, $zero, $zero
    ops = parsed_line["operands"]
    if len(ops) != 1: return None
    dst = ops[0]
    return [{"instruction": "add", "operands": [dst, "$zero", "$zero"]}]

def _expand_nop(parsed_line, symbol_table, current_address):
    # nop -> sll $zero, $zero, 0
    return [{"instruction": "sll", "operands": ["$zero", "$zero", "0"]}]

def _signed32(value):
    """value as MARS reads a 32-bit constant: 0x80000000 to 0xffffffff are negative.
    None unless it fits in 32 bits."""
    if not -(1 << 31) <= value <= 0xFFFFFFFF:
        return None
    return value - (1 << 32) if value > 0x7FFFFFFF else value


def _load_constant(dst, value):
    """li's expansion, as MARS does it: addiu for a signed 16-bit value, ori for an unsigned
    one, otherwise lui $at then ori, always two instructions. None unless the value fits in 32 bits."""
    value = _signed32(value)
    if value is None:
        return None
    if -(1 << 15) <= value <= (1 << 15) - 1:
        return [{"instruction": "addiu", "operands": [dst, "$zero", str(value)]}]
    if 0 <= value <= 0xFFFF:
        return [{"instruction": "ori", "operands": [dst, "$zero", str(value)]}]
    value &= 0xFFFFFFFF
    return [{"instruction": "lui", "operands": ["$at", str(value >> 16)]},
            {"instruction": "ori", "operands": [dst, "$at", str(value & 0xFFFF)]}]


def _expand_li(parsed_line, symbol_table, current_address):
    # li $dst, immediate
    ops = parsed_line["operands"]
    if len(ops) != 2: return None
    dst, imm_str = ops
    try:
        imm_val = parse_int(imm_str)
    except ValueError: return None # Error should be added by caller
    return _load_constant(dst, imm_val)


def _expand_la(parsed_line, symbol_table, current_address):
    # la $dst, address: a constant, label or label+N, optionally indexed as off($reg) or ($reg).
    # A label's address is always lui $at then ori, as in MARS, so its size does not depend on
    # where the label ends up; an index register is added with add.
    ops = parsed_line["operands"]
    if len(ops) != 2: return None
    dst, operand = ops
    term, reg = _split_address(operand)
    if not term:                                                # la $dst, ($reg)
        return [_ins("addi", dst, reg, "0")] if reg else None
    found = address_value(term, symbol_table)
    if isinstance(found, str):
        return found
    value, is_label = found
    if not reg:
        if not is_label:
            return _load_constant(dst, value)
        return [_ins("lui", "$at", str(value >> 16)), _ins("ori", dst, "$at", str(value & 0xFFFF))]
    value &= 0xFFFFFFFF
    if not is_label and value <= 0xFFFF:
        load = [_ins("ori", "$at", "$zero", str(value))]
    else:
        load = [_ins("lui", "$at", str(value >> 16)), _ins("ori", "$at", "$at", str(value & 0xFFFF))]
    return load + [_ins("add", dst, reg, "$at")]

# --- MARS pseudo-instructions ---
# Each expansion below is the one MARS lists in its PseudoOps table, so programs assemble
# to the same words in both. A form that is really a base instruction (beq with two
# registers, div with two operands) passes through unchanged.

def _ins(name, *operands):
    return {"instruction": name, "operands": list(operands)}


def _is_register(op):
    return op.strip().startswith('$')


def _imm32(text):
    """An immediate operand as a signed int, or None unless it is an integer that fits in 32 bits."""
    try:
        return _signed32(parse_int(text))
    except ValueError:
        return None


def _fits16(value):
    return -(1 << 15) <= value <= (1 << 15) - 1


def _load_at(value):
    """lui $at, hi; ori $at, $at, lo: a 32-bit constant in $at, as MARS loads one."""
    value &= 0xFFFFFFFF
    return [_ins("lui", "$at", str(value >> 16)), _ins("ori", "$at", "$at", str(value & 0xFFFF))]


def _load_at_any(value):
    """$at <- a constant: addi for a signed 16-bit value, otherwise lui then ori, as MARS loads one."""
    return [_ins("addi", "$at", "$zero", str(value))] if _fits16(value) else _load_at(value)


def _bne_at(label): return _ins("bne", "$at", "$zero", label)
def _beq_at(label): return _ins("beq", "$at", "$zero", label)


# name: (rs, rt register form; rs, 16-bit immediate form; rs, 32-bit immediate form)
_COMPARE_BRANCHES = {
    "blt": (lambda s, t, L: [_ins("slt", "$at", s, t), _bne_at(L)],
            lambda s, v, L: [_ins("slti", "$at", s, str(v)), _bne_at(L)],
            lambda s, v, L: _load_at(v) + [_ins("slt", "$at", s, "$at"), _bne_at(L)]),
    "bltu": (lambda s, t, L: [_ins("sltu", "$at", s, t), _bne_at(L)],
             lambda s, v, L: [_ins("sltiu", "$at", s, str(v)), _bne_at(L)],
             lambda s, v, L: _load_at(v) + [_ins("sltu", "$at", s, "$at"), _bne_at(L)]),
    "bge": (lambda s, t, L: [_ins("slt", "$at", s, t), _beq_at(L)],
            lambda s, v, L: [_ins("slti", "$at", s, str(v)), _beq_at(L)],
            lambda s, v, L: _load_at(v) + [_ins("slt", "$at", s, "$at"), _beq_at(L)]),
    "bgeu": (lambda s, t, L: [_ins("sltu", "$at", s, t), _beq_at(L)],
             lambda s, v, L: [_ins("sltiu", "$at", s, str(v)), _beq_at(L)],
             lambda s, v, L: _load_at(v) + [_ins("sltu", "$at", s, "$at"), _beq_at(L)]),
    "bgt": (lambda s, t, L: [_ins("slt", "$at", t, s), _bne_at(L)],
            lambda s, v, L: [_ins("addi", "$at", "$zero", str(v)), _ins("slt", "$at", "$at", s), _bne_at(L)],
            lambda s, v, L: _load_at(v + 1) + [_ins("slt", "$at", s, "$at"), _beq_at(L)]),
    "bgtu": (lambda s, t, L: [_ins("sltu", "$at", t, s), _bne_at(L)],
             lambda s, v, L: [_ins("addi", "$at", "$zero", str(v)), _ins("sltu", "$at", "$at", s), _bne_at(L)],
             lambda s, v, L: _load_at(v) + [_ins("sltu", "$at", "$at", s), _bne_at(L)]),
    "ble": (lambda s, t, L: [_ins("slt", "$at", t, s), _beq_at(L)],
            lambda s, v, L: [_ins("addi", "$at", s, "-1"), _ins("slti", "$at", "$at", str(v)), _bne_at(L)],
            lambda s, v, L: _load_at(v + 1) + [_ins("slt", "$at", s, "$at"), _bne_at(L)]),
    "bleu": (lambda s, t, L: [_ins("sltu", "$at", t, s), _beq_at(L)],
             lambda s, v, L: [_ins("addi", "$at", "$zero", str(v)), _ins("sltu", "$at", "$at", s), _beq_at(L)],
             lambda s, v, L: _load_at(v) + [_ins("sltu", "$at", "$at", s), _beq_at(L)]),
    # beq/bne with two registers are base instructions
    "beq": (lambda s, t, L: [_ins("beq", s, t, L)],
            lambda s, v, L: [_ins("addi", "$at", "$zero", str(v)), _ins("beq", "$at", s, L)],
            lambda s, v, L: _load_at(v) + [_ins("beq", "$at", s, L)]),
    "bne": (lambda s, t, L: [_ins("bne", s, t, L)],
            lambda s, v, L: [_ins("addi", "$at", "$zero", str(v)), _ins("bne", "$at", s, L)],
            lambda s, v, L: _load_at(v) + [_ins("bne", "$at", s, L)]),
}


def _make_compare_branch(name):
    reg_form, imm16_form, imm32_form = _COMPARE_BRANCHES[name]
    def handler(parsed_line, symbol_table, current_address):
        ops = parsed_line["operands"]
        if len(ops) != 3 or _is_register(ops[1]):
            if name in ("beq", "bne"):
                return [_ins(name, *ops)]   # the base instruction reports any operand error
            return reg_form(*ops) if len(ops) == 3 else None
        value = _imm32(ops[1])
        if value is None:
            return [_ins(name, *ops)] if name in ("beq", "bne") else None
        return (imm16_form if _fits16(value) else imm32_form)(ops[0], value, ops[2])
    return handler


def _make_unary(build):
    """A pseudo-instruction with operands rd, rs."""
    def handler(parsed_line, symbol_table, current_address):
        ops = parsed_line["operands"]
        return build(*ops) if len(ops) == 2 else None
    return handler


def _expand_b(parsed_line, symbol_table, current_address):
    ops = parsed_line["operands"]
    return [_ins("bgez", "$zero", ops[0])] if len(ops) == 1 else None


def _make_branch_zero(base):
    def handler(parsed_line, symbol_table, current_address):
        ops = parsed_line["operands"]
        return [_ins(base, ops[0], "$zero", ops[1])] if len(ops) == 2 else None
    return handler


def _make_divide(base, result):
    """div/divu/rem/remu rd, rs, rt|imm. A register divisor is checked first: dividing by zero
    runs break, as in MARS. div and divu with two operands are the base instructions."""
    def handler(parsed_line, symbol_table, current_address):
        ops = parsed_line["operands"]
        if len(ops) != 3:
            return [_ins(base, *ops)] if base == parsed_line.get("instruction") else None
        rd, rs, rt = ops
        if _is_register(rt):
            # bne rt, $zero skips the break; '@address' is an absolute branch target
            return [_ins("bne", rt, "$zero", f"@0x{current_address + 8:08x}"), _ins("break"),
                    _ins(base, rs, rt), _ins(result, rd)]
        value = _imm32(rt)
        if value is None:
            return None
        return _load_at_any(value) + [_ins(base, rs, "$at"), _ins(result, rd)]
    return handler


def _logic_constant(immediate_form, register_form):
    """andi/ori/xori (and and/or/xor) with a constant: the I-type form for 0 to 65535, otherwise through $at."""
    return lambda d, s, v: ([_ins(immediate_form, d, s, str(v))] if 0 <= v <= 0xFFFF
                            else _load_at(v) + [_ins(register_form, d, s, "$at")])


# How an arithmetic or logic instruction with a constant last operand expands, as in MARS.
# addu, subu and subiu always load the constant with lui and ori, even a small one.
_ALU_CONSTANT = {
    "add": lambda d, s, v: [_ins("addi", d, s, str(v))] if _fits16(v) else _load_at(v) + [_ins("add", d, s, "$at")],
    "addiu": lambda d, s, v: [_ins("addiu", d, s, str(v))] if _fits16(v) else _load_at(v) + [_ins("addu", d, s, "$at")],
    "addu": lambda d, s, v: _load_at(v) + [_ins("addu", d, s, "$at")],
    "sub": lambda d, s, v: _load_at_any(v) + [_ins("sub", d, s, "$at")],
    "subu": lambda d, s, v: _load_at(v) + [_ins("subu", d, s, "$at")],
    "mul": lambda d, s, v: _load_at_any(v) + [_ins("mul", d, s, "$at")],
    "mulu": lambda d, s, v: _load_at_any(v) + [_ins("multu", s, "$at"), _ins("mflo", d)],
    "andi": _logic_constant("andi", "and"), "ori": _logic_constant("ori", "or"), "xori": _logic_constant("xori", "xor"),
}
_ALU_CONSTANT.update(addi=_ALU_CONSTANT["add"], subi=_ALU_CONSTANT["sub"], subiu=_ALU_CONSTANT["subu"],
                     **{"and": _ALU_CONSTANT["andi"], "or": _ALU_CONSTANT["ori"], "xor": _ALU_CONSTANT["xori"]})
# These also take 'rd, constant', meaning 'rd, rd, constant'
_ALU_TWO_OPERAND = {"and", "or", "xor", "andi", "ori", "xori"}
_BASE_ALU = {"add", "addu", "sub", "subu", "and", "or", "xor", "mul", "addi", "addiu", "andi", "ori", "xori"}


def _make_alu(name):
    """name rd, rs, rt|constant. A form with a register, or that fits the instruction's own field,
    is the base instruction; the base instruction also reports any operand error."""
    def handler(parsed_line, symbol_table, current_address):
        ops = list(parsed_line["operands"])
        if len(ops) == 2 and name in _ALU_TWO_OPERAND and not _is_register(ops[1]):
            ops = [ops[0], ops[0], ops[1]]
        if len(ops) == 3 and not _is_register(ops[2]):
            value = _imm32(ops[2])
            if value is not None:
                return _ALU_CONSTANT[name](ops[0], ops[1], value)
        if name == "mulu":
            return [_ins("multu", ops[1], ops[2]), _ins("mflo", ops[0])] if len(ops) == 3 else None
        return [_ins(name, *parsed_line["operands"])] if name in _BASE_ALU else None
    return handler


# Set-on-condition: rd <- 1 if the comparison holds, else 0. A constant is loaded into $at first.
_SET_FORMS = {
    "seq": lambda d, s, t: [_ins("subu", d, s, t), _ins("ori", "$at", "$zero", "1"), _ins("sltu", d, d, "$at")],
    "sne": lambda d, s, t: [_ins("subu", d, s, t), _ins("sltu", d, "$zero", d)],
    "sge": lambda d, s, t: [_ins("slt", d, s, t), _ins("ori", "$at", "$zero", "1"), _ins("subu", d, "$at", d)],
    "sgeu": lambda d, s, t: [_ins("sltu", d, s, t), _ins("ori", "$at", "$zero", "1"), _ins("subu", d, "$at", d)],
    "sgt": lambda d, s, t: [_ins("slt", d, t, s)],
    "sgtu": lambda d, s, t: [_ins("sltu", d, t, s)],
    "sle": lambda d, s, t: [_ins("slt", d, t, s), _ins("ori", "$at", "$zero", "1"), _ins("subu", d, "$at", d)],
    "sleu": lambda d, s, t: [_ins("sltu", d, t, s), _ins("ori", "$at", "$zero", "1"), _ins("subu", d, "$at", d)],
}


def _make_set(name):
    def handler(parsed_line, symbol_table, current_address):
        ops = parsed_line["operands"]
        if len(ops) != 3:
            return None
        if _is_register(ops[2]):
            return _SET_FORMS[name](*ops)
        value = _imm32(ops[2])
        return None if value is None else _load_at_any(value) + _SET_FORMS[name](ops[0], ops[1], "$at")
    return handler


def _make_rotate(name):
    """rol/ror rd, rs, rt|n: the two shifts of rs, ORed together, as MARS expands them."""
    toward, away = ("sll", "srl") if name == "rol" else ("srl", "sll")
    def handler(parsed_line, symbol_table, current_address):
        ops = parsed_line["operands"]
        if len(ops) != 3:
            return None
        d, s, t = ops
        if _is_register(t):
            return [_ins("subu", "$at", "$zero", t), _ins(away + "v", "$at", s, "$at"),
                    _ins(toward + "v", d, s, t), _ins("or", d, d, "$at")]
        try:
            n = parse_int(t)
        except ValueError:
            return None
        if not 0 <= n <= 31:
            return None
        return [_ins(away, "$at", s, str((32 - n) & 31)), _ins(toward, d, s, str(n)), _ins("or", d, d, "$at")]
    return handler


PSEUDO_INSTRUCTIONS = {
    "move": "_expand_move", "clear": "_expand_clear", "nop": "_expand_nop",
    "li": "_expand_li", "la": "_expand_la",
    **{name: f"_expand_{name}" for name in _COMPARE_BRANCHES},
    "b": "_expand_b", "beqz": "_expand_beqz", "bnez": "_expand_bnez",
    "neg": "_expand_neg", "negu": "_expand_negu", "not": "_expand_not", "abs": "_expand_abs",
    "div": "_expand_div", "divu": "_expand_divu", "rem": "_expand_rem", "remu": "_expand_remu",
    **{name: f"_expand_{name}" for name in _ALU_CONSTANT},
    **{name: f"_expand_{name}" for name in _SET_FORMS},
    "rol": "_expand_rol", "ror": "_expand_ror",
}

# Map handler keys to actual functions (defined above or within MipsAssembler)
# This separation allows functions to be defined elsewhere if needed.
PSEUDO_HANDLERS = {
    "_expand_move": _expand_move, "_expand_clear": _expand_clear, "_expand_nop": _expand_nop,
    "_expand_li": _expand_li, "_expand_la": _expand_la,
    **{f"_expand_{name}": _make_compare_branch(name) for name in _COMPARE_BRANCHES},
    "_expand_b": _expand_b,
    "_expand_beqz": _make_branch_zero("beq"), "_expand_bnez": _make_branch_zero("bne"),
    "_expand_neg": _make_unary(lambda d, s: [_ins("sub", d, "$zero", s)]),
    "_expand_negu": _make_unary(lambda d, s: [_ins("subu", d, "$zero", s)]),
    "_expand_not": _make_unary(lambda d, s: [_ins("nor", d, s, "$zero")]),
    "_expand_abs": _make_unary(lambda d, s: [_ins("sra", "$at", s, "31"), _ins("xor", d, "$at", s),
                                             _ins("subu", d, d, "$at")]),
    "_expand_div": _make_divide("div", "mflo"), "_expand_divu": _make_divide("divu", "mflo"),
    "_expand_rem": _make_divide("div", "mfhi"), "_expand_remu": _make_divide("divu", "mfhi"),
    **{f"_expand_{name}": _make_alu(name) for name in _ALU_CONSTANT},
    **{f"_expand_{name}": _make_set(name) for name in _SET_FORMS},
    "_expand_rol": _make_rotate("rol"), "_expand_ror": _make_rotate("ror"),
}

# --- Directives Set ---
DIRECTIVES = {
    ".data", ".text", ".globl", ".extern",
    ".word", ".byte", ".half", ".space", ".asciiz", ".ascii", ".align", # Added .ascii
    ".float", ".double",
}


# =====================================================================
# Coprocessor 1 (FPU), Coprocessor 0 and SPECIAL2 definitions
# =====================================================================
import struct as _struct
import re as _re

_CHAR_ESCAPES = {'n': 10, 't': 9, 'r': 13, '0': 0, '\\': 92, "'": 39, '"': 34}


def parse_int(text):
    """An integer literal as MARS accepts it: decimal, 0x-hex, or a character such as 'a' or '\\n'.
    Raises ValueError otherwise."""
    t = text.strip()
    m = _re.fullmatch(r"'(\\[ntr0\\'\"]|[^\\'])'", t)
    if m:
        c = m.group(1)
        return _CHAR_ESCAPES[c[1]] if len(c) == 2 else ord(c)
    return int(t, 0)


def split_operands(text):
    """Splits on commas that are not inside a quoted character or string, so ',' stays one operand."""
    parts, current, quote, escaped = [], [], None, False
    for ch in text:
        if quote:
            current.append(ch)
            if escaped: escaped = False
            elif ch == '\\': escaped = True
            elif ch == quote: quote = None
        elif ch in "'\"":
            quote = ch
            current.append(ch)
        elif ch == ',':
            parts.append(''.join(current))
            current = []
        else:
            current.append(ch)
    parts.append(''.join(current))
    return [p.strip() for p in parts if p.strip()]

FP_REGISTER_MAP = {f"$f{i}": i for i in range(32)}

# SPECIAL2 (opcode 0x1C) instructions: name -> funct
SPECIAL2_OPCODE = 0x1C
SPECIAL2_FUNCT = {"mul": 0x02}
SPECIAL2_FORMATS = {"mul": ["rd", "rs", "rt"]}

# FPU load/store (I-type with an FP register in the rt field)
FP_MEM_OPCODE = {"lwc1": 0x31, "ldc1": 0x35, "swc1": 0x39, "sdc1": 0x3D}
FP_MEM_DOUBLE = {"ldc1", "sdc1"}

COP1_OPCODE = 0x11
COP1_FMT = {"s": 0x10, "d": 0x11, "w": 0x14}
COP1_RS_MF = 0x00
COP1_RS_MT = 0x04
COP1_RS_BC = 0x08

# name -> {"kind", "fmt", "funct", "ops": operand list, "double": operand names holding doubles}
COP1_INSTRUCTIONS = {}
for _fmt in ("s", "d"):
    _dbl = {"fd", "fs", "ft"} if _fmt == "d" else set()
    for _name, _funct in (("add", 0x00), ("sub", 0x01), ("mul", 0x02), ("div", 0x03)):
        COP1_INSTRUCTIONS[f"{_name}.{_fmt}"] = {"kind": "arith", "fmt": COP1_FMT[_fmt], "funct": _funct,
                                                "ops": ["fd", "fs", "ft"], "double": _dbl}
    for _name, _funct in (("abs", 0x05), ("mov", 0x06), ("neg", 0x07)):
        COP1_INSTRUCTIONS[f"{_name}.{_fmt}"] = {"kind": "arith", "fmt": COP1_FMT[_fmt], "funct": _funct,
                                                "ops": ["fd", "fs"], "double": _dbl}
    for _name, _funct in (("eq", 0x32), ("lt", 0x3C), ("le", 0x3E)):
        COP1_INSTRUCTIONS[f"c.{_name}.{_fmt}"] = {"kind": "compare", "fmt": COP1_FMT[_fmt], "funct": _funct,
                                                  "ops": ["fs", "ft"], "double": _dbl}
# cvt.<dest>.<src>: the fmt field holds the SOURCE format, funct selects the destination format
for _dst, _funct in (("s", 0x20), ("d", 0x21), ("w", 0x24)):
    for _src in ("s", "d", "w"):
        if _src == _dst:
            continue
        _dbl = set()
        if _dst == "d":
            _dbl.add("fd")
        if _src == "d":
            _dbl.add("fs")
        COP1_INSTRUCTIONS[f"cvt.{_dst}.{_src}"] = {"kind": "arith", "fmt": COP1_FMT[_src], "funct": _funct,
                                                   "ops": ["fd", "fs"], "double": _dbl}
COP1_INSTRUCTIONS["mfc1"] = {"kind": "move", "rs": COP1_RS_MF, "ops": ["rt", "fs"], "double": set()}
COP1_INSTRUCTIONS["mtc1"] = {"kind": "move", "rs": COP1_RS_MT, "ops": ["rt", "fs"], "double": set()}
COP1_INSTRUCTIONS["bc1f"] = {"kind": "branch", "tf": 0, "ops": ["label"], "double": set()}
COP1_INSTRUCTIONS["bc1t"] = {"kind": "branch", "tf": 1, "ops": ["label"], "double": set()}

COP0_OPCODE = 0x10
COP0_INSTRUCTIONS = {"mfc0": 0x00, "mtc0": 0x04, "eret": None}
ERET_WORD = 0x42000018

# Reverse maps for the disassembler
COP1_REV = {}
for _n, _d in COP1_INSTRUCTIONS.items():
    if "fmt" in _d:
        COP1_REV[(_d["fmt"], _d["funct"])] = _n
FP_MEM_OPCODE_REV = {v: k for k, v in FP_MEM_OPCODE.items()}
SPECIAL2_FUNCT_REV = {v: k for k, v in SPECIAL2_FUNCT.items()}


def float_to_bits32(value):
    """IEEE-754 single bit pattern of a Python float (overflow rounds to +/-inf)."""
    try:
        return _struct.unpack('<I', _struct.pack('<f', value))[0]
    except OverflowError:
        return 0x7F800000 if value > 0 else 0xFF800000


def double_to_bits64(value):
    return _struct.unpack('<Q', _struct.pack('<d', value))[0]


def _resolve_address_operand(target, symbol_table):
    """Resolves 'label', 'label+N', 'label-N' or an absolute integer address. Returns int or None."""
    target = target.strip()
    m = _re.match(r'^([A-Za-z_][A-Za-z0-9_]*)\s*(?:([+-])\s*(0x[0-9a-fA-F]+|\d+))?$', target)
    if m and m.group(1) in symbol_table:
        addr = symbol_table[m.group(1)]
        if m.group(2):
            off = int(m.group(3), 0)
            addr = addr + off if m.group(2) == '+' else addr - off
        return addr & 0xFFFFFFFF
    try:
        return int(target, 0) & 0xFFFFFFFF
    except ValueError:
        return None


_ADDRESS_OPERAND = _re.compile(r'^(.*?)\s*\(\s*(\$\w+)\s*\)$')
_LABEL_EXPRESSION = _re.compile(r'^([A-Za-z_][A-Za-z0-9_]*)\s*(?:[+-]\s*(?:0x[0-9a-fA-F]+|\d+))?$')


def _split_address(text):
    """'off($reg)' or '($reg)' -> (off, '$reg'); anything else -> (text, None)."""
    m = _ADDRESS_OPERAND.match(text.strip())
    return (m.group(1).strip(), m.group(2)) if m else (text.strip(), None)


def address_value(text, symbol_table):
    """The value of a constant, label or label+N address term: (value, is_label), or an error string."""
    try:
        value = _signed32(parse_int(text))
        return (value, False) if value is not None else f"Address '{text}' does not fit in 32 bits"
    except ValueError:
        pass
    m = _LABEL_EXPRESSION.match(text)
    if not m:
        return f"Invalid memory operand format: '{text}'. Expected a label, a constant or 'offset($reg)'"
    if m.group(1) not in symbol_table:
        return f"Undefined label: '{m.group(1)}'"
    return _resolve_address_operand(text, symbol_table), True


def _hi_lo(value):
    """Halves for 'lui $at, hi' then 'op rt, lo($at)': lo is sign-extended by the access, so hi absorbs its borrow."""
    value &= 0xFFFFFFFF
    lo = value & 0xFFFF
    lo -= 0x10000 if lo & 0x8000 else 0
    return ((value - lo) >> 16) & 0xFFFF, lo


def _make_memory_op(base, form):
    """A load or store, 'rt, address', expanded as MARS does. The address is off($reg), ($reg),
    a constant, a label, label+N, or one of those last two indexed by a register.
    form: 'int' for lw, sb and the rest, 'fp' for lwc1/swc1/ldc1/sdc1, 'fp_pseudo' for
    l.s/s.s/l.d/s.d, which MARS expands through $at even for a 16-bit offset."""
    def handler(parsed_line, symbol_table, current_address):
        ops = parsed_line["operands"]
        if len(ops) != 2:
            return f"Incorrect operand count for '{parsed_line['instruction']}'. Expected 2, got {len(ops)}."
        rt, operand = ops
        term, reg = _split_address(operand)
        if not term:                                            # ($reg)
            return [_ins(base, rt, "0", reg)]
        found = address_value(term, symbol_table)
        if isinstance(found, str):
            return found
        value, is_label = found
        if not is_label:
            if _fits16(value) and not (reg and form == "fp_pseudo"):
                return [_ins(base, rt, str(value), reg or "$zero")]
            if form == "int" and 0 <= value <= 0xFFFF:          # unsigned 16-bit: ori, offset 0
                add = [_ins("addu", "$at", "$at", reg)] if reg else []
                return [_ins("ori", "$at", "$zero", str(value))] + add + [_ins(base, rt, "0", "$at")]
        hi, lo = _hi_lo(value)
        add = [_ins("addu", "$at", "$at", reg)] if reg else []
        return [_ins("lui", "$at", str(hi))] + add + [_ins(base, rt, str(lo), "$at")]
    return handler


_INT_MEMORY_OPS = ("lw", "sw", "lb", "lbu", "lh", "lhu", "sb", "sh")
_FP_MEMORY_OPS = ("lwc1", "swc1", "ldc1", "sdc1")
_FP_MEMORY_PSEUDO = {"l.s": "lwc1", "s.s": "swc1", "l.d": "ldc1", "s.d": "sdc1"}


def _load_word_into_fpr(bits, fpr_name):
    """Materialises a 32-bit pattern in $at and moves it into an FP register."""
    bits &= 0xFFFFFFFF
    if bits == 0:
        return [{"instruction": "mtc1", "operands": ["$zero", fpr_name]}]
    upper, lower = bits >> 16, bits & 0xFFFF
    seq = []
    if upper:
        seq.append({"instruction": "lui", "operands": ["$at", str(upper)]})
    if lower:
        seq.append({"instruction": "ori", "operands": ["$at", "$at" if upper else "$zero", str(lower)]})
    seq.append({"instruction": "mtc1", "operands": ["$at", fpr_name]})
    return seq


def _expand_li_s(parsed_line, symbol_table, current_address):
    ops = parsed_line["operands"]
    if len(ops) != 2 or ops[0].lower() not in FP_REGISTER_MAP:
        return None
    try:
        value = float(ops[1])
    except ValueError:
        return None
    return _load_word_into_fpr(float_to_bits32(value), ops[0])


def _expand_li_d(parsed_line, symbol_table, current_address):
    ops = parsed_line["operands"]
    if len(ops) != 2 or ops[0].lower() not in FP_REGISTER_MAP:
        return None
    reg = FP_REGISTER_MAP[ops[0].lower()]
    if reg % 2 != 0:
        return None
    try:
        value = float(ops[1])
    except ValueError:
        return None
    bits = double_to_bits64(value)
    return (_load_word_into_fpr(bits & 0xFFFFFFFF, f"$f{reg}") +
            _load_word_into_fpr(bits >> 32, f"$f{reg + 1}"))


PSEUDO_INSTRUCTIONS.update({
    **{name: f"_expand_{name}" for name in _INT_MEMORY_OPS + _FP_MEMORY_OPS},
    "l.s": "_expand_l_s", "s.s": "_expand_s_s", "l.d": "_expand_l_d", "s.d": "_expand_s_d",
    "li.s": "_expand_li_s", "li.d": "_expand_li_d",
})
PSEUDO_HANDLERS.update({
    **{f"_expand_{name}": _make_memory_op(name, "int") for name in _INT_MEMORY_OPS},
    **{f"_expand_{name}": _make_memory_op(name, "fp") for name in _FP_MEMORY_OPS},
    **{f"_expand_{name.replace('.', '_')}": _make_memory_op(base, "fp_pseudo")
       for name, base in _FP_MEMORY_PSEUDO.items()},
    "_expand_li_s": _expand_li_s, "_expand_li_d": _expand_li_d,
})

# Size (in instructions) assumed in pass 1 when a pseudo-instruction cannot be expanded yet
# (e.g. a forward-referenced label). Pass 1 is iterated until label addresses are stable.
PSEUDO_SIZE_ESTIMATE = {
    "_expand_li": 2, "_expand_la": 2, "_expand_blt": 2, "_expand_bgt": 2, "_expand_ble": 2, "_expand_bge": 2,
    "_expand_div": 4, "_expand_divu": 4, "_expand_rem": 4, "_expand_remu": 4,
    "_expand_l_s": 2, "_expand_s_s": 2, "_expand_l_d": 2, "_expand_s_d": 2,
    **{f"_expand_{name}": 2 for name in _INT_MEMORY_OPS + _FP_MEMORY_OPS},
    "_expand_li_s": 3, "_expand_li_d": 6,
}