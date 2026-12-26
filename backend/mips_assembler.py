# backend/mips_assembler.py
import re
import logging
import codecs # Import codecs module for unescaping
# Use absolute imports relative to backend package
from backend.mips_consts import (
    REGISTER_MAP, PSEUDO_INSTRUCTIONS, PSEUDO_HANDLERS, PSEUDO_SIZE_ESTIMATE, DIRECTIVES,
    FP_REGISTER_MAP, parse_int, split_operands, address_value,
)
from backend.isa import codec
from backend.isa.mips32._table import FORMATS, INSTRUCTIONS, OPERAND_TYPES, REAL
import struct

# jalr reads both of its operands before giving up, so `jalr $foo, $bar` reports both bad names
_PARSE_EVERY_OPERAND = {"jalr"}

# Data directives that are automatically aligned to their natural size (MARS turns this off with .align 0)
AUTO_ALIGN_DIRECTIVES = {'.half': 2, '.word': 4, '.float': 4, '.double': 8}
# Bytes per value of the directives that take a list of values
DATA_VALUE_SIZE = {'.byte': 1, '.half': 2, '.word': 4, '.float': 4, '.double': 8}
_REPEAT_RE = re.compile(r'^(.*\S)\s*:\s*(0[xX][0-9a-fA-F]+|[0-9]+)$')


def _repeated(arg):
    """A data value written 'value:count', as in '.word 0:100', is (value, count); any other is (arg, 1)."""
    m = _REPEAT_RE.match(arg.strip())
    return (m.group(1), parse_int(m.group(2))) if m else (arg, 1)

logger = logging.getLogger(__name__)
# Basic configuration if running standalone for debugging
# logging.basicConfig(level=logging.DEBUG)


def _strip_comment(line):
    """Returns line without its '#' comment. A '#' inside a double-quoted string or a
    single-quoted character is text, and a backslash inside quotes escapes the next character."""
    quote = None
    escaped = False
    for i, ch in enumerate(line):
        if quote:
            if escaped:
                escaped = False
            elif ch == '\\':
                escaped = True
            elif ch == quote:
                quote = None
        elif ch in ('"', "'"):
            quote = ch
        elif ch == '#':
            return line[:i]
    return line

class MipsAssembler:
    def __init__(self):
        self.symbol_table = {}
        self.data_segment = bytearray() # Store data segment contents
        self.current_address = 0
        self.base_text_address = 0x00400000
        self.base_data_address = 0x10010000
        self.parsed_lines = [] # Store detailed parsed info from first pass
        self.machine_code = [] # Stores generated integer machine code words
        self.errors = []
        self.in_data_segment = False
        # Address counter of each section; the current section's counter lives in current_address
        self.section_address = {"text": self.base_text_address, "data": self.base_data_address}
        self.address_to_line_map = {} # Map address -> original source line number
        self.address_to_file_map = {} # and -> its file's name, for a program made of files
        self._file = None             # the file of the line being assembled, if it has a name

    def _start_pass(self):
        """Every pass starts in .text with both section counters at their base addresses."""
        self.section_address = {"text": self.base_text_address, "data": self.base_data_address}
        self.current_address = self.base_text_address
        self.in_data_segment = False
        self.auto_align = True
        self._file = None

    def _enter_file(self, name):
        """Goes on to a line of the named file. Every file starts in .text, as in MARS."""
        if name != self._file:
            self._file = name
            self._enter_section(data=False)

    def _entry_point(self):
        """Where execution starts: main, when the program declares it .globl and it labels an
        instruction (MARS's "start at main"); None means the first instruction."""
        address = self.symbol_table.get("main")
        if "main" not in self.global_symbols or address is None:
            return None
        if not self.base_text_address <= address < self.base_text_address + 4 * len(self.machine_code):
            return None
        return address

    def _align_data(self, boundary):
        """Advances the data address to a multiple of boundary. Labels at the unaligned address
        move with it, so a label on (or just before) an aligned directive names the data rather
        than the padding, as in MARS."""
        misalign = self.current_address % boundary
        if not misalign:
            return
        aligned = self.current_address + boundary - misalign
        for label, address in self.symbol_table.items():
            if address == self.current_address:
                self.symbol_table[label] = aligned
        self.current_address = aligned

    def _enter_section(self, data):
        """Makes .data (data=True) or .text the current section. Each section keeps its own
        address counter, so returning to a section continues where it left off, as in MARS."""
        if data == self.in_data_segment:
            return
        leaving, entering = ("data", "text") if self.in_data_segment else ("text", "data")
        self.section_address[leaving] = self.current_address
        self.current_address = self.section_address[entering]
        self.in_data_segment = data

    def _add_error(self, line_num, message, instruction_text=""):
        """Adds an error in the current file, preventing duplicates for the same line/message."""
        if not any(err['line'] == line_num and err['message'] == message for err in self._errors_here()):
             logger.debug(f"Adding error: Line {line_num}, Msg: {message}, Text: '{instruction_text}'")
             error = {"line": line_num, "message": message, "text": instruction_text}
             if self._file is not None:
                 error["file"] = self._file
             self.errors.append(error)

    def _errors_here(self):
        """The errors in the current file."""
        return [error for error in self.errors if error.get("file") == self._file]

    def _parse_register(self, reg_str, line_num, instruction_text):
        """Converts register name ($t0, $3, etc.) to its number."""
        if not reg_str:
             self._add_error(line_num, "Empty register operand.", instruction_text)
             return None
        reg_str_lower = reg_str.lower()
        if reg_str_lower not in REGISTER_MAP:
            self._add_error(line_num, f"Invalid register name: '{reg_str}'", instruction_text)
            return None
        return REGISTER_MAP[reg_str_lower]

    def _parse_immediate(self, imm_str, line_num, instruction_text, bits=16, signed=True):
        """Converts immediate string (dec/hex) to int, checks range."""
        if not imm_str:
             self._add_error(line_num, "Empty immediate value.", instruction_text)
             return None
        try:
            val = parse_int(imm_str)
        except ValueError:
            self._add_error(line_num, f"Invalid immediate value: '{imm_str}'", instruction_text)
            return None

        # Range checking
        if signed:
            min_val, max_val = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
            if not (min_val <= val <= max_val):
                self._add_error(line_num, f"Immediate '{imm_str}' out of range for {bits}-bit signed value ({min_val} to {max_val})", instruction_text)
                return None
            # Return the value masked to 'bits' width for encoding (handles 2's complement)
            return val & ((1 << bits) - 1)
        else: # Unsigned
            min_val, max_val = 0, (1 << bits) - 1
            if not (min_val <= val <= max_val):
                 self._add_error(line_num, f"Immediate '{imm_str}' out of range for {bits}-bit unsigned value ({min_val} to {max_val})", instruction_text)
                 return None
            return val # Already positive and within range

    def _encode_data_value(self, directive, val_str, line_num, original_text):
        """The little-endian bytes of one .byte/.half/.word/.float/.double value, or None after
        adding an error. A .word may name a label, whose address it stores. .byte and .half take
        a signed or an unsigned value of their width, as MARS stores both."""
        size = DATA_VALUE_SIZE[directive]
        if directive in (".float", ".double"):
            try:
                if "_" in val_str:      # allowed by Python, but not by MARS
                    raise ValueError
                return struct.pack('<f' if directive == ".float" else '<d', float(val_str))
            except ValueError:
                self._add_error(line_num, f"Invalid value for {directive}: '{val_str}'", original_text)
            except OverflowError:
                self._add_error(line_num, f"Value '{val_str}' out of range for {directive}", original_text)
            return None
        try:
            val = parse_int(val_str)
        except ValueError:
            if directive != ".word":
                self._add_error(line_num, f"Invalid value for {directive}: '{val_str}'", original_text)
                return None
            found = address_value(val_str.strip(), self.symbol_table)
            if isinstance(found, str):
                self._add_error(line_num, found if found.startswith("Undefined label")
                                else f"Invalid value for .word: '{val_str}'", original_text)
                return None
            val = found[0]
        bits = 8 * size
        if not -(1 << (bits - 1)) <= val < (1 << bits):
            self._add_error(line_num, f"Value '{val_str}' out of range for {directive}", original_text)
            return None
        return (val & ((1 << bits) - 1)).to_bytes(size, byteorder='little')

    def _parse_string_list(self, args_str, directive, line_num, original_line):
        """Operands of .ascii/.asciiz: one or more double-quoted strings separated by commas
        (MARS also accepts spaces). Returns the unescaped strings; on a malformed operand, adds
        an error and returns the strings read before it."""
        strings = []
        pos, n = 0, len(args_str)
        while pos < n:
            ch = args_str[pos]
            if ch.isspace() or ch == ',':
                pos += 1
                continue
            if ch != '"':
                token = re.match(r'[^\s,]+', args_str[pos:]).group(0)
                self._add_error(line_num, f"{directive} expects double-quoted strings separated by commas, got {token}", original_line)
                return strings
            end = pos + 1
            while end < n and args_str[end] != '"':
                end += 2 if args_str[end] == '\\' else 1 # \" does not end the string
            if end >= n:
                self._add_error(line_num, f"Unterminated string for {directive}: {args_str[pos:]}", original_line)
                return strings
            raw_string = args_str[pos + 1:end]
            try:
                # 'unicode_escape' handles \n, \t, \\, \" and the other C-style escapes
                strings.append(codecs.decode(raw_string, 'unicode_escape'))
            except Exception as e:
                self._add_error(line_num, f"Error decoding string literal for {directive}: {e}", original_line)
                strings.append(raw_string) # Fallback to raw string on error
            pos = end + 1
        if not strings:
            self._add_error(line_num, f"{directive} expects at least one double-quoted string", original_line)
        return strings

    def _parse_line(self, line, line_num):
        """ Parses a raw line into its components (label, directive, instruction, operands). """
        original_line = line
        line = _strip_comment(line).strip()
        if not line:
            return None # Skip empty/comment lines

        # --- Check for Label ---
        label_match = re.match(r'^\s*([a-zA-Z_][a-zA-Z0-9_]*):\s*(.*)', line)
        label = None
        if label_match:
            label = label_match.group(1)
            line = label_match.group(2).strip()

        if not line: # Line could just be a label
            return {"type": "label_only", "label": label, "line_num": line_num, "original_text": original_line}

        # --- Check for Directive ---
        if line.startswith('.'):
            parts = re.split(r'\s+', line, maxsplit=1) # Use maxsplit keyword
            directive = parts[0].lower()
            args_str = parts[1] if len(parts) > 1 else ""
            args = []
            # String directives take a list of quoted strings, with escape sequences
            if directive in ['.asciiz', '.ascii']:
                 args = self._parse_string_list(args_str, directive, line_num, original_line)
            elif args_str: # For other directives like .word, .byte, .space, .globl
                args = split_operands(args_str)

            # Validate directive name
            if directive not in DIRECTIVES:
                 self._add_error(line_num, f"Unknown directive: '{directive}'", original_line)
                 # Still return a structure so parsing continues, but mark as invalid?
                 # Or return None here to fully ignore? Let's return structure.

            return {"type": "directive", "label": label, "directive": directive, "args": args, "line_num": line_num, "original_text": original_line}

        # --- Assume Instruction ---
        parts = re.split(r'\s+', line, maxsplit=1) # Use maxsplit keyword
        instruction = parts[0].lower()
        operands_str = parts[1] if len(parts) > 1 else ""

        # Split operands by comma (not inside a quoted character), trim whitespace
        operands = split_operands(operands_str)

        return {
            "type": "instruction",
            "label": label,
            "instruction": instruction,
            "operands": operands,
            "line_num": line_num,
            "original_text": original_line
        }

    def _pseudo_size(self, parsed, known_symbols):
        """Exact size in bytes of a pseudo-instruction, using the best symbol table available."""
        handler_key = PSEUDO_INSTRUCTIONS[parsed["instruction"]]
        handler_func = PSEUDO_HANDLERS.get(handler_key)
        symbols = known_symbols if known_symbols is not None else self.symbol_table
        expanded = None
        if handler_func:
            try:
                expanded = handler_func(dict(parsed), symbols, self.current_address)
            except Exception:
                expanded = None
        if isinstance(expanded, list) and expanded:
            return 4 * len(expanded)
        return 4 * PSEUDO_SIZE_ESTIMATE.get(handler_key, 1)

    def first_pass(self, lines_data, known_symbols=None):
        """ Pass 1: Build symbol table, parse lines, handle basic directives for address calculation.
        known_symbols: symbol table from a previous iteration, used to size pseudo-instructions exactly. """
        self.symbol_table = {}
        self.global_symbols = set()
        self.parsed_lines = []
        self.errors = []
        self._start_pass()

        logger.debug("--- Starting First Pass ---")
        for line_obj in lines_data:
            self._enter_file(line_obj['filename'])
            line_num = line_obj['line_num']
            line = line_obj['text']
            parsed = self._parse_line(line, line_num)
            if not parsed: continue
            
            parsed['filename'] = line_obj['filename']

            # .half/.word/.float/.double are aligned to their natural size; labels move with them
            if (parsed["type"] == "directive" and self.in_data_segment and self.auto_align
                    and parsed["directive"] in AUTO_ALIGN_DIRECTIVES):
                self._align_data(AUTO_ALIGN_DIRECTIVES[parsed["directive"]])

            # Assign current address *before* potentially modifying it for the current item
            parsed["address"] = self.current_address
            original_text = parsed["original_text"] # Cache for logging/errors

            if parsed.get("label"):
                label = parsed["label"]
                if label in self.symbol_table:
                    self._add_error(line_num, f"Duplicate label definition: {label}", original_text)
                else:
                    # Ensure label doesn't conflict with instruction names etc. (optional check)
                    self.symbol_table[label] = self.current_address
                    logger.debug(f"Pass 1: Label '{label}' defined at address 0x{self.current_address:08x}")

            # Handle section switching first
            if parsed["type"] == "directive" and parsed["directive"] in (".data", ".text"):
                self._enter_section(parsed["directive"] == ".data")
                if parsed["directive"] == ".data":
                    self.auto_align = True # Every .data undoes an earlier .align 0, as in MARS
                logger.debug(f"Pass 1: In {parsed['directive']} at 0x{self.current_address:08x}")
                # Store the parsed line even if it's just the directive
                self.parsed_lines.append(parsed)
                continue # Directive itself takes no space

            # Handle directives that allocate space/data OR declare symbols
            if parsed["type"] == "directive":
                 directive = parsed["directive"]
                 args = parsed["args"]
                 increment = 0

                 # --- Handle Symbol Declaration Directives ---
                 if directive in [".globl", ".extern"]:
                     if not args:
                         self._add_error(line_num, f"Directive '{directive}' requires at least one symbol argument", original_text)
                     else:
                         logger.debug(f"Pass 1: Parsed '{directive}' for symbols: {', '.join(args)}")
                         if directive == ".globl": self.global_symbols.update(args)
                     # These directives do not take space or change the current address
                     self.parsed_lines.append(parsed) # Store parsed line
                     continue # Move to next line

                 # --- Handle Data Allocation/Alignment Directives ---
                 if not self.in_data_segment:
                      # Only allow these directives in .data segment
                      self._add_error(line_num, f"Directive '{directive}' only allowed in .data segment", original_text)
                      self.parsed_lines.append(parsed) # Store parsed line anyway
                      continue

                 elif directive in DATA_VALUE_SIZE:
                     increment = DATA_VALUE_SIZE[directive] * sum(_repeated(a)[1] for a in args)
                 elif directive == ".space":
                     if len(args) == 1:
                         try: increment = int(args[0])
                         except ValueError: self._add_error(line_num, f"Invalid size for .space: {args[0]}", original_text)
                     else: self._add_error(line_num, ".space expects one argument (size in bytes)", original_text)
                 elif directive in (".asciiz", ".ascii"):
                     # .asciiz ends each string in the list with its own NUL, as in MARS;
                     # malformed operands were reported by _parse_string_list
                     terminator = 1 if directive == ".asciiz" else 0
                     increment = sum(len(s.encode('ascii', 'ignore')) + terminator for s in args)
                 elif directive == ".align":
                     if len(args) == 1:
                         try:
                             n = int(args[0])
                             if n < 0 or (1 << n) > 16384: raise ValueError("Alignment must be power of 2 (0-14)")
                             if n == 0:
                                 # .align 0 turns off automatic alignment until the next .data, as in MARS
                                 self.auto_align = False
                             else:
                                 self._align_data(1 << n)
                         except ValueError: self._add_error(line_num, f"Invalid alignment value for .align: {args[0]} (must be 0-14)", original_text)
                     else: self._add_error(line_num, ".align expects one argument (power of 2 exponent)", original_text)
                 elif directive not in DIRECTIVES:
                     # Error for unknown directive added during parsing, just skip here
                     pass
                 # Add other directives (.float, .double) if needed

                 self.current_address += increment
                 logger.debug(f"Pass 1: Directive '{directive}' at 0x{parsed['address']:08x}, incremented address by {increment} to 0x{self.current_address:08x}")


            # Handle instructions (only estimate size for now, expansion happens later)
            elif parsed["type"] == "instruction":
                 if self.in_data_segment:
                     self._add_error(line_num, "Instructions not allowed in .data segment", original_text)
                 else:
                     # Estimate size - assume 4 bytes unless known pseudo-op expands
                     instr_name = parsed["instruction"]
                     estimated_increment = 4
                     if instr_name in PSEUDO_INSTRUCTIONS:
                         # Size the expansion exactly (li/la can be 1 or 2 instructions)
                         estimated_increment = self._pseudo_size(parsed, known_symbols)
                     self.current_address += estimated_increment
                     logger.debug(f"Pass 1: Instruction '{instr_name}' at 0x{parsed['address']:08x}, estimated increment {estimated_increment}, next addr 0x{self.current_address:08x}")


            # Store the parsed line info after processing (ensure this is done for all valid parsed types)
            self.parsed_lines.append(parsed)
        logger.debug("--- First Pass Complete ---")


    def second_pass(self):
        """ Pass 2: Expand pseudo instructions, resolve labels, generate machine code and data segment. """
        final_instructions = [] # List to hold only *base* instructions after expansion
        self.machine_code = [] # Reset machine code list (stores integers)
        self.data_segment = bytearray() # Reset data segment
        self._start_pass()
        self.address_to_line_map = {} # Reset maps for this assembly run
        self.address_to_file_map = {}

        logger.debug("--- Starting Second Pass ---")

        # --- Pass 2a: Expand Pseudo Instructions, Calculate Final Addresses, Build Data Segment ---
        logger.debug("--- Pass 2a: Expanding Pseudo-instructions, Calculating Addresses, Building Data ---")
        for parsed_line in self.parsed_lines:
            self._enter_file(parsed_line["filename"])
            line_num = parsed_line["line_num"]
            original_text = parsed_line["original_text"]

            # Handle section switching
            if parsed_line["type"] == "directive" and parsed_line["directive"] in (".data", ".text"):
                self._enter_section(parsed_line["directive"] == ".data")
                logger.debug(f"Pass 2a: In {parsed_line['directive']} at 0x{self.current_address:08x}")
                continue # Directive itself takes no space

            # Process instructions (expand if pseudo) in .text segment
            if parsed_line["type"] == "instruction" and not self.in_data_segment:
                instruction_name = parsed_line["instruction"]
                expanded_base_instructions = []

                # Check if it's a pseudo-instruction first
                if instruction_name in PSEUDO_INSTRUCTIONS:
                    handler_key = PSEUDO_INSTRUCTIONS[instruction_name]
                    handler_func = PSEUDO_HANDLERS.get(handler_key)

                    if handler_func:
                        try:
                            parsed_line_with_context = {**parsed_line, "original_text": original_text, "line_num": line_num}
                            expanded = handler_func(parsed_line_with_context, self.symbol_table, self.current_address)

                            if expanded is None:
                                logger.warning(f"Pass 2a: Expansion failed for '{instruction_name}' on line {line_num}")
                                self._add_error(line_num, f"Invalid operands for pseudo-instruction '{instruction_name}'", original_text)
                                expanded_base_instructions = []
                            elif isinstance(expanded, str):      # the expansion's own error message
                                self._add_error(line_num, expanded, original_text)
                                expanded_base_instructions = []
                            else:
                                expanded_base_instructions = expanded if isinstance(expanded, list) else [expanded]
                        except Exception as e:
                            logger.error(f"Exception during expansion of '{instruction_name}' on line {line_num}: {e}", exc_info=True)
                            self._add_error(line_num, f"Internal error expanding pseudo-instruction '{instruction_name}': {e}", original_text)
                            expanded_base_instructions = []
                    else:
                        self._add_error(line_num, f"Internal Error: No handler found for pseudo-instruction key '{handler_key}'", original_text)
                        expanded_base_instructions = []

                # Check if it's a known base instruction or syscall
                elif self._is_base_instruction(instruction_name):
                    expanded_base_instructions = [parsed_line]
                # Check unknown instructions (error added in Pass 1 or here if missed)
                else:
                    if not any(e['line'] == line_num and e['message'].startswith("Unknown instruction") for e in self._errors_here()):
                         self._add_error(line_num, f"Unknown instruction: '{instruction_name}'", original_text)
                    expanded_base_instructions = []

                # Add expanded instructions to final list and assign addresses
                for i, base_instr in enumerate(expanded_base_instructions):
                    if not base_instr or self.errors: continue

                    base_instr['type'] = 'instruction' # Ensure type is correct
                    base_instr['address'] = self.current_address
                    base_instr['original_line_num'] = line_num # Keep track for errors
                    base_instr['original_text'] = original_text # Keep track for errors
                    base_instr['filename'] = self._file
                    if i > 0: base_instr['label'] = None # Label only applies to first expanded instruction

                    base_instr_addr = self.current_address # Address of this base instruction
                    final_instructions.append(base_instr)
                    self.address_to_line_map[base_instr_addr] = line_num # Map address to ORIGINAL source line
                    if self._file is not None:
                        self.address_to_file_map[base_instr_addr] = self._file
                    self.current_address += 4 # Each base instruction is 4 bytes
                    logger.debug(f"Pass 2a: Added base instruction '{base_instr['instruction']}' at 0x{base_instr['address']:08x}, next addr 0x{self.current_address:08x} (from line {line_num})")

            # Process data directives (fill data_segment) in .data segment
            elif parsed_line["type"] == "directive" and self.in_data_segment:
                 directive = parsed_line["directive"]
                 args = parsed_line["args"]
                 directive_addr = parsed_line["address"] # Address assigned in Pass 1

                 # Ensure data segment aligns with current address (handle potential gaps from .align in pass 1)
                 current_data_offset = len(self.data_segment)
                 expected_data_offset = directive_addr - self.base_data_address
                 if current_data_offset < expected_data_offset:
                      padding = expected_data_offset - current_data_offset
                      self.data_segment.extend(bytearray(padding))
                      logger.debug(f"Pass 2a: Padded data segment by {padding} bytes to reach 0x{directive_addr:08x}")
                 elif current_data_offset > expected_data_offset:
                      # This indicates an overlap or error in Pass 1 address calculation
                      self._add_error(line_num, f"Internal Error: Data address mismatch. Expected 0x{expected_data_offset:08x}, current offset is {current_data_offset}", original_text)
                      continue # Skip processing this directive

                 # Append data based on directive type
                 if directive in DATA_VALUE_SIZE:
                     for val_str, count in map(_repeated, args):
                         encoded = self._encode_data_value(directive, val_str, line_num, original_text)
                         if encoded is not None:
                             self.data_segment.extend(encoded * count)

                 elif directive in (".asciiz", ".ascii"):
                     for text in args:
                         try:
                             self.data_segment.extend(text.encode('ascii'))
                         except UnicodeEncodeError:
                             self._add_error(line_num, f"Non-ASCII character in {directive} string: {text}", original_text)
                             continue
                         if directive == ".asciiz":
                             self.data_segment.append(0) # Each string gets its own terminator

                 elif directive == ".space": # Already handled by address increment in Pass 1, just ensure padding
                      try:
                          size = int(args[0]) if args else 0
                          if size < 0: raise ValueError
                          # Padding added above based on address difference
                          logger.debug(f"Pass 2a: .space directive reserved {size} bytes implicitly.")
                      except ValueError: pass # Error handled in Pass 1

                 elif directive == ".align": # Also handled by address increment, ensure padding
                      # Padding added above based on address difference
                      logger.debug(f"Pass 2a: .align directive handled by address calculation.")

                 # Update current_address based on actual data appended (redundant if padding logic is correct)
                 # self.current_address = self.base_data_address + len(self.data_segment)
                 # logger.debug(f"Pass 2a: Processed directive '{directive}' at 0x{directive_addr:08x}. Data segment size: {len(self.data_segment)}, next data addr 0x{self.current_address:08x}")


        if self.errors:
            logger.warning("Errors detected after Pass 2a (Expansion/Addressing/Data Gen). Stopping assembly.")
            return # Stop if errors occurred

        # --- Pass 2b: Assemble Base Instructions ---
        logger.debug("--- Pass 2b: Assembling Base Instructions ---")
        self.machine_code = [] # Ensure it's clear before starting
        for instr_details in final_instructions:
            if self.errors: break # Stop if errors detected

            self._file = instr_details["filename"]
            line_num = instr_details["original_line_num"]
            original_text = instr_details["original_text"]
            instr = instr_details["instruction"]
            operands = instr_details["operands"]
            address = instr_details["address"]

            machine_word = None
            if instr not in REAL:
                 self._add_error(line_num, f"Internal Error: Unknown instruction '{instr}' reached Pass 2b.", original_text)
                 continue

            try:
                machine_word = self._encode(instr_details)
                if machine_word is None:
                     logger.warning(f"Encoding failed for instruction on line {line_num}: '{original_text}'")
                     # Error should have been added by the encode function
                     # Append placeholder only if we want partial output despite errors
                     # self.machine_code.append(0x00000000)
                     # For now, let's stop adding code if an error occurs in encoding
                     break # Stop processing further instructions on encoding error
                else:
                     self.machine_code.append(machine_word) # Add integer code
                     logger.debug(f"Pass 2b: Assembled 0x{machine_word:08x} for '{instr} {' '.join(operands)}' at 0x{address:08x} (from line {line_num})")
            except Exception as e:
                logger.error(f"Exception during encoding of '{instr}' on line {line_num}: {e}", exc_info=True)
                self._add_error(line_num, f"Internal error encoding instruction '{instr}': {e}", original_text)
                # self.machine_code.append(0x00000000) # Placeholder on exception
                break # Stop processing further instructions on exception


    @staticmethod
    def _is_base_instruction(name):
        return name in REAL

    def _parse_fp_register(self, reg_str, line_num, instruction_text, must_be_even=False):
        """Converts an FP register name ($f0..$f31) to its number."""
        if not reg_str:
            self._add_error(line_num, "Empty FP register operand.", instruction_text)
            return None
        reg = FP_REGISTER_MAP.get(reg_str.lower())
        if reg is None:
            self._add_error(line_num, f"Invalid FP register name: '{reg_str}' (expected $f0-$f31)", instruction_text)
            return None
        if must_be_even and reg % 2 != 0:
            self._add_error(line_num, f"Double-precision operand '{reg_str}' must be an even-numbered FP register", instruction_text)
            return None
        return reg

    def _parse_cop0_register(self, reg_str, line_num, instruction_text):
        """CP0 register operand: '$12', '12' or any GPR-style name (e.g. $t4 == 12)."""
        if reg_str and reg_str.lower() in REGISTER_MAP:
            return REGISTER_MAP[reg_str.lower()]
        try:
            val = parse_int(reg_str)
            if 0 <= val < 32:
                return val
        except (TypeError, ValueError):
            pass
        self._add_error(line_num, f"Invalid CP0 register: '{reg_str}'", instruction_text)
        return None

    def _branch_offset(self, label, address, bits, line_num, original_text):
        """The word offset from address + 4 to label, as a bits-wide field value, or None on error."""
        target_addr = self._resolve_label(label, address, line_num, original_text)
        if target_addr is None:
            return None
        pc_plus_4 = address + 4
        byte_offset = target_addr - pc_plus_4
        if byte_offset % 4 != 0:
            self._add_error(line_num, f"Branch target address 0x{target_addr:08x} for label '{label}' is not word-aligned "
                                      f"relative to PC+4 (0x{pc_plus_4:08x})", original_text)
            return None
        word_offset = byte_offset >> 2
        if not (-(1 << (bits - 1)) <= word_offset <= (1 << (bits - 1)) - 1):
            self._add_error(line_num, f"Branch target '{label}' (offset {word_offset}) too far for {bits}-bit signed relative offset.", original_text)
            return None
        return word_offset & ((1 << bits) - 1)

    def _jump_target(self, target_str, address, line_num, original_text):
        """The field value of a j/jal target (a label or an address), or None on error."""
        if target_str in self.symbol_table:
            target_addr = self.symbol_table[target_str]
        else:
            try:
                target_addr = parse_int(target_str)
            except ValueError:
                self._add_error(line_num, f"Invalid jump target: '{target_str}' is not a defined label or a valid address.", original_text)
                return None
        if target_addr % 4 != 0:
            self._add_error(line_num, f"Jump target address 0x{target_addr:08x} is not word-aligned.", original_text)
            return None
        if (address & 0xF0000000) != (target_addr & 0xF0000000):
            # Some assemblers reject this; it is allowed here, with a warning in the log
            logger.warning(f"Warning line {line_num}: Jump target 0x{target_addr:08x} crosses 256MB boundary from 0x{address:08x}.")
        return (target_addr >> 2) & 0x03FFFFFF

    def _parse_operand(self, type_name, text, instr, address, line_num, original_text):
        """The field value of one operand of the given operand type, or None after adding an error."""
        spec = OPERAND_TYPES[type_name]
        kind = spec["kind"]
        if kind == "register":
            if spec["file"] == "fpr":
                return self._parse_fp_register(text, line_num, original_text, must_be_even=spec.get("even", False))
            if spec["file"] == "cp0":
                return self._parse_cop0_register(text, line_num, original_text)
            return self._parse_register(text, line_num, original_text)
        if kind == "immediate":
            bits, signed = spec["bits"], spec["signed"]
            if signed == "either":
                # Signed, except that the raw bit pattern of a negative value is accepted too
                try:
                    signed = not ((1 << (bits - 1)) <= parse_int(text) < (1 << bits))
                except ValueError:
                    signed = True
            return self._parse_immediate(text, line_num, original_text, bits=bits, signed=signed)
        if kind == "pcrel":
            return self._branch_offset(text, address, spec["bits"], line_num, original_text)
        if kind == "pseudodirect":
            return self._jump_target(text, address, line_num, original_text)
        raise ValueError(f"operand type '{type_name}' cannot be assembled")

    def _check_operand_count(self, instr, operands, expected, line_num, original_text):
        if len(operands) != expected:
            self._add_error(line_num, f"Incorrect operand count for '{instr}'. Expected {expected}, got {len(operands)}.", original_text)
            return False
        return True

    def _encode(self, instr_details):
        """Encodes one base instruction from its entry in the instruction table: the integer
        machine word, or None after adding an error."""
        instr = instr_details["instruction"]
        operands = instr_details["operands"]
        line_num = instr_details["original_line_num"]
        original_text = instr_details["original_text"]
        address = instr_details["address"]
        entry = INSTRUCTIONS[REAL[instr]]

        if entry["word"] is not None:                       # eret: one fixed word
            if not self._check_operand_count(instr, operands, 0, line_num, original_text):
                return None
            return entry["word"]

        specs = entry["operands"]
        leading = entry["leading"]
        if leading and len(operands) == len(specs) + 1:     # bc1t 0, label  /  c.eq.s 0, $f0, $f2
            if operands[0].strip() not in OPERAND_TYPES[leading]["accepts"]:
                self._add_error(line_num, f"Only FP condition code 0 is supported for '{instr}'", original_text)
                return None
            operands = operands[1:]

        values = {}
        defaults = entry["defaults"]
        if defaults and len(operands) == len(specs) - len(defaults):    # jalr rs  ->  jalr $ra, rs
            values = {field: defaults[name] for name, _, field in specs if name in defaults}
            specs = specs[len(defaults):]
        elif len(operands) != len(specs):
            if defaults:
                self._add_error(line_num, f"Incorrect operand count for '{instr}'. Expected {len(specs) - len(defaults)} or {len(specs)}, got {len(operands)}.", original_text)
                return None
            # An integer load or store reaches this point already split into rt, offset, base
            if not (entry["memory"] and entry["format"] == "I" and operands):
                self._check_operand_count(instr, operands, len(specs), line_num, original_text)
                return None

        failed = False
        for i, (_, type_name, field) in enumerate(specs):
            value = self._parse_operand(type_name, operands[i], instr, address, line_num, original_text)
            if value is None:
                failed = True
                if instr not in _PARSE_EVERY_OPERAND:
                    break
            else:
                values[field] = value
        if failed:
            return None

        fields = FORMATS[entry["format"]]["fields"]
        word = entry["base"]
        for field, value in values.items():
            word = codec.insert(word, fields[field], value)
        return word

    def _resolve_label(self, label_name, current_pc, line_num, instruction_text):
        """Looks up label address, returns address integer or None on error.
        '@0x...' is an absolute address, used by expansions that branch within themselves."""
        if label_name.startswith('@'):
            return int(label_name[1:], 16)
        if label_name not in self.symbol_table:
            self._add_error(line_num, f"Undefined label: '{label_name}'", instruction_text)
            return None
        return self.symbol_table[label_name]

    def assemble(self, payload):
        """ Main method to assemble MIPS code. Payload can be a string, or a list of files as dicts with
        'filename' and 'content'. For files, each error has a 'file' and the result has a 'file_map',
        because a line number alone does not say which line is meant. """
        logger.info("Starting assembly process...")
        # Clear previous state
        self.symbol_table = {}
        self.data_segment = bytearray()
        self.current_address = 0
        self.parsed_lines = []
        self.machine_code = [] # Stores integer words
        self.errors = []
        self.in_data_segment = False
        
        from backend.mips_preprocessor import MipsPreprocessor
        preprocessor = MipsPreprocessor()
        
        if isinstance(payload, str):
            files = [{'filename': None, 'content': payload}]
        else:
            files = payload
            
        processed_lines = preprocessor.preprocess(files)
        preprocessor_errors = [{"line": err.get("line", 0), "message": err["message"], "text": err.get("text", ""),
                                **({"file": err["file"]} if err.get("file") is not None else {})}
                               for err in preprocessor.errors]

        # Run Passes
        try:
            # Pass 1 is repeated with the previous symbol table so that pseudo-instructions whose
            # size depends on a (possibly forward-referenced) label are sized exactly.
            known_symbols = None
            for _ in range(6):
                self.first_pass(processed_lines, known_symbols)
                if known_symbols is not None and self.symbol_table == known_symbols:
                    break
                known_symbols = dict(self.symbol_table)
            self.errors = preprocessor_errors + self.errors
            # Don't stop completely on first pass errors, Pass 2 might find more useful context

            self.second_pass()
            # Errors might have occurred in Pass 1 or Pass 2

        except Exception as e:
            logger.error(f"Unexpected exception during assembly: {e}", exc_info=True)
            self._add_error(0, f"An unexpected internal error occurred during assembly: {e}", "")
            # Fall through to return errors

        # Format output regardless of errors (might have partial results)
        formatted_output = []
        for code in self.machine_code: # Iterate over generated integer codes
             opcode = (code >> 26) & 0x3F
             rs = (code >> 21) & 0x1F
             rt = (code >> 16) & 0x1F
             rd = (code >> 11) & 0x1F
             shamt = (code >> 6) & 0x1F
             funct = code & 0x3F
             imm = code & 0xFFFF
             addr = code & 0x03FFFFFF
             
             formatted_output.append({
                 "hex": f"0x{code:08x}",
                 "bin": f"{code:032b}",
                 "dec": str(code), # Unsigned decimal representation
                 "bit_fields": {
                     "opcode": opcode,
                     "rs": rs,
                     "rt": rt,
                     "rd": rd,
                     "shamt": shamt,
                     "funct": funct,
                     "imm": imm,
                     "addr": addr
                 }
             })

        hex_data = self.data_segment.hex()

        if self.errors:
             logger.warning(f"Assembly completed with {len(self.errors)} errors.")
        else:
             logger.info("Assembly successful.")

        result = {
            "machine_code": formatted_output,
            "errors": self.errors,
            "data_segment": hex_data,
            "address_map": self.address_to_line_map,
            "entry_point": self._entry_point() if not self.errors else None,
        }
        if not isinstance(payload, str):
            result["file_map"] = self.address_to_file_map
        return result
