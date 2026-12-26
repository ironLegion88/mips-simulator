# backend/mips_disassembler.py
from backend.mips_consts import REGISTER_MAP_REV
from backend.isa import codec
from backend.isa.mips32._table import DECODE, FORMATS, INSTRUCTIONS, OPERAND_TYPES
import re

TEXT_BASE = 0x00400000
_OPERAND_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_HEX_DIGITS = re.compile(r"[0-9a-f]+")

# What a word that matches no instruction disassembles to, by its opcode group
_UNKNOWN = {
    0x00: lambda f: f"Unknown R-type (funct=0x{f['funct']:02x})",
    0x1C: lambda f: f"Unknown SPECIAL2 instruction (funct=0x{f['funct']:02x})",
    0x11: lambda f: f"Unknown COP1 instruction (fmt=0x{f['rs']:02x}, funct=0x{f['funct']:02x})",
    0x10: lambda f: f"Unknown COP0 instruction (rs=0x{f['rs']:02x})",
    0x01: lambda f: f"Unknown REGIMM instruction (opcode=0x1, rt={f['rt']})",
}


class MipsDisassembler:
    def _get_reg_name(self, reg_num):
        """Gets the canonical register name ($zero, $t0, etc.) from number."""
        return REGISTER_MAP_REV.get(reg_num, f"$?{reg_num}") # Fallback for unknown

    def _operand_text(self, type_name, value):
        """How an operand of the given type, holding the field value value, is written."""
        spec = OPERAND_TYPES[type_name]
        kind = spec["kind"]
        if kind == "register":
            if spec["file"] == "fpr":
                return f"$f{value}"
            if spec["file"] == "cp0":
                return f"${value}"
            return self._get_reg_name(value)
        if kind == "immediate":
            if spec["signed"] is False:
                # Logical and lui immediates in hex; shift amounts and break's code in decimal
                return f"0x{value:x}" if spec["bits"] == 16 else str(value)
            return str(codec.sign_extend(value, spec["bits"]))
        raise ValueError(f"operand type '{type_name}' cannot be disassembled")

    @staticmethod
    def _target(type_name, value, pc):
        """The address that a branch or jump operand at pc leads to; None for other operands."""
        spec = OPERAND_TYPES[type_name]
        if spec["kind"] == "pcrel":         # PC + 4 + offset * 4
            return (pc + 4 + codec.sign_extend(value, spec["bits"]) * spec["scale"]) & 0xFFFFFFFF
        if spec["kind"] == "pseudodirect":  # the target's low bits, with the top bits of the PC
            top = pc & ~((1 << (spec["bits"] + 2)) - 1) & 0xFFFFFFFF
            return (value * spec["scale"]) | top
        return None

    def _targets(self, word, pc):
        """The addresses that the instruction at pc may branch or jump to."""
        index = codec.lookup(DECODE, word)
        if index is None:
            return set()
        entry = INSTRUCTIONS[index]
        fields = FORMATS[entry["format"]]["fields"]
        targets = {self._target(type_name, codec.extract(word, fields[field]), pc) for _, type_name, field in entry["operands"]}
        return targets - {None}

    def disassemble_instruction(self, machine_code_int, pc=0x00400000, labels=None):
        """The text of one instruction word at pc. A branch or jump names its target's label, if labels
        (address -> name) has one, or else its address."""
        index = codec.lookup(DECODE, machine_code_int)
        if index is None:
            opcode = (machine_code_int >> 26) & 0x3F
            fields = {"rs": (machine_code_int >> 21) & 0x1F, "rt": (machine_code_int >> 16) & 0x1F,
                      "funct": machine_code_int & 0x3F}
            if opcode in _UNKNOWN:
                return _UNKNOWN[opcode](fields)
            return f"Unknown Instruction (opcode=0x{opcode:02x})"

        entry = INSTRUCTIONS[index]
        fields = FORMATS[entry["format"]]["fields"]
        values = {name: codec.extract(machine_code_int, fields[field]) for name, _, field in entry["operands"]}
        tokens = [t.strip() for t in entry["syntax"].split(",")] if entry["syntax"] else []
        # A leading operand that holds its default is left out: jalr $ra, $t0 is written jalr $t0
        for name, default in entry["defaults"].items():
            if values[name] != default:
                break
            tokens.pop(0)
        texts = {}
        for name, type_name, _ in entry["operands"]:
            target = self._target(type_name, values[name], pc)
            texts[name] = (self._operand_text(type_name, values[name]) if target is None
                           else (labels or {}).get(target, f"0x{target:08x}"))
        rendered = [_OPERAND_NAME.sub(lambda m: texts[m.group(0)], token) for token in tokens]
        return " ".join([entry["name"], ", ".join(rendered)]) if rendered else entry["name"]

    @staticmethod
    def _parse_word(line):
        """The word that a line of hex holds, padded on the left. Raises ValueError for anything else."""
        if not isinstance(line, str):
            raise ValueError(f"Expected a string of hex digits, got {line!r}")
        digits = line.strip().lower().removeprefix("0x")
        if not _HEX_DIGITS.fullmatch(digits):
            raise ValueError(f"Not a hexadecimal number: '{line.strip()}'")
        if len(digits) > 8:
            raise ValueError(f"Too long for a 32-bit word (at most 8 hex digits): '{line.strip()}'")
        return int(digits, 16)

    def disassemble(self, machine_code_hex_lines):
        """The text of a list of hex words at 0x00400000, and an error for each line that is not a word.

        Returns 'assembly_code' and 'errors'. The text has one line for each word, and an "Error line N"
        line in place of a bad one. Words that a branch or jump leads to have a label such as
        L_00400008, and one that stands for the end of the program comes on a line of its own, so the text
        assembles to the same words. Each error has 'line', 'message' and 'text' like the assembler's.
        Empty lines are skipped.
        """
        rows = []           # (address and word), or the text that stands for a bad line
        errors = []
        current_pc = TEXT_BASE

        for line_num, line in enumerate(machine_code_hex_lines, 1):
            if isinstance(line, str) and not line.strip():
                continue
            try:
                word = self._parse_word(line)
            except ValueError as e:
                errors.append({"line": line_num, "message": str(e), "text": str(line)})
                rows.append(f"Error line {line_num}: Invalid hex input")
                continue
            rows.append((current_pc, word))
            current_pc += 4

        targets = {target for row in rows if isinstance(row, tuple) for target in self._targets(row[1], row[0])}
        labels = {target: f"L_{target:08x}" for target in targets if TEXT_BASE <= target <= current_pc}
        assembly_lines = []
        for row in rows:
            if isinstance(row, tuple):
                pc, word = row
                text = self.disassemble_instruction(word, pc, labels)
                assembly_lines.append(f"{labels[pc]}: {text}" if pc in labels else text)
            else:
                assembly_lines.append(row)
        if current_pc in labels:
            assembly_lines.append(f"{labels[current_pc]}:")

        return {"assembly_code": "\n".join(assembly_lines), "errors": errors}
