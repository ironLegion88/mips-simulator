"""The registers of coprocessor 1, and floating-point numbers as the bits they hold."""
import math
import struct


def float_to_bits32(value):
    """IEEE-754 single bit pattern of a Python float (overflow rounds to +/-inf). A NaN is always the
    canonical one, as in MARS; the bits Python's own arithmetic leaves depend on the host processor."""
    if value != value:
        return 0x7FC00000
    try:
        return struct.unpack('<I', struct.pack('<f', value))[0]
    except OverflowError:
        return 0x7F800000 if value > 0 else 0xFF800000


def double_to_bits64(value):
    """IEEE-754 double bit pattern of a Python float; a NaN is always the canonical one."""
    if value != value:
        return 0x7FF8000000000000
    return struct.unpack('<Q', struct.pack('<d', value))[0]


def bits_to_float32(bits):
    return struct.unpack('<f', struct.pack('<I', bits & 0xFFFFFFFF))[0]


def bits_to_double(bits64):
    return struct.unpack('<d', struct.pack('<Q', bits64 & 0xFFFFFFFFFFFFFFFF))[0]


class MipsFPU:
    """
    State of the MIPS Coprocessor 1 (FPU): 32 registers and the condition flag.
    The simulator decodes and executes FPU instructions itself (MipsSimulator.execute).
    """
    def __init__(self):
        # 32 32-bit registers. Stored as unsigned 32-bit integers to exactly preserve bits.
        self.registers = [0] * 32
        self.fcc = False  # Floating Point Condition Code flag

    def _do_div(self, fs_val, ft_val):
        """Helper to handle IEEE-754 division by zero logic in Python."""
        try:
            return fs_val / ft_val
        except ZeroDivisionError:
            if fs_val == 0.0 or math.isnan(fs_val):
                return float('nan')
            else:
                # Determine sign of infinity
                fs_sign = math.copysign(1, fs_val)
                ft_sign = math.copysign(1, ft_val)
                return float('inf') if fs_sign == ft_sign else float('-inf')
