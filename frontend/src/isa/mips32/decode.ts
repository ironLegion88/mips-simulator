/*
 * The client's MIPS32 decoder, driven by the generated instruction table: which instruction a word
 * is, its operands, the text the code view shows, the bit fields on the Convert page and the
 * register-transfer line under the datapath figure.
 *
 * tests/unit/decode.test.ts checks it against isa/mips32/golden.json.
 */
import { hex, u32 } from '../../lib/format';
import type { FieldPiece, InstrSpec, OperandTypeSpec } from '../table';
import { MIPS32 } from './table.generated';

export const REG_NAMES = [
  '$zero', '$at', '$v0', '$v1', '$a0', '$a1', '$a2', '$a3',
  '$t0', '$t1', '$t2', '$t3', '$t4', '$t5', '$t6', '$t7',
  '$s0', '$s1', '$s2', '$s3', '$s4', '$s5', '$s6', '$s7',
  '$t8', '$t9', '$k0', '$k1', '$gp', '$sp', '$fp', '$ra',
];

export type FieldKind = 'ctl' | 'reg' | 'imm';
export interface Field { name: string; bits: number; value: number; kind: FieldKind; note: string }

export type PathClass =
  | 'rtype' | 'shift' | 'itype' | 'lui' | 'load' | 'store' | 'branch' | 'jump' | 'jal' | 'jr' | 'jalr'
  | 'syscall' | 'muldiv' | 'mfhilo' | 'mthilo' | 'fp' | 'fpload' | 'fpstore' | 'cop0' | 'nop' | 'unknown';

export interface Decoded {
  word: number;
  op: number; rs: number; rt: number; rd: number; shamt: number; funct: number;
  imm: number; simm: number; target: number;
  mnemonic: string;
  format: 'R' | 'I' | 'J' | 'FR' | 'FI';
  klass: PathClass;
  text: string;
  fields: Field[];
}

const T = MIPS32;

/* ---------------- Fields and lookup ---------------- */

/** The unsigned value a field holds in word (the same rule as backend/isa/codec.py). */
export function extract(word: number, pieces: readonly FieldPiece[]): number {
  let value = 0;
  for (const [hi, lo, at] of pieces) {
    const bits = hi - lo + 1;
    value += bits + at < 31
      ? ((word >>> lo) & ((1 << bits) - 1)) << at
      : (Math.floor(u32(word) / 2 ** lo) % 2 ** bits) * 2 ** at;
  }
  return value;
}

function signExtend(value: number, bits: number): number {
  return value >= 2 ** (bits - 1) ? value - 2 ** bits : value;
}

const DECODE = T.decode.map(([mask, matches]) => [mask, new Map(matches)] as const);

/** Index into MIPS32.instructions of the entry word decodes to, or null. */
export function lookup(word: number): number | null {
  const w = u32(word);
  for (const [mask, matches] of DECODE) {
    const index = matches.get(u32(w & mask));
    if (index !== undefined) return index;
  }
  return null;
}

const isSigned = (t: OperandTypeSpec) => t.kind === 'pcrel' || (t.kind === 'immediate' && (t.signed === true || t.signed === 'either'));

/** Operand values of an instruction word: register numbers, immediates sign-extended if signed. */
export function operandValues(spec: InstrSpec, word: number): Record<string, number> {
  const fields = T.formats[spec.format ?? ''].fields;
  const values: Record<string, number> = {};
  for (const [name, type, field] of spec.operands) {
    const t = T.operand_types[type];
    const value = extract(word, fields[field]);
    values[name] = isSigned(t) ? signExtend(value, t.bits ?? 32) : value;
  }
  return values;
}

/* ---------------- Text ---------------- */

const r = (n: number) => REG_NAMES[n] ?? `$${n}`;
const f = (n: number) => `$f${n}`;
const offset = (n: number) => `${n >= 0 ? '+' : ''}${n}`;

/** An operand as the code view prints it. In a register-transfer line a branch offset has no sign. */
function render(type: string, value: number, inRtl = false): string {
  const t = T.operand_types[type];
  switch (t.kind) {
    case 'register': return t.file === 'fpr' ? f(value) : t.file === 'cp0' ? `$${value}` : r(value);
    case 'immediate': return isSigned(t) || t.bits !== 16 ? String(value) : hex(value, 4); // shift amounts and break's code are counts and numbers
    case 'pcrel': return inRtl ? String(value) : offset(value);
    case 'pseudodirect': return hex(value * (t.scale ?? 1));
    default: return String(value);
  }
}

function fill(template: string, spec: InstrSpec, word: number, inRtl: boolean, pattern: RegExp): string {
  const values = operandValues(spec, word);
  return template.replace(pattern, (whole, name: string) => {
    const operand = spec.operands.find(([n]) => n === name);
    return operand ? render(operand[1], values[name], inRtl) : whole;
  });
}

function textOf(spec: InstrSpec, word: number): string {
  const values = operandValues(spec, word);
  if (spec.operands.every(([name]) => values[name] === spec.defaults[name])) return spec.name; // break without a code
  return spec.syntax ? `${spec.name} ${fill(spec.syntax, spec, word, false, /([A-Za-z_]\w*)/g)}` : spec.name;
}

/* ---------------- Bit fields for the Convert page ---------------- */

const label = (field: string) => T.field_labels[field] ?? field;
type Bits = Omit<Decoded, 'mnemonic' | 'format' | 'klass' | 'text' | 'fields'>;

function rFields(b: Bits, mnemonic: string): Field[] {
  return [
    { name: label('op'), bits: 6, value: b.op, kind: 'ctl', note: T.opcode_names[b.op] ?? String(b.op) },
    { name: 'rs', bits: 5, value: b.rs, kind: 'reg', note: r(b.rs) },
    { name: 'rt', bits: 5, value: b.rt, kind: 'reg', note: r(b.rt) },
    { name: 'rd', bits: 5, value: b.rd, kind: 'reg', note: r(b.rd) },
    { name: 'shamt', bits: 5, value: b.shamt, kind: 'imm', note: String(b.shamt) },
    { name: 'funct', bits: 6, value: b.funct, kind: 'ctl', note: mnemonic },
  ];
}

function iFields(b: Bits, mnemonic: string, rtNote: string, immNote: string): Field[] {
  return [
    { name: label('op'), bits: 6, value: b.op, kind: 'ctl', note: mnemonic },
    { name: 'rs', bits: 5, value: b.rs, kind: 'reg', note: r(b.rs) },
    { name: 'rt', bits: 5, value: b.rt, kind: 'reg', note: rtNote },
    { name: label('imm'), bits: 16, value: b.imm, kind: 'imm', note: immNote },
  ];
}

function jFields(b: Bits, mnemonic: string): Field[] {
  return [
    { name: label('op'), bits: 6, value: b.op, kind: 'ctl', note: mnemonic },
    { name: 'target', bits: 26, value: b.target, kind: 'imm', note: `${hex(b.target, 7)} × 4 = ${hex(b.target * 4)}` },
  ];
}

const PRECISION: Record<string, string> = { s: 'single', d: 'double' };

function frFields(b: Bits, stem: string, suffix: string): Field[] {
  return [
    { name: label('op'), bits: 6, value: b.op, kind: 'ctl', note: T.opcode_names[b.op] ?? String(b.op) },
    { name: 'fmt', bits: 5, value: b.rs, kind: 'ctl', note: PRECISION[suffix] ?? 'word' },
    { name: 'ft', bits: 5, value: b.rt, kind: 'reg', note: f(b.rt) },
    { name: 'fs', bits: 5, value: b.rd, kind: 'reg', note: f(b.rd) },
    { name: 'fd', bits: 5, value: b.shamt, kind: 'reg', note: f(b.shamt) },
    { name: 'funct', bits: 6, value: b.funct, kind: 'ctl', note: stem },
  ];
}

const wordsAway = (n: number) => `${n} ${Math.abs(n) === 1 ? 'word' : 'words'} from PC+4`;

/** What an instruction's immediate means, from the type of the operand held there. */
function immediateNote(spec: InstrSpec, b: Bits): string {
  const operand = spec.operands.find(([, , field]) => field === 'imm');
  if (!operand) return String(b.simm);
  const t = T.operand_types[operand[1]];
  if (t.kind === 'pcrel') return wordsAway(b.simm);
  if (!isSigned(t)) return `${hex(b.imm, 4)} ${spec.path === 'lui' ? '→ upper half' : '(zero-extended)'}`;
  return spec.memory ? `offset ${b.simm}` : `${b.simm} (sign-extended)`;
}

const splitFp = (name: string) => {
  const dot = name.lastIndexOf('.');
  return [name.slice(0, dot), name.slice(dot + 1)] as const;
};

const CP0_NAMES: Record<number, string> = { 8: 'BadVAddr', 9: 'Count', 11: 'Compare', 12: 'Status', 13: 'Cause', 14: 'EPC' };

/** The bits hi to lo of a word as a field. */
const cut = (b: Bits, name: string, hi: number, lo: number, kind: FieldKind, note: string): Field =>
  ({ name, bits: hi - lo + 1, value: extract(b.word, [[hi, lo, 0]]), kind, note });

/** Moves to and from Coprocessor 0, and eret, which has a bit (CO) that hands the choice to funct. */
function cop0Fields(b: Bits, mnemonic: string): Field[] {
  const opcode = cut(b, label('op'), 31, 26, 'ctl', T.opcode_names[b.op]);
  if (mnemonic === 'eret') return [opcode, cut(b, 'CO', 25, 25, 'ctl', '1: funct picks the operation'), cut(b, '0', 24, 6, 'imm', 'unused'), cut(b, 'funct', 5, 0, 'ctl', mnemonic)];
  return [
    opcode, cut(b, 'rs', 25, 21, 'ctl', mnemonic), cut(b, 'rt', 20, 16, 'reg', r(b.rt)),
    cut(b, 'rd', 15, 11, 'reg', CP0_NAMES[b.rd] ? `${CP0_NAMES[b.rd]} ($${b.rd})` : `$${b.rd}`),
    cut(b, '0', 10, 3, 'imm', 'unused'), cut(b, 'sel', 2, 0, 'imm', String(b.word & 7)),
  ];
}

/** break, whose code is for whoever handles the exception. */
const codeFields = (b: Bits, mnemonic: string): Field[] => [
  cut(b, label('op'), 31, 26, 'ctl', T.opcode_names[b.op]), cut(b, 'code', 25, 6, 'imm', String((b.word >>> 6) & 0xfffff)), cut(b, 'funct', 5, 0, 'ctl', mnemonic),
];

/** Moves between general and floating-point registers. */
const fmoveFields = (b: Bits, mnemonic: string): Field[] => [
  cut(b, label('op'), 31, 26, 'ctl', T.opcode_names[b.op]), cut(b, 'fmt', 25, 21, 'ctl', mnemonic),
  cut(b, 'rt', 20, 16, 'reg', r(b.rt)), cut(b, 'fs', 15, 11, 'reg', f(b.rd)), cut(b, '0', 10, 0, 'imm', 'unused'),
];

/** Branches on the floating-point condition flag. */
const fbranchFields = (b: Bits, target: string): Field[] => [
  cut(b, label('op'), 31, 26, 'ctl', T.opcode_names[b.op]), cut(b, 'fmt', 25, 21, 'ctl', 'BC, branch'),
  cut(b, 'cc', 20, 18, 'imm', `flag ${b.rt >> 2}`), cut(b, 'nd', 17, 17, 'ctl', '0: not a "likely" branch'),
  cut(b, 'tf', 16, 16, 'ctl', b.rt & 1 ? '1: if the flag is set' : '0: if the flag is clear'), cut(b, label('imm'), 15, 0, 'imm', target),
];

function fieldsOf(spec: InstrSpec, b: Bits): Field[] {
  switch (spec.format) {
    case 'J': return jFields(b, spec.name);
    case 'I': return iFields(b, spec.name, r(b.rt), immediateNote(spec, b));
    case 'REGIMM': return iFields(b, spec.name, 'condition', immediateNote(spec, b));
    case 'FR': return frFields(b, ...splitFp(spec.name));
    case 'CODE': return codeFields(b, spec.name);
    case 'FMEM': return iFields(b, spec.name, f(b.rt), immediateNote(spec, b)).map((x) => (x.name === 'rt' ? { ...x, name: 'ft' } : x));
    case 'FMOVE': return fmoveFields(b, spec.name);
    case 'FBRANCH': return fbranchFields(b, immediateNote(spec, b));
    case 'COP0': return cop0Fields(b, spec.name);
    default: return rFields(b, spec.name);
  }
}

/* ---------------- Words no entry matches ---------------- */

// Floating-point arithmetic names by funct and by fmt, and each name stem's operand syntax, so a
// COP1 word with an unlisted pairing (cvt.s.s, add.w) still reads as stem.fmt.
const FP_STEM = new Map<number, string>();
const FP_SUFFIX = new Map<number, string>();
const FP_SYNTAX = new Map<string, string>();
const FP_NAMES = new Set<string>();
for (const e of T.instructions) {
  if (e.kind !== 'real' || e.format !== 'FR') continue;
  const [stem, suffix] = splitFp(e.name);
  FP_STEM.set(e.fixed.funct, stem);
  FP_SUFFIX.set(e.fixed.fmt, suffix);
  FP_SYNTAX.set(stem, e.syntax);
  FP_NAMES.add(e.name);
}

function unknown(b: Bits): Decoded {
  const word = `.word ${hex(b.word)}`;
  switch (b.op) {
    case 0: return { ...b, mnemonic: '?', format: 'R', klass: 'unknown', text: word, fields: rFields(b, '?') };
    case 0x01: {
      const mn = T.opcode_names[0x01].toLowerCase();
      return { ...b, mnemonic: mn, format: 'I', klass: 'branch', text: `${mn} ${r(b.rs)}, ${offset(b.simm)}`, fields: iFields(b, mn, 'condition', wordsAway(b.simm)) };
    }
    case 0x10: {
      // A COP0 word with funct 0x18 is eret, whatever its other bits hold.
      const mn = b.funct === 0x18 ? 'eret' : T.opcode_names[0x10].toLowerCase();
      return { ...b, mnemonic: mn, format: 'R', klass: 'cop0', text: mn === 'eret' ? mn : `${mn} ${r(b.rt)}, $${b.rd}`, fields: cop0Fields(b, mn) };
    }
    case 0x11: {
      const stem = FP_STEM.get(b.funct) ?? '?';
      const suffix = FP_SUFFIX.get(b.rs) ?? '?';
      // An unlisted format (bc1fl), or a listed name whose other fields rule it out (c.eq.s on condition 1).
      if (stem === '?' || suffix === '?' || FP_NAMES.has(`${stem}.${suffix}`)) {
        return { ...b, mnemonic: '?', format: 'R', klass: 'unknown', text: word, fields: rFields(b, '?') };
      }
      const regs: Record<string, string> = { fd: f(b.shamt), fs: f(b.rd), ft: f(b.rt) };
      const text = `${stem}.${suffix} ${(FP_SYNTAX.get(stem) ?? 'fd, fs, ft').replace(/\w+/g, (n) => regs[n] ?? n)}`;
      return { ...b, mnemonic: `${stem}.${suffix}`, format: 'FR', klass: 'fp', text, fields: frFields(b, stem, suffix) };
    }
    default: return { ...b, mnemonic: '?', format: 'I', klass: 'unknown', text: word, fields: iFields(b, '?', r(b.rt), String(b.simm)) };
  }
}

/* ---------------- decode and rtl ---------------- */

const F = { ...T.formats.R.fields, ...T.formats.I.fields, ...T.formats.J.fields };

export function decode(word: number): Decoded {
  const w = u32(word);
  const imm = extract(w, F.imm);
  const b: Bits = {
    word: w, op: extract(w, F.op), rs: extract(w, F.rs), rt: extract(w, F.rt), rd: extract(w, F.rd),
    shamt: extract(w, F.shamt), funct: extract(w, F.funct), imm, simm: signExtend(imm, 16), target: extract(w, F.target),
  };
  const index = lookup(w);
  if (index === null) return unknown(b);
  const spec = T.instructions[index];
  return {
    ...b,
    mnemonic: spec.name,
    format: T.formats[spec.format ?? ''].family as Decoded['format'],
    klass: (spec.path ?? 'unknown') as PathClass,
    text: textOf(spec, w),
    fields: fieldsOf(spec, b),
  };
}

const ENCODED = new Map(T.instructions.filter((e) => e.base !== null).map((e) => [e.name, e]));

/** What a reader calls the instruction's format. */
export function formatName(d: Decoded): string {
  return d.klass === 'cop0' ? 'Coprocessor 0 format' : d.format.startsWith('F') ? 'Coprocessor 1 format' : `${d.format}-format`;
}

/** What the instruction does, as a register-transfer line. */
export function rtl(d: Decoded): string {
  const spec = ENCODED.get(d.mnemonic);
  if (spec?.rtl) return fill(spec.rtl, spec, d.word, true, /\{(\w+)\}/g);
  if (d.klass === 'fp') return `Coprocessor 1: ${d.text}`;
  if (d.klass === 'cop0') return `Coprocessor 0: ${d.text}`;
  return d.text;
}
