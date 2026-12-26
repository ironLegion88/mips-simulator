import math

from backend.isa.mips32.assembler import MipsAssembler
from backend.isa.mips32.fpu import bits_to_double, bits_to_float32
from backend.isa.mips32.machine import MipsSimulator


def run(src):
    result = MipsAssembler().assemble(src)
    assert not result["errors"], result["errors"]
    sim = MipsSimulator()
    assert sim.load_program([m["hex"] for m in result["machine_code"]], result["data_segment"])
    return sim.run()


def test_div_s_by_zero_follows_ieee754():
    state = run("""
        li.s $f2, 5.0
        li.s $f3, -5.0
        mtc1 $zero, $f4
        div.s $f6, $f2, $f4      # +inf
        div.s $f8, $f3, $f4      # -inf
        div.s $f10, $f4, $f4     # NaN
    """)
    regs = state["fpu"]["registers"]
    assert bits_to_float32(regs[6]) == math.inf
    assert bits_to_float32(regs[8]) == -math.inf
    assert math.isnan(bits_to_float32(regs[10]))


def test_nan_divided_by_zero_stays_nan():
    state = run("""
        mtc1 $zero, $f4
        mtc1 $zero, $f5
        div.s $f6, $f4, $f4      # NaN
        div.s $f8, $f6, $f4
        div.d $f10, $f4, $f4     # NaN
        div.d $f12, $f10, $f4
    """)
    regs = state["fpu"]["registers"]
    assert math.isnan(bits_to_float32(regs[8]))
    assert math.isnan(bits_to_double(regs[12] | (regs[13] << 32)))


def test_div_d_by_zero_follows_ieee754():
    state = run("""
        li.d $f2, 5.0
        mtc1 $zero, $f4
        mtc1 $zero, $f5
        div.d $f6, $f2, $f4      # +inf
        div.d $f8, $f4, $f4      # NaN
    """)
    regs = state["fpu"]["registers"]
    assert bits_to_double(regs[6] | (regs[7] << 32)) == math.inf
    assert math.isnan(bits_to_double(regs[8] | (regs[9] << 32)))
