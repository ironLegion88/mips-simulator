"""MIPS32 as MARS 4.5 runs it. _table.py is generated from the TOML files in isa/mips32/."""
from backend.isa.mips32 import _table


class Mips32:
    """The IsaModule (backend/isa/base.py) of MIPS32."""
    id = _table.ID
    name = _table.NAME
    table = _table
    registers = _table.REGISTERS
    environment = _table.ENVIRONMENT

    # The code behind these imports this package for the tables, so they import it only when they are called

    def assembler(self):
        from backend.mips_assembler import MipsAssembler
        return MipsAssembler()

    def disassembler(self):
        from backend.mips_disassembler import MipsDisassembler
        return MipsDisassembler()

    def machine(self):
        from backend.mips_simulator import MipsSimulator
        return MipsSimulator()


MODULE = Mips32()
