"""In-memory files for the file syscalls (13 to 16), with MARS 4.5's descriptor rules.

Programs never reach the host's file system. Files live as long as the loaded program: loading or
resetting starts with none.
"""

READ, WRITE, APPEND = 0, 1, 9       # the only flags open accepts, as in MARS
STDIN, STDOUT, STDERR = 0, 1, 2
MAX_DESCRIPTORS = 32


class VirtualFileSystem:
    """File contents by name, and a table of open descriptors.

    A file's bytearray only ever grows; truncating a file gives it a new one. So a snapshot can share
    the arrays and remember their lengths, and undoing a long run of writes copies nothing."""

    def __init__(self):
        self.files = {}         # name -> bytearray
        self.stdin = b""        # what is left of the last console line read through descriptor 0
        # descriptor -> (name, flags, position)
        self.table = {STDIN: ("STDIN", READ, 0), STDOUT: ("STDOUT", WRITE, 0), STDERR: ("STDERR", WRITE, 0)}

    def snapshot(self):
        return {name: (data, len(data)) for name, data in self.files.items()}, dict(self.table), self.stdin

    def restore(self, snapshot):
        files, table, self.stdin = snapshot
        self.table = dict(table)
        self.files = {}
        for name, (data, length) in files.items():
            del data[length:]
            self.files[name] = data

    def open(self, name, flags):
        """Returns the lowest free descriptor, or -1 for other flags, a name that is already open, a
        full table, or a missing file opened for reading."""
        if flags not in (READ, WRITE, APPEND) or any(entry[0] == name for entry in self.table.values()):
            return -1
        fd = next((n for n in range(MAX_DESCRIPTORS) if n not in self.table), None)
        if fd is None:
            return -1
        # MARS takes the descriptor before it looks for the file, and keeps it (and the name) in use
        # until the program closes it, even though a missing file makes open return -1.
        self.table[fd] = (name, flags, 0)
        if flags == READ:
            return fd if name in self.files else -1
        if flags == WRITE or name not in self.files:
            self.files[name] = bytearray()
        return fd

    def read(self, fd, length):
        """Returns up to length bytes from the descriptor's position (b"" at the end of the file), or
        None if it is not open for reading. Descriptor 0 gives what is left in stdin."""
        if fd == STDIN:
            data, self.stdin = self.stdin[:length], self.stdin[length:]
            return data
        entry = self.table.get(fd)
        if entry is None or entry[1] != READ or entry[0] not in self.files:
            return None
        name, flags, position = entry
        data = bytes(self.files[name][position:position + length])
        self.table[fd] = (name, flags, position + len(data))
        return data

    def write(self, fd, data):
        """Appends data to the file. Returns its length, or -1 if fd is not open for writing."""
        entry = self.table.get(fd)
        if entry is None or not entry[1] & WRITE:
            return -1
        if fd not in (STDOUT, STDERR):
            self.files[entry[0]] += data
        return len(data)

    def close(self, fd):
        if fd > STDERR:
            self.table.pop(fd, None)
