# backend/tests/rv32i.py
"""Six instructions of RV32I as the TOML files of an instruction set would give them, for tests that the generator
and the timing model work for more than MIPS. What differs from MIPS32: immediates split across the word, branch
offsets that count from the branch itself, the opcode in the low bits, a register file with gaps (the CSRs) and the
syscall number in a7."""
from types import ModuleType

from tools import gen_isa

NAMES = ["zero", "ra", "sp", "gp", "tp", "t0", "t1", "t2", "s0", "s1", *(f"a{i}" for i in range(8)),
         *(f"s{i}" for i in range(2, 12)), "t3", "t4", "t5", "t6"]


def rv32i():
    """What tools/gen_isa.py load() returns."""
    return {
        "isa": {"id": "rv32i", "name": "RV32I", "word_bits": 32, "byte_order": "little",
                "classes": ["alu", "load", "branch", "jump", "other"], "paths": ["rtype", "load", "branch", "jal", "jalr", "csr"],
                "opcode_names": {"0x73": "SYSTEM"}, "unmatched_classes": {"0x73": "other"}},
        "file": [
            {"id": "gpr", "count": 32, "width": 32, "names": NAMES, "numeric": "x", "zero": 0, "timing_base": 0,
             "at_load": {"2": 0x7fffeffc, "3": 0x10008000}, "pointers": {"stack": 2, "global": 3, "frame": 8},
             "roles": {"0": "always zero", "1-31": "general"}},
            {"id": "csr", "count": 4096, "width": 32,
             "names": {"773": "mtvec", "832": "mscratch", "833": "mepc", "834": "mcause"}},
        ],
        "syscall_number": "gpr.a7",
        "start": {"text": 0x00400000, "data": 0x10010000, "heap": 0x10040000},
        "segment": [{"id": "text", "first": 0x00400000, "last": 0x0fffffff, "access": ["fetch"]},
                    {"id": "data", "first": 0x10000000, "last": 0x7fffffff, "access": ["load", "store"]}],
        "region": [{"id": "data", "label": ".data", "first": 0x10000000, "base": 0x10010000, "pointer": "gpr.sp"},
                   {"id": "text", "label": ".text", "first": 0, "base": 0x00400000, "pointer": "pc"}],
        "exceptions": {"vector": 0x00400000,
                       "cause": [{"code": 8, "name": "ecall", "text": "environment call", "trap": "ecall"}]},
        "syscall": [{"number": 1, "name": "PrintInt", "args": "a0 = integer"},
                    {"number": 5, "name": "ReadInt", "result": "a0 = integer", "input": "int"}],
        "formats": {
            "R": {"fields": {"funct7": "31:25", "rs2": "24:20", "rs1": "19:15", "funct3": "14:12", "rd": "11:7",
                             "opcode": "6:0"},
                  "key": ["opcode", "funct3", "funct7"], "sources": ["rs1", "rs2"]},
            "I": {"fields": {"imm": "31:20", "rs1": "19:15", "funct3": "14:12", "rd": "11:7", "opcode": "6:0"},
                  "key": ["opcode", "funct3"], "sources": ["rs1"]},
            "B": {"fields": {"imm": ["31:31>12", "30:25>10:5", "11:8>4:1", "7:7>11"], "rs2": "24:20",
                             "rs1": "19:15", "funct3": "14:12", "opcode": "6:0"},
                  "key": ["opcode", "funct3"], "sources": ["rs1", "rs2"]},
            "J": {"fields": {"imm": ["31>20", "30:21>10:1", "20>11", "19:12>19:12"], "rd": "11:7",
                             "opcode": "6:0"},
                  "key": ["opcode"]},
        },
        "operand_types": {
            "x": {"kind": "register", "file": "gpr"},
            "csr": {"kind": "register", "file": "csr"},
            "simm12": {"kind": "immediate", "bits": 12, "signed": True},
            "b13": {"kind": "pcrel", "bits": 13, "base": "pc", "scale": 1},
            "j21": {"kind": "pcrel", "bits": 21, "base": "pc", "scale": 1},
        },
        "instruction": [
            {"name": "beq", "format": "B", "fixed": {"opcode": 0x63, "funct3": 0}, "syntax": "rs1, rs2, offset",
             "operands": {"rs1": "x", "rs2": "x", "offset": {"type": "b13", "field": "imm"}},
             "reads": ["rs1", "rs2"], "class": "branch", "path": "branch"},
            {"name": "jal", "format": "J", "fixed": {"opcode": 0x6f}, "syntax": "rd, offset",
             "operands": {"rd": "x", "offset": {"type": "j21", "field": "imm"}},
             "writes": ["rd"], "class": "jump", "path": "jal"},
            {"name": "add", "format": "R", "fixed": {"opcode": 0x33, "funct3": 0, "funct7": 0}, "syntax": "rd, rs1, rs2",
             "operands": {"rd": "x", "rs1": "x", "rs2": "x"}, "reads": ["rs1", "rs2"], "writes": ["rd"],
             "class": "alu", "path": "rtype"},
            {"name": "lw", "format": "I", "fixed": {"opcode": 0x03, "funct3": 2}, "syntax": "rd, offset(rs1)",
             "operands": {"rd": "x", "offset": {"type": "simm12", "field": "imm"}, "rs1": "x"},
             "reads": ["rs1"], "writes": ["rd"], "class": "load", "path": "load", "memory": {"size": 4}},
            {"name": "jalr", "format": "I", "fixed": {"opcode": 0x67, "funct3": 0}, "syntax": "rd, offset(rs1)",
             "operands": {"rd": "x", "offset": {"type": "simm12", "field": "imm"}, "rs1": "x"},
             "reads": ["rs1"], "writes": ["rd"], "class": "jump", "path": "jalr"},
            {"name": "csrrw", "format": "I", "fixed": {"opcode": 0x73, "funct3": 1}, "syntax": "rd, csr, rs1",
             "operands": {"rd": "x", "csr": {"type": "csr", "field": "imm"}, "rs1": "x"},
             "reads": ["csr", "rs1"], "writes": ["rd", "csr"], "class": "other", "path": "csr"},
        ],
    }


class Rv32i:
    """An IsaModule (backend/isa/base.py) with the tables that the generator writes, but no code to run programs."""

    def __init__(self, *more):
        """`more` are further instructions."""
        raw = rv32i()
        raw["instruction"] += more
        self.table = ModuleType("_table")
        exec(gen_isa.render_python(gen_isa.build(raw), "rv32i.py"), vars(self.table))
        self.id, self.name = self.table.ID, self.table.NAME
        self.registers, self.environment = self.table.REGISTERS, self.table.ENVIRONMENT
