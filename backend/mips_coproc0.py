class MipsCoproc0:
    """
    Simulates MIPS Coprocessor 0 (System Control Coprocessor).
    Handles exception routing and core system registers.
    """
    BADVADDR = 8
    COUNT = 9
    COMPARE = 11
    STATUS = 12
    CAUSE = 13
    EPC = 14

    STATUS_EXL = 1 << 1
    STATUS_RESET = 0x0000FF11   # as in MARS: every interrupt enabled, user mode

    def __init__(self):
        # Register mappings based on standard MIPS architecture:
        # 8: BadVAddr, 9: Count, 11: Compare, 12: Status, 13: Cause, 14: EPC
        self.registers = {
            8: 0,
            9: 0,
            11: 0,
            12: self.STATUS_RESET,
            13: 0,
            14: 0,
        }
        # Registers written since the simulator last cleared this, Count's own ticking left out
        self.written = set()

    def read_reg(self, reg_num):
        """Reads from a CP0 register."""
        return self.registers.get(reg_num, 0)

    def write_reg(self, reg_num, value):
        """Writes to a CP0 register."""
        if reg_num in self.registers:
            self.registers[reg_num] = value & 0xFFFFFFFF
            self.written.add(reg_num)

    def tick(self):
        """Advances Count by one (called once per executed instruction)."""
        self.registers[self.COUNT] = (self.registers[self.COUNT] + 1) & 0xFFFFFFFF

    def eret(self):
        """Returns the exception return address and clears Status.EXL."""
        self.registers[self.STATUS] &= ~self.STATUS_EXL & 0xFFFFFFFF
        self.written.add(self.STATUS)
        return self.registers[self.EPC]

    def to_dict(self):
        return {
            "status": self.registers[self.STATUS],
            "cause": self.registers[self.CAUSE],
            "epc": self.registers[self.EPC],
            "badvaddr": self.registers[self.BADVADDR],
            "count": self.registers[self.COUNT],
            "compare": self.registers[self.COMPARE],
        }

    def trigger_exception(self, exc_code, epc_val, bad_vaddr=None):
        """
        Populates Coprocessor 0 registers for a given exception.
        exc_code: MIPS Exception Code (e.g., 4=AdEL, 5=AdES, 8=Sys, 9=Bp, 12=Ov, 15=FPE)
        epc_val: The program counter at the time of the exception.
        bad_vaddr: The offending address for address errors (0 included); None leaves BadVAddr alone.
        """
        # Save Program Counter
        self.registers[14] = epc_val & 0xFFFFFFFF

        # Save Bad Virtual Address if applicable (e.g. unaligned access)
        if bad_vaddr is not None:
            self.registers[8] = bad_vaddr & 0xFFFFFFFF
            self.written.add(8)

        # Update Cause register (ExcCode is in bits 2-6)
        current_cause = self.registers[13]
        # Clear bits 2-6
        current_cause &= 0xFFFFFF83
        # Set new ExcCode
        current_cause |= ((exc_code & 0x1F) << 2)
        self.registers[13] = current_cause

        # Enter exception level
        self.registers[12] |= self.STATUS_EXL
        self.written.update((12, 13, 14))
