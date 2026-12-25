import math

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
