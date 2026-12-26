class MipsMMU:
    """
    The path every load and store takes to memory. Addresses are not translated; MipsSimulator checks
    them against the memory map. A device mapped at 0xffff0000 would be routed from here; none is
    attached, so its registers behave as plain memory, as in MARS with no device tool connected.
    """
    def __init__(self, simulator):
        self.simulator = simulator

    def read_memory(self, address, num_bytes):
        return self.simulator._read_memory_raw(address, num_bytes)

    def read_memory_unsigned(self, address, num_bytes):
        return self.simulator._read_memory_unsigned_raw(address, num_bytes)

    def write_memory(self, address, value, num_bytes):
        return self.simulator._write_memory_raw(address, value, num_bytes)
