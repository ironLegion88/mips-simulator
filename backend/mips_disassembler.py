# backend/mips_disassembler.py
from backend.mips_consts import REGISTER_MAP_REV
from backend.isa import codec
from backend.isa.mips32._table import DECODE, FORMATS, INSTRUCTIONS, OPERAND_TYPES
import logging
import re

logger = logging.getLogger(__name__)

_OPERAND_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

# What a word that matches no instruction disassembles to, by its opcode group
_UNKNOWN = {
    0x00: lambda f: f"Unknown R-type (funct=0x{f['funct']:02x})",
    0x1C: lambda f: f"Unknown SPECIAL2 instruction (funct=0x{f['funct']:02x})",
    0x11: lambda f: f"Unknown COP1 instruction (fmt=0x{f['rs']:02x}, funct=0x{f['funct']:02x})",
    0x10: lambda f: f"Unknown COP0 instruction (rs=0x{f['rs']:02x})",
    0x01: lambda f: f"Unknown REGIMM instruction (opcode=0x1, rt={f['rt']})",
}


class MipsDisassembler:
    def __init__(self):
        self.errors = [] # Store errors encountered during disassembly

    def _get_reg_name(self, reg_num):
        """Gets the canonical register name ($zero, $t0, etc.) from number."""
        return REGISTER_MAP_REV.get(reg_num, f"$?{reg_num}") # Fallback for unknown

    def _operand_text(self, type_name, value, pc):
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
                # Logical and lui immediates in hex; shift amounts in decimal
                return f"0x{value:x}" if spec["bits"] >= 16 else str(value)
            return str(codec.sign_extend(value, spec["bits"]))
        if kind == "pcrel":         # the target address: PC + 4 + offset * 4
            return f"0x{pc + 4 + codec.sign_extend(value, spec['bits']) * spec['scale']:08x}"
        if kind == "pseudodirect":  # the target's low bits, with the top bits of the PC
            top = pc & ~((1 << (spec["bits"] + 2)) - 1) & 0xFFFFFFFF
            return f"0x{(value * spec['scale']) | top:08x}"
        raise ValueError(f"operand type '{type_name}' cannot be disassembled")

    def disassemble_instruction(self, machine_code_int, pc=0x00400000):
        """ Disassembles a single 32-bit machine code integer. Uses PC for branch/jump label calculation. """
        self.errors = [] # Clear errors for this specific instruction

        if not isinstance(machine_code_int, int):
             self.errors.append({"message": "Invalid machine code format, expected integer"})
             return "Error: Invalid input type"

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
        texts = {name: self._operand_text(type_name, values[name], pc) for name, type_name, _ in entry["operands"]}
        rendered = [_OPERAND_NAME.sub(lambda m: texts[m.group(0)], token) for token in tokens]
        return " ".join([entry["name"], ", ".join(rendered)]) if rendered else entry["name"]

    def disassemble(self, machine_code_hex_lines):
        """ Main method to disassemble list of hex strings. Returns dict with 'assembly_code' and 'errors'. """
        assembly_lines = []
        self.errors = [] # Clear errors from previous runs
        # Assume base address for PC calculations if needed for context
        current_pc = 0x00400000 # Base text address for context

        for i, hex_line in enumerate(machine_code_hex_lines):
            line_num = i + 1
            try:
                # Sanitize input hex string
                hex_line = hex_line.strip().lower()
                if not hex_line: continue # Skip empty lines
                if hex_line.startswith("0x"): hex_line = hex_line[2:]

                # Validate hex format and length
                if len(hex_line) > 8: raise ValueError(f"Invalid hex length: '{hex_line}' (max 8 digits)")
                if not all(c in '0123456789abcdef' for c in hex_line): raise ValueError(f"Invalid hex character found: '{hex_line}'")

                # Pad if necessary (e.g., user enters 'c' instead of '0000000c')
                machine_code_int = int(hex_line.zfill(8), 16) # Pad with leading zeros to 8 digits

                # Disassemble the single instruction, passing current PC
                asm_line = self.disassemble_instruction(machine_code_int, current_pc)

                if self.errors: # Check if disassemble_instruction added errors for this line
                    # Use the specific error message if available
                    assembly_lines.append(f"Error line {line_num}: {self.errors[-1]['message']}")
                else:
                    assembly_lines.append(asm_line)

                current_pc += 4 # Increment PC for the next instruction's context

            except ValueError as e:
                self.errors.append({"line": line_num, "message": f"Invalid hex format/value: {e}"})
                assembly_lines.append(f"Error line {line_num}: Invalid hex input")
            except Exception as e:
                 logger.error(f"Unexpected error during disassembly on line {line_num}: {e}", exc_info=True)
                 self.errors.append({"line": line_num, "message": f"Internal error during disassembly: {e}"})
                 assembly_lines.append(f"Error line {line_num}: Internal error")

        return {"assembly_code": "\n".join(assembly_lines), "errors": self.errors}