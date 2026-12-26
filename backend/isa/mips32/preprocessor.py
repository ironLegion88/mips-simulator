import re
import logging

from backend.isa.mips32._table import INSTRUCTIONS
from backend.isa.mips32.dialect import split_operands

logger = logging.getLogger(__name__)

_EQV_RE = re.compile(r'^\s*(?:[A-Za-z_]\w*\s*:\s*)?\.eqv(?:\s+(.*))?$', re.IGNORECASE)
_EQV_OPERANDS_RE = re.compile(r'^([^\s,]+)\s*,?\s*(.*)$')
_EQV_NAME_RE = re.compile(r'[A-Za-z_]\w*')
_MNEMONICS = {entry["name"] for entry in INSTRUCTIONS}
_MAX_EQV_ROUNDS = 32
# Far more than a program needs. Names that stand for others twice, or a macro that calls itself twice, grow without end
MAX_MACRO_LINES = 50_000        # that the macro calls of a program put in
MAX_SUBSTITUTED = 100_000       # characters of a line with names or macro arguments put in


class _ExpansionError(Exception):
    """Ends the expansion of a program's macros. Its arguments are those of _add_error."""


def _identifiers(line):
    """(start, end) of each identifier in line that is not part of a register ($t0), a directive
    (.word), a macro parameter (%arg), a number (0x1f), a quoted string or character, or a comment."""
    spans, quote, escaped, i, n = [], None, False, 0, len(line)
    while i < n:
        ch = line[i]
        if quote:
            if escaped: escaped = False
            elif ch == '\\': escaped = True
            elif ch == quote: quote = None
            i += 1
        elif ch in '"\'':
            quote = ch
            i += 1
        elif ch == '#':
            break
        elif (ch.isalpha() or ch == '_') and not (i and (line[i - 1].isalnum() or line[i - 1] in '_$.%')):
            j = i + 1
            while j < n and (line[j].isalnum() or line[j] == '_'):
                j += 1
            spans.append((i, j))
            i = j
        else:
            i += 1
    return spans


def _strip_comment(text):
    """text up to a '#' that is outside quotes."""
    quote, escaped = None, False
    for i, ch in enumerate(text):
        if quote:
            if escaped: escaped = False
            elif ch == '\\': escaped = True
            elif ch == quote: quote = None
        elif ch in '"\'':
            quote = ch
        elif ch == '#':
            return text[:i]
    return text

class MipsPreprocessor:
    def __init__(self):
        self.macros = {}
        self.errors = []

    def _add_error(self, message, line_obj=None):
        error = {"message": message}
        if line_obj:
            error.update(line=line_obj['line_num'], text=line_obj['text'], file=line_obj['filename'])
        self.errors.append(error)
        logger.error(f"Preprocessor error: {message}")

    def _apply_eqv(self, lines):
        """.eqv NAME value, as in MARS: every later whole-identifier NAME in the same file becomes
        value, outside strings and comments, until no names are left. The .eqv lines become blank."""
        out, symbols, filename = [], {}, None
        for line_obj in lines:
            if line_obj['filename'] != filename:          # each file has its own names
                symbols, filename = {}, line_obj['filename']
            text = line_obj['text']
            m = _EQV_RE.match(_strip_comment(text))
            if m:
                self._define_eqv((m.group(1) or '').strip(), symbols, line_obj)
                out.append({**line_obj, 'text': ''})
                continue
            if symbols:
                text = self._substitute(text, symbols, line_obj)
            out.append({**line_obj, 'text': text})
        return out

    def _define_eqv(self, operands, symbols, line_obj):
        m = _EQV_OPERANDS_RE.match(operands)
        if not operands or not m or not m.group(2).strip():
            self._add_error(".eqv needs a name and a value, as in '.eqv SIZE 10'", line_obj)
            return
        name, value = m.group(1), m.group(2).strip()
        if name.lower() in _MNEMONICS:
            self._add_error(f"'{name}' is an instruction, so it cannot be a name in .eqv", line_obj)
            return
        if not _EQV_NAME_RE.fullmatch(name):
            self._add_error(f"'{name}' cannot be a name in .eqv: use letters, digits and _", line_obj)
            return
        if any(value[s:e] == name for s, e in _identifiers(value)):
            self._add_error(f"Cannot substitute {name} for itself in .eqv directive", line_obj)
        elif name in symbols and symbols[name] != value:
            self._add_error(f'"{name}" is already defined', line_obj)
        else:
            symbols[name] = value

    def _substitute(self, text, symbols, line_obj):
        for _ in range(_MAX_EQV_ROUNDS):
            spans = [(s, e) for s, e in _identifiers(text) if text[s:e] in symbols]
            if not spans:
                return text
            if len(text) + sum(len(symbols[text[s:e]]) for s, e in spans) > MAX_SUBSTITUTED:
                self._add_error(f"The .eqv names on this line stand for more than {MAX_SUBSTITUTED} characters", line_obj)
                return text
            pieces, end = [], 0
            for s, e in spans:
                pieces += text[end:s], symbols[text[s:e]]
                end = e
            text = "".join(pieces) + text[end:]
        self._add_error("The .eqv names on this line refer to each other without end", line_obj)
        return text

    def preprocess(self, files: list[dict]) -> list[dict]:
        """
        Takes a list of files [{'filename': '...', 'content': '...'}, ...]
        Returns a list of dictionaries representing the merged assembly with macros expanded:
        [{'filename': 'main.s', 'line_num': 5, 'text': 'add $t0, $t1, $t2'}, ...]
        """
        self.macros = {}
        self.errors = []
        
        merged_lines = []
        for file in files:
            filename = file.get('filename', 'unknown.s')
            content = file.get('content', '')
            for i, line in enumerate(content.splitlines()):
                merged_lines.append({
                    'filename': filename,
                    'line_num': i + 1,
                    'text': line
                })
        merged_lines = self._apply_eqv(merged_lines)

        # First, extract all macro definitions.
        processed_lines = []
        in_macro_def = False
        current_macro_name = ""
        current_macro_line = None
        current_macro_args = []
        current_macro_body = []
        
        macro_def_re = re.compile(r'^\s*%macro\s+([a-zA-Z_]\w*)\s*(?:\((.*?)\))?\s*$')
        macro_end_re = re.compile(r'^\s*%end_macro\s*$')
        
        for line_obj in merged_lines:
            line_text = line_obj['text']
            code = _strip_comment(line_text)
            if not in_macro_def:
                match = macro_def_re.match(code)
                if match:
                    in_macro_def = True
                    current_macro_name = match.group(1)
                    current_macro_line = line_obj
                    args_str = match.group(2)
                    if args_str:
                        current_macro_args = [arg.strip() for arg in args_str.split(',')]
                    else:
                        current_macro_args = []
                    current_macro_body = []
                else:
                    processed_lines.append(line_obj)
            else:
                if macro_end_re.match(code):
                    in_macro_def = False
                    self.macros[current_macro_name] = {
                        "args": current_macro_args,
                        "body": current_macro_body
                    }
                else:
                    current_macro_body.append(line_text)
                    
        if in_macro_def:
            self._add_error(f"Unclosed macro definition for '{current_macro_name}'", current_macro_line)
            
        if self.errors:
            return []

        self._macro_lines = 0
        try:
            return self._expand_lines(processed_lines, depth=0)
        except _ExpansionError as e:
            self._add_error(*e.args)
            return []

    def _expand_lines(self, lines: list[dict], depth: int) -> list[dict]:
        if depth > 100:
            raise _ExpansionError("Maximum macro recursion depth exceeded.", lines[0] if lines else None)

        expanded = []
        
        for line_obj in lines:
            line = line_obj['text']
            line_stripped = line.strip()
            if not line_stripped or line_stripped.startswith('#'):
                expanded.append(line_obj)
                continue
                
            code = _strip_comment(line)
            label_match = re.match(r'^\s*([a-zA-Z_][a-zA-Z0-9_]*):\s*(.*)', code)
            prefix = ""
            
            if label_match:
                prefix = line[:line.find(label_match.group(1)) + len(label_match.group(1)) + 1] # "label:"
                remainder = label_match.group(2).strip()
            else:
                remainder = code.strip()
                
            macro_name = ""
            args_str = ""
            
            call_match = re.match(r'^([%a-zA-Z_]\w*)\s*(?:\((.*?)\)|(.*))?$', remainder)
            if call_match:
                macro_name = call_match.group(1)
                args_str = call_match.group(2) if call_match.group(2) is not None else call_match.group(3)
                if args_str is None:
                    args_str = ""
            
            if macro_name.startswith('%') and macro_name[1:] in self.macros:
                macro_name = macro_name[1:]
            
            if macro_name in self.macros:
                call_args = split_operands(args_str)
                macro_def = self.macros[macro_name]
                
                if len(call_args) != len(macro_def["args"]):
                    self._add_error(f"Macro '{macro_name}' expects {len(macro_def['args'])} arguments, got {len(call_args)}", line_obj)
                    expanded.append(line_obj)
                    continue
                    
                arg_map = dict(zip(macro_def["args"], call_args))
                names = re.compile(r'\b(?:' + '|'.join(map(re.escape, arg_map)) + r')\b') if arg_map else None
                
                self._macro_lines += len(macro_def["body"])
                if self._macro_lines > MAX_MACRO_LINES:
                    raise _ExpansionError(f"The macros of this program expand to more than {MAX_MACRO_LINES} lines", line_obj)

                substituted_body = []
                for b_line in macro_def["body"]:
                    sub_line = names.sub(lambda m: arg_map[m.group()], b_line) if names else b_line
                    if len(sub_line) > MAX_SUBSTITUTED:
                        raise _ExpansionError(f"The arguments of macro '{macro_name}' grow to more than {MAX_SUBSTITUTED} characters", line_obj)
                    # Use the line_num and filename from the macro CALL site
                    # so that errors in macro expansion point to the invocation.
                    substituted_body.append({
                        'filename': line_obj['filename'],
                        'line_num': line_obj['line_num'],
                        'text': sub_line
                    })
                    
                if prefix:
                    expanded.append({
                        'filename': line_obj['filename'],
                        'line_num': line_obj['line_num'],
                        'text': prefix
                    })
                    
                body_expanded = self._expand_lines(substituted_body, depth + 1)
                expanded.extend(body_expanded)
            else:
                expanded.append(line_obj)
                
        return expanded
