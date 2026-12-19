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
    # move $dst, $src -> add $dst, $src, $zero
    ops = parsed_line["operands"]
    if len(ops) != 2: return None # Error should be added by caller
    dst, src = ops
    return [{"instruction": "add", "operands": [dst, src, "$zero"]}]

def _expand_clear(parsed_line, symbol_table, current_address):
    # clear $dst -> add $dst, $zero, $zero
    ops = parsed_line["operands"]
    if len(ops) != 1: return None
    dst = ops[0]
    return [{"instruction": "add", "operands": [dst, "$zero", "$zero"]}]

def _expand_nop(parsed_line, symbol_table, current_address):
    # nop -> sll $zero, $zero, 0
    return [{"instruction": "sll", "operands": ["$zero", "$zero", "0"]}]

def _expand_li(parsed_line, symbol_table, current_address):
    # li $dst, immediate
    ops = parsed_line["operands"]
    if len(ops) != 2: return None
    dst, imm_str = ops
    try:
        imm_val = parse_int(imm_str)
    except ValueError: return None # Error should be added by caller

    # Check if fits in 16-bit signed immediate (for addiu)
    if -(1 << 15) <= imm_val <= (1 << 15) - 1:
        # addiu $dst, $zero, imm_val
        return [{"instruction": "addiu", "operands": [dst, "$zero", str(imm_val)]}]
    # Check if fits in 16-bit unsigned immediate (for ori) and upper bits are zero
    elif 0 <= imm_val <= 0xFFFF:
        # ori $dst, $zero, imm_val
         return [{"instruction": "ori", "operands": [dst, "$zero", str(imm_val)]}]
    # Needs lui/ori
    else:
        upper = (imm_val >> 16) & 0xFFFF
        lower = imm_val & 0xFFFF
        expanded = []
        # lui $at, upper
        expanded.append({"instruction": "lui", "operands": ["$at", str(upper)]})
        # If lower is non-zero, add ori
        if lower != 0:
            # ori $dst, $at, lower
            expanded.append({"instruction": "ori", "operands": [dst, "$at", str(lower)]})
        # If lower *was* zero, the lui needs to target $dst directly
        elif expanded: # Check if lui was added
             expanded[0]["operands"][0] = dst # Change target of lui to $dst

        return expanded

def _expand_la(parsed_line, symbol_table, current_address):
    # la $dst, label
    ops = parsed_line["operands"]
    if len(ops) != 2: return None
    dst, label = ops
    if label not in symbol_table: return None # Error should be added by caller
    addr = symbol_table[label]
    upper = (addr >> 16) & 0xFFFF
    lower = addr & 0xFFFF

    expanded = []
    # lui $at, upper
    expanded.append({"instruction": "lui", "operands": ["$at", str(upper)]})
    # If lower is non-zero, add ori
    if lower != 0:
        # ori $dst, $at, lower
        expanded.append({"instruction": "ori", "operands": [dst, "$at", str(lower)]})
    # If lower *was* zero, the lui needs to target $dst directly
    elif expanded: # Check if lui was added
        expanded[0]["operands"][0] = dst # Change target of lui to $dst

    return expanded

# Branch pseudo-instructions
def _expand_branch_pseudo(base_instr, condition_instr, invert_branch, parsed_line, symbol_table, current_address):
    # Generic handler for blt, bgt, ble, bge
    ops = parsed_line["operands"]
    if len(ops) != 3: return None
    rs, rt, label = ops

    expanded = []
    # 1. Perform comparison (slt)
    # slt $at, rs, rt  OR slt $at, rt, rs depending on condition
    expanded.append({"instruction": condition_instr, "operands": ["$at", rs, rt]})
    # 2. Branch based on $at
    # bne $at, $zero, label OR beq $at, $zero, label
    branch_instr = "beq" if invert_branch else "bne"
    expanded.append({"instruction": branch_instr, "operands": ["$at", "$zero", label]})
    return expanded

def _expand_blt(parsed_line, symbol_table, current_address):
    # blt rs, rt, label -> slt $at, rs, rt; bne $at, $zero, label
    return _expand_branch_pseudo("blt", "slt", False, parsed_line, symbol_table, current_address)

def _expand_bgt(parsed_line, symbol_table, current_address):
     # bgt rs, rt, label -> slt $at, rt, rs; bne $at, $zero, label (rs > rt is same as rt < rs)
    ops = parsed_line["operands"]
    if len(ops) != 3: return None
    rs, rt, label = ops
    # Swap rs and rt for the slt instruction
    return _expand_branch_pseudo("bgt", "slt", False, {"operands": [rt, rs, label]}, symbol_table, current_address)


def _expand_ble(parsed_line, symbol_table, current_address):
    # ble rs, rt, label -> slt $at, rt, rs; beq $at, $zero, label (rs <= rt is same as NOT rt < rs)
    ops = parsed_line["operands"]
    if len(ops) != 3: return None
    rs, rt, label = ops
     # Swap rs and rt for the slt instruction, and invert the branch condition
    return _expand_branch_pseudo("ble", "slt", True, {"operands": [rt, rs, label]}, symbol_table, current_address)


def _expand_bge(parsed_line, symbol_table, current_address):
     # bge rs, rt, label -> slt $at, rs, rt; beq $at, $zero, label (rs >= rt is same as NOT rs < rt)
    return _expand_branch_pseudo("bge", "slt", True, parsed_line, symbol_table, current_address)


PSEUDO_INSTRUCTIONS = {
    "move": "_expand_move", "clear": "_expand_clear", "nop": "_expand_nop",
    "li": "_expand_li", "la": "_expand_la",
    "blt": "_expand_blt", "bgt": "_expand_bgt", "ble": "_expand_ble", "bge": "_expand_bge",
    # Add more if desired (e.g., abs, neg, not, beqz, bnez...)
}

# Map handler keys to actual functions (defined above or within MipsAssembler)
# This separation allows functions to be defined elsewhere if needed.
PSEUDO_HANDLERS = {
    "_expand_move": _expand_move, "_expand_clear": _expand_clear, "_expand_nop": _expand_nop,
    "_expand_li": _expand_li, "_expand_la": _expand_la,
    "_expand_blt": _expand_blt, "_expand_bgt": _expand_bgt, "_expand_ble": _expand_ble, "_expand_bge": _expand_bge,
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


def _make_fp_mem_pseudo(base_instr):
    """l.s / s.s / l.d / s.d: either 'ft, off($base)' (already split by the parser) or 'ft, label'."""
    def handler(parsed_line, symbol_table, current_address):
        ops = parsed_line["operands"]
        if len(ops) == 3:
            return [{"instruction": base_instr, "operands": list(ops)}]
        if len(ops) != 2:
            return None
        ft, target = ops
        addr = _resolve_address_operand(target, symbol_table)
        if addr is None:
            return None
        lo = addr & 0xFFFF
        lo_signed = lo - 0x10000 if lo & 0x8000 else lo
        hi = ((addr - lo_signed) >> 16) & 0xFFFF
        return [{"instruction": "lui", "operands": ["$at", str(hi)]},
                {"instruction": base_instr, "operands": [ft, str(lo_signed), "$at"]}]
    return handler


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
    "l.s": "_expand_l_s", "s.s": "_expand_s_s", "l.d": "_expand_l_d", "s.d": "_expand_s_d",
    "li.s": "_expand_li_s", "li.d": "_expand_li_d",
})
PSEUDO_HANDLERS.update({
    "_expand_l_s": _make_fp_mem_pseudo("lwc1"), "_expand_s_s": _make_fp_mem_pseudo("swc1"),
    "_expand_l_d": _make_fp_mem_pseudo("ldc1"), "_expand_s_d": _make_fp_mem_pseudo("sdc1"),
    "_expand_li_s": _expand_li_s, "_expand_li_d": _expand_li_d,
})

# Size (in instructions) assumed in pass 1 when a pseudo-instruction cannot be expanded yet
# (e.g. a forward-referenced label). Pass 1 is iterated until label addresses are stable.
PSEUDO_SIZE_ESTIMATE = {
    "_expand_li": 2, "_expand_la": 2, "_expand_blt": 2, "_expand_bgt": 2, "_expand_ble": 2, "_expand_bge": 2,
    "_expand_l_s": 2, "_expand_s_s": 2, "_expand_l_d": 2, "_expand_s_d": 2,
    "_expand_li_s": 3, "_expand_li_d": 6,
}