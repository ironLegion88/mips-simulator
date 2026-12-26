"""MIPS32 as MARS 4.5 runs it. _table.py is generated from the TOML files in isa/mips32/."""
from backend.isa.mips32 import _table


class Mips32:
    """The IsaModule (backend/isa/base.py) of MIPS32."""
    id = _table.ID
    name = _table.NAME
    table = _table
    registers = _table.REGISTERS
    environment = _table.ENVIRONMENT

    # These files import this package for the tables, so they are imported only when one of them is needed

    def assembler(self):
        from backend.isa.mips32.assembler import MipsAssembler
        return MipsAssembler()

    def disassembler(self):
        from backend.isa.mips32.disassembler import MipsDisassembler
        return MipsDisassembler()

    def machine(self):
        from backend.isa.mips32.machine import MipsSimulator
        return MipsSimulator()


MODULE = Mips32()
