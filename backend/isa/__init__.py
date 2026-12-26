"""The instruction sets that the core can assemble and run, by id.

An instruction set is a module that provides what base.py calls an IsaModule. It is imported when it is first
asked for: its own code imports this package, and tools/gen_isa.py uses codec.py before any table exists.
"""
import importlib

DEFAULT = "mips32"
MODULES = {"mips32": "backend.isa.mips32"}


def module(isa=DEFAULT):
    """The IsaModule with this id. Raises ValueError if there is none."""
    if isa not in MODULES:
        raise ValueError(f"unknown instruction set {isa!r}; there is {', '.join(MODULES)}")
    return importlib.import_module(MODULES[isa]).MODULE
