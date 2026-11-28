import { hex, s32, u32 } from './format';

export const REG_NAMES = [
  '$zero', '$at', '$v0', '$v1', '$a0', '$a1', '$a2', '$a3',
  '$t0', '$t1', '$t2', '$t3', '$t4', '$t5', '$t6', '$t7',
  '$s0', '$s1', '$s2', '$s3', '$s4', '$s5', '$s6', '$s7',
  '$t8', '$t9', '$k0', '$k1', '$gp', '$sp', '$fp', '$ra',
];

/** Register numbers as the timing model reports them: 0–31 GPRs, 32–63 $f0–$f31, 64 HI, 65 LO, 66 FCC. */
export function anyRegName(n: number): string {
  if (n < 32) return REG_NAMES[n] ?? `$${n}`;
  if (n < 64) return `$f${n - 32}`;
  return ({ 64: 'HI', 65: 'LO', 66: 'the FP condition flag' } as Record<number, string>)[n] ?? `register ${n}`;
}

export function regRole(n: number): string {
  if (n === 0) return 'always zero';
  if (n === 1) return 'assembler temporary';
  if (n <= 3) return 'result';
  if (n <= 7) return 'argument';
  if (n <= 15 || n === 24 || n === 25) return 'temporary';
  if (n <= 23) return 'saved';
  if (n <= 27) return 'kernel';
  return ['global pointer', 'stack pointer', 'frame pointer', 'return address'][n - 28];
}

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

const R_FUNCT: Record<number, string> = {
  0x00: 'sll', 0x02: 'srl', 0x03: 'sra', 0x04: 'sllv', 0x06: 'srlv', 0x07: 'srav', 0x08: 'jr', 0x09: 'jalr',
  0x0c: 'syscall', 0x0d: 'break', 0x10: 'mfhi', 0x11: 'mthi', 0x12: 'mflo', 0x13: 'mtlo',
  0x18: 'mult', 0x19: 'multu', 0x1a: 'div', 0x1b: 'divu', 0x20: 'add', 0x21: 'addu', 0x22: 'sub', 0x23: 'subu',
  0x24: 'and', 0x25: 'or', 0x26: 'xor', 0x27: 'nor', 0x2a: 'slt', 0x2b: 'sltu',
};
const I_OP: Record<number, string> = {
  0x02: 'j', 0x03: 'jal', 0x04: 'beq', 0x05: 'bne', 0x06: 'blez', 0x07: 'bgtz', 0x08: 'addi', 0x09: 'addiu',
  0x0a: 'slti', 0x0b: 'sltiu', 0x0c: 'andi', 0x0d: 'ori', 0x0e: 'xori', 0x0f: 'lui',
  0x20: 'lb', 0x21: 'lh', 0x23: 'lw', 0x24: 'lbu', 0x25: 'lhu', 0x28: 'sb', 0x29: 'sh', 0x2b: 'sw',
  0x31: 'lwc1', 0x35: 'ldc1', 0x39: 'swc1', 0x3d: 'sdc1',
};
const FP_FUNCT: Record<number, string> = {
  0x00: 'add', 0x01: 'sub', 0x02: 'mul', 0x03: 'div', 0x05: 'abs', 0x06: 'mov', 0x07: 'neg',
  0x20: 'cvt.s', 0x21: 'cvt.d', 0x24: 'cvt.w', 0x32: 'c.eq', 0x3c: 'c.lt', 0x3e: 'c.le',
};
const FMT: Record<number, string> = { 0x10: 's', 0x11: 'd', 0x14: 'w' };

const r = (n: number) => REG_NAMES[n] ?? `$${n}`;
const f = (n: number) => `$f${n}`;

export function decode(word: number): Decoded {
  const w = u32(word);
  const op = (w >>> 26) & 0x3f, rs = (w >>> 21) & 0x1f, rt = (w >>> 16) & 0x1f, rd = (w >>> 11) & 0x1f;
  const shamt = (w >>> 6) & 0x1f, funct = w & 0x3f, imm = w & 0xffff;
  const simm = imm & 0x8000 ? imm - 0x10000 : imm;
  const target = w & 0x3ffffff;
  const base = { word: w, op, rs, rt, rd, shamt, funct, imm, simm, target };

  const R = (mn: string, klass: PathClass, text: string): Decoded => ({
    ...base, mnemonic: mn, format: 'R', klass, text,
    fields: [
      { name: 'opcode', bits: 6, value: op, kind: 'ctl', note: op === 0 ? 'SPECIAL' : op === 0x1c ? 'SPECIAL2' : String(op) },
      { name: 'rs', bits: 5, value: rs, kind: 'reg', note: r(rs) },
      { name: 'rt', bits: 5, value: rt, kind: 'reg', note: r(rt) },
      { name: 'rd', bits: 5, value: rd, kind: 'reg', note: r(rd) },
      { name: 'shamt', bits: 5, value: shamt, kind: 'imm', note: String(shamt) },
      { name: 'funct', bits: 6, value: funct, kind: 'ctl', note: mn },
    ],
  });
  const I = (mn: string, klass: PathClass, text: string, immNote: string, rtNote = r(rt)): Decoded => ({
    ...base, mnemonic: mn, format: 'I', klass, text,
    fields: [
      { name: 'opcode', bits: 6, value: op, kind: 'ctl', note: mn },
      { name: 'rs', bits: 5, value: rs, kind: 'reg', note: r(rs) },
      { name: 'rt', bits: 5, value: rt, kind: 'reg', note: rtNote },
      { name: 'immediate', bits: 16, value: imm, kind: 'imm', note: immNote },
    ],
  });

  if (w === 0) return R('nop', 'nop', 'nop');

  if (op === 0) {
    const mn = R_FUNCT[funct];
    if (!mn) return R('?', 'unknown', `.word ${hex(w)}`);
    switch (mn) {
      case 'sll': case 'srl': case 'sra': return R(mn, 'shift', `${mn} ${r(rd)}, ${r(rt)}, ${shamt}`);
      case 'sllv': case 'srlv': case 'srav': return R(mn, 'rtype', `${mn} ${r(rd)}, ${r(rt)}, ${r(rs)}`);
      case 'jr': return R(mn, 'jr', `jr ${r(rs)}`);
      case 'jalr': return R(mn, 'jalr', `jalr ${r(rd)}, ${r(rs)}`);
      case 'syscall': return R(mn, 'syscall', 'syscall');
      case 'break': return R(mn, 'syscall', 'break');
      case 'mfhi': case 'mflo': return R(mn, 'mfhilo', `${mn} ${r(rd)}`);
      case 'mthi': case 'mtlo': return R(mn, 'mthilo', `${mn} ${r(rs)}`);
      case 'mult': case 'multu': case 'div': case 'divu': return R(mn, 'muldiv', `${mn} ${r(rs)}, ${r(rt)}`);
      default: return R(mn, 'rtype', `${mn} ${r(rd)}, ${r(rs)}, ${r(rt)}`);
    }
  }
  if (op === 0x1c && funct === 0x02) return R('mul', 'rtype', `mul ${r(rd)}, ${r(rs)}, ${r(rt)}`);
  if (op === 0x01) {
    const mn = ({ 0x00: 'bltz', 0x01: 'bgez', 0x10: 'bltzal', 0x11: 'bgezal' } as Record<number, string>)[rt] ?? 'regimm';
    return I(mn, 'branch', `${mn} ${r(rs)}, ${simm >= 0 ? '+' : ''}${simm}`, `${simm} words`, 'condition');
  }
  if (op === 0x02 || op === 0x03) {
    const mn = op === 0x02 ? 'j' : 'jal';
    return {
      ...base, mnemonic: mn, format: 'J', klass: op === 0x02 ? 'jump' : 'jal', text: `${mn} ${hex(target << 2)}`,
      fields: [
        { name: 'opcode', bits: 6, value: op, kind: 'ctl', note: mn },
        { name: 'target', bits: 26, value: target, kind: 'imm', note: `${hex(target, 7)} × 4 = ${hex(target << 2)}` },
      ],
    };
  }
  if (op === 0x10) {
    const mn = rs === 0 ? 'mfc0' : rs === 4 ? 'mtc0' : funct === 0x18 ? 'eret' : 'cop0';
    return R(mn, 'cop0', mn === 'eret' ? 'eret' : `${mn} ${r(rt)}, $${rd}`);
  }
  if (op === 0x11) {
    if (rs === 0x08) {
      const mn = rt & 1 ? 'bc1t' : 'bc1f';
      return { ...I(mn, 'branch', `${mn} ${simm >= 0 ? '+' : ''}${simm}`, `${simm} words`, 'condition'), format: 'FI' };
    }
    if (rs === 0x00 || rs === 0x04) {
      const mn = rs === 0 ? 'mfc1' : 'mtc1';
      return { ...R(mn, 'fp', `${mn} ${r(rt)}, ${f(rd)}`), format: 'FR' };
    }
    const fmt = FMT[rs] ?? '?';
    const base2 = FP_FUNCT[funct] ?? '?';
    const mn = `${base2}.${fmt}`;
    const fd = shamt, fs = rd, ft = rt;
    const text = base2.startsWith('c.') ? `${mn} ${f(fs)}, ${f(ft)}` : ['abs', 'mov', 'neg'].includes(base2) || base2.startsWith('cvt') ? `${mn} ${f(fd)}, ${f(fs)}` : `${mn} ${f(fd)}, ${f(fs)}, ${f(ft)}`;
    return {
      ...base, mnemonic: mn, format: 'FR', klass: 'fp', text,
      fields: [
        { name: 'opcode', bits: 6, value: op, kind: 'ctl', note: 'COP1' },
        { name: 'fmt', bits: 5, value: rs, kind: 'ctl', note: fmt === 's' ? 'single' : fmt === 'd' ? 'double' : 'word' },
        { name: 'ft', bits: 5, value: ft, kind: 'reg', note: f(ft) },
        { name: 'fs', bits: 5, value: fs, kind: 'reg', note: f(fs) },
        { name: 'fd', bits: 5, value: fd, kind: 'reg', note: f(fd) },
        { name: 'funct', bits: 6, value: funct, kind: 'ctl', note: base2 },
      ],
    };
  }
  const mn = I_OP[op];
  if (!mn) return I('?', 'unknown', `.word ${hex(w)}`, String(simm));
  if (['beq', 'bne'].includes(mn)) return I(mn, 'branch', `${mn} ${r(rs)}, ${r(rt)}, ${simm >= 0 ? '+' : ''}${simm}`, `${simm} words from PC+4`);
  if (['blez', 'bgtz'].includes(mn)) return I(mn, 'branch', `${mn} ${r(rs)}, ${simm >= 0 ? '+' : ''}${simm}`, `${simm} words from PC+4`);
  if (mn === 'lui') return I(mn, 'lui', `lui ${r(rt)}, ${hex(imm, 4)}`, `${hex(imm, 4)} → upper half`);
  if (['andi', 'ori', 'xori'].includes(mn)) return I(mn, 'itype', `${mn} ${r(rt)}, ${r(rs)}, ${hex(imm, 4)}`, `${hex(imm, 4)} (zero-extended)`);
  if (['addi', 'addiu', 'slti', 'sltiu'].includes(mn)) return I(mn, 'itype', `${mn} ${r(rt)}, ${r(rs)}, ${simm}`, `${simm} (sign-extended)`);
  if (['lwc1', 'ldc1'].includes(mn)) return { ...I(mn, 'fpload', `${mn} ${f(rt)}, ${simm}(${r(rs)})`, `offset ${simm}`, f(rt)), format: 'FI' };
  if (['swc1', 'sdc1'].includes(mn)) return { ...I(mn, 'fpstore', `${mn} ${f(rt)}, ${simm}(${r(rs)})`, `offset ${simm}`, f(rt)), format: 'FI' };
  if (mn.startsWith('l')) return I(mn, 'load', `${mn} ${r(rt)}, ${simm}(${r(rs)})`, `offset ${simm}`);
  return I(mn, 'store', `${mn} ${r(rt)}, ${simm}(${r(rs)})`, `offset ${simm}`);
}

/* ---------------- Register-transfer description ---------------- */

export function rtl(d: Decoded): string {
  const rs = r(d.rs), rt = r(d.rt), rd = r(d.rd);
  const sym: Record<string, string> = {
    add: '+', addu: '+', sub: '−', subu: '−', and: '&', or: '|', xor: '^', sllv: '<<', srlv: '>>', srav: '>>',
  };
  switch (d.mnemonic) {
    case 'nop': return 'Nothing changes but the PC.';
    case 'add': case 'addu': case 'sub': case 'subu': case 'and': case 'or': case 'xor': return `${rd} ← ${rs} ${sym[d.mnemonic]} ${rt}`;
    case 'sllv': case 'srlv': case 'srav': return `${rd} ← ${rt} ${sym[d.mnemonic]} ${rs}`;
    case 'nor': return `${rd} ← ¬(${rs} | ${rt})`;
    case 'slt': case 'sltu': return `${rd} ← (${rs} < ${rt}) ? 1 : 0`;
    case 'sll': return `${rd} ← ${rt} << ${d.shamt}`;
    case 'srl': case 'sra': return `${rd} ← ${rt} >> ${d.shamt}`;
    case 'mul': return `${rd} ← ${rs} × ${rt}`;
    case 'mult': case 'multu': return `HI:LO ← ${rs} × ${rt}`;
    case 'div': case 'divu': return `LO ← ${rs} ÷ ${rt};  HI ← ${rs} mod ${rt}`;
    case 'mfhi': return `${rd} ← HI`;
    case 'mflo': return `${rd} ← LO`;
    case 'mthi': return `HI ← ${rs}`;
    case 'mtlo': return `LO ← ${rs}`;
    case 'jr': return `PC ← ${rs}`;
    case 'jalr': return `${rd} ← PC + 4;  PC ← ${rs}`;
    case 'syscall': return 'Service chosen by $v0 runs';
    case 'addi': case 'addiu': return `${rt} ← ${rs} + ${d.simm}`;
    case 'slti': case 'sltiu': return `${rt} ← (${rs} < ${d.simm}) ? 1 : 0`;
    case 'andi': return `${rt} ← ${rs} & ${hex(d.imm, 4)}`;
    case 'ori': return `${rt} ← ${rs} | ${hex(d.imm, 4)}`;
    case 'xori': return `${rt} ← ${rs} ^ ${hex(d.imm, 4)}`;
    case 'lui': return `${rt} ← ${hex(d.imm, 4)} << 16`;
    case 'lw': case 'lh': case 'lb': case 'lhu': case 'lbu': return `${rt} ← Mem[${rs} + ${d.simm}]`;
    case 'sw': case 'sh': case 'sb': return `Mem[${rs} + ${d.simm}] ← ${rt}`;
    case 'lwc1': case 'ldc1': return `$f${d.rt} ← Mem[${rs} + ${d.simm}]`;
    case 'swc1': case 'sdc1': return `Mem[${rs} + ${d.simm}] ← $f${d.rt}`;
    case 'beq': return `if ${rs} = ${rt}: PC ← PC + 4 + ${d.simm} × 4`;
    case 'bne': return `if ${rs} ≠ ${rt}: PC ← PC + 4 + ${d.simm} × 4`;
    case 'blez': return `if ${rs} ≤ 0: PC ← PC + 4 + ${d.simm} × 4`;
    case 'bgtz': return `if ${rs} > 0: PC ← PC + 4 + ${d.simm} × 4`;
    case 'bltz': return `if ${rs} < 0: PC ← PC + 4 + ${d.simm} × 4`;
    case 'bgez': return `if ${rs} ≥ 0: PC ← PC + 4 + ${d.simm} × 4`;
    case 'bc1t': return `if FCC: PC ← PC + 4 + ${d.simm} × 4`;
    case 'bc1f': return `if ¬FCC: PC ← PC + 4 + ${d.simm} × 4`;
    case 'j': return `PC ← ${hex(d.target << 2)}`;
    case 'jal': return `$ra ← PC + 4;  PC ← ${hex(d.target << 2)}`;
    default:
      if (d.klass === 'fp') return `Coprocessor 1: ${d.text}`;
      if (d.klass === 'cop0') return `Coprocessor 0: ${d.text}`;
      return d.text;
  }
}

/* ---------------- Single-cycle datapath model ---------------- */

export type Signal = 0 | 1 | 'X';
export interface Control {
  RegDst: Signal; ALUSrc: Signal; MemtoReg: Signal; RegWrite: Signal;
  MemRead: Signal; MemWrite: Signal; Branch: Signal; Jump: Signal; ALUOp: string;
}

export interface Activation {
  units: Set<string>;
  wires: Set<string>;
  control: Control;
  nextPc: number;
  taken: boolean | null;
  values: Partial<Record<'rs' | 'rt' | 'imm' | 'alu' | 'mem' | 'next' | 'wb', string>>;
  caption: string;
}

const COMMON_UNITS = ['pc', 'add4', 'im', 'ctrl', 'pcsrc'];
const COMMON_WIRES = ['pc_im', 'pc_add', 'four', 'bus', 'op_ctrl', 'mux_pc'];

const ctl = (c: Partial<Control>): Control => ({
  RegDst: 0, ALUSrc: 0, MemtoReg: 0, RegWrite: 0, MemRead: 0, MemWrite: 0, Branch: 0, Jump: 0, ALUOp: '00', ...c,
});

function aluCompute(d: Decoded, a: number, b: number): number | null {
  switch (d.mnemonic) {
    case 'add': case 'addu': case 'addi': case 'addiu': return s32(a + b);
    case 'sub': case 'subu': return s32(a - b);
    case 'and': case 'andi': return a & b;
    case 'or': case 'ori': return a | b;
    case 'xor': case 'xori': return a ^ b;
    case 'nor': return ~(a | b);
    case 'slt': case 'slti': return s32(a) < s32(b) ? 1 : 0;
    case 'sltu': case 'sltiu': return u32(a) < u32(b) ? 1 : 0;
    case 'sll': return b << d.shamt;
    case 'srl': return b >>> d.shamt;
    case 'sra': return b >> d.shamt;
    case 'mul': return Math.imul(a, b);
    case 'lui': return d.imm << 16;
    default:
      if (['load', 'store', 'fpload', 'fpstore'].includes(d.klass)) return s32(a + b);
      return null;
  }
}

/**
 * Which units and wires of the single-cycle datapath carry this instruction,
 * computed from the instruction at the PC and the current register file.
 */
export function activate(d: Decoded, pc: number, regs: number[], readMem?: (addr: number) => number | undefined): Activation {
  const units = new Set(COMMON_UNITS);
  const wires = new Set(COMMON_WIRES);
  const add = (u: string[], w: string[]) => { u.forEach((x) => units.add(x)); w.forEach((x) => wires.add(x)); };
  const rsV = regs[d.rs] ?? 0, rtV = regs[d.rt] ?? 0;
  const values: Activation['values'] = {};
  let control = ctl({});
  let nextPc = u32(pc + 4);
  let taken: boolean | null = null;
  let caption = '';
  const name = d.mnemonic;

  switch (d.klass) {
    case 'rtype': case 'shift': {
      const usesRs = d.klass === 'rtype';
      add(['reg', 'regdst', 'alusrc', 'alu', 'memtoreg'], ['rt', 'rd_dst', 'dst_reg', 'rd2_alusrc', 'alusrc_alu', 'alu_wb', 'wb_loop', 'pc4']);
      if (usesRs) add([], ['rs', 'rd1_alu']);
      control = ctl({ RegDst: 1, RegWrite: 1, ALUOp: '10' });
      const res = aluCompute(d, rsV, rtV);
      if (usesRs) values.rs = hex(rsV);
      values.rt = hex(rtV);
      if (res !== null) values.alu = hex(res);
      caption = `${name} on the single-cycle datapath. The register file reads ${usesRs ? 'two registers' : REG_NAMES[d.rt]}, the ALU ${d.klass === 'shift' ? 'shifts' : 'combines them'}, and the result is written back to ${REG_NAMES[d.rd]}; data memory sits idle.`;
      break;
    }
    case 'itype': case 'lui': {
      add(['reg', 'regdst', 'sext', 'alusrc', 'alu', 'memtoreg'], ['rt_dst', 'dst_reg', 'imm', 'sext_out', 'alusrc_in1', 'alusrc_alu', 'alu_wb', 'wb_loop', 'pc4']);
      if (d.klass === 'itype') add([], ['rs', 'rd1_alu']);
      control = ctl({ ALUSrc: 1, RegWrite: 1, ALUOp: name === 'addi' || name === 'addiu' ? '00' : '11' });
      const immV = ['andi', 'ori', 'xori'].includes(name) ? d.imm : d.simm;
      const res = aluCompute(d, rsV, immV);
      if (d.klass === 'itype') values.rs = hex(rsV);
      values.imm = String(name === 'lui' ? hex(d.imm, 4) : immV);
      if (res !== null) values.alu = hex(res);
      caption = d.klass === 'lui'
        ? `lui places the 16-bit immediate in the upper half of ${REG_NAMES[d.rt]}; the lower half becomes zero.`
        : `${name} on the single-cycle datapath. The register file reads ${REG_NAMES[d.rs]}, the ALU combines it with the ${['andi', 'ori', 'xori'].includes(name) ? 'zero' : 'sign'}-extended immediate, and the result is written back to ${REG_NAMES[d.rt]}; data memory sits idle.`;
      break;
    }
    case 'load': case 'fpload': {
      add(['reg', 'sext', 'alusrc', 'alu', 'dm', 'memtoreg'], ['rs', 'rd1_alu', 'imm', 'sext_out', 'alusrc_in1', 'alusrc_alu', 'alu_dm', 'dm_wb', 'pc4']);
      if (d.klass === 'load') add(['regdst'], ['rt_dst', 'dst_reg', 'wb_loop']);
      control = ctl({ ALUSrc: 1, MemtoReg: 1, RegWrite: d.klass === 'load' ? 1 : 0, MemRead: 1, ALUOp: '00', RegDst: 0 });
      const addr = u32(rsV + d.simm);
      values.rs = hex(rsV);
      values.imm = String(d.simm);
      values.alu = hex(addr);
      const m = readMem?.(addr);
      if (m !== undefined) values.mem = hex(m);
      caption = `${name} computes the address ${REG_NAMES[d.rs]} + ${d.simm} in the ALU, reads data memory there, and writes the word into ${d.klass === 'load' ? REG_NAMES[d.rt] : '$f' + d.rt}.`;
      break;
    }
    case 'store': case 'fpstore': {
      add(['reg', 'sext', 'alusrc', 'alu', 'dm'], ['rs', 'rd1_alu', 'imm', 'sext_out', 'alusrc_in1', 'alusrc_alu', 'alu_dm', 'pc4']);
      if (d.klass === 'store') add([], ['rt', 'rd2_dm']);
      control = ctl({ RegDst: 'X', ALUSrc: 1, MemtoReg: 'X', MemWrite: 1, ALUOp: '00' });
      const addr = u32(rsV + d.simm);
      values.rs = hex(rsV);
      values.imm = String(d.simm);
      values.alu = hex(addr);
      if (d.klass === 'store') values.rt = hex(rtV);
      caption = `${name} computes the address ${REG_NAMES[d.rs]} + ${d.simm} in the ALU and writes ${d.klass === 'store' ? REG_NAMES[d.rt] : '$f' + d.rt} into data memory there. Nothing is written back to the register file.`;
      break;
    }
    case 'branch': {
      add(['reg', 'alusrc', 'alu', 'and', 'sext', 'shift', 'badd'], ['rs', 'rd1_alu', 'alusrc_alu', 'zero_and', 'imm', 'sext_out', 'shift_in', 'shift_badd', 'pc4_badd']);
      if (['beq', 'bne'].includes(name)) add([], ['rt', 'rd2_alusrc']);
      control = ctl({ RegDst: 'X', MemtoReg: 'X', Branch: 1, ALUOp: '01' });
      const a = s32(rsV), b = s32(rtV);
      taken = name === 'beq' ? a === b : name === 'bne' ? a !== b : name === 'blez' ? a <= 0 : name === 'bgtz' ? a > 0
        : name === 'bltz' || name === 'bltzal' ? a < 0 : name === 'bgez' || name === 'bgezal' ? a >= 0 : null;
      const target = u32(pc + 4 + d.simm * 4);
      if (taken) { wires.add('badd_mux'); nextPc = target; } else wires.add('pc4');
      values.rs = hex(rsV);
      if (['beq', 'bne'].includes(name)) values.rt = hex(rtV);
      values.imm = String(d.simm);
      caption = taken === null
        ? `${name} compares in the ALU while the adder computes the target ${hex(target)}.`
        : `${name} subtracts in the ALU to compare; the branch is ${taken ? 'taken' : 'not taken'}, so the next PC is ${taken ? 'the branch target' : 'PC + 4'}, ${hex(nextPc)}.`;
      break;
    }
    case 'jump': case 'jal': {
      wires.add('jump');
      control = ctl({ RegDst: 'X', MemtoReg: 'X', Jump: 1, RegWrite: d.klass === 'jal' ? 1 : 0, ALUOp: 'X' as unknown as string });
      nextPc = u32(((pc + 4) & 0xf0000000) | (d.target << 2));
      if (d.klass === 'jal') { add(['reg'], ['dst_reg']); values.wb = hex(pc + 4); }
      caption = d.klass === 'jal'
        ? `jal saves the return address ${hex(pc + 4)} in $ra and jumps to ${hex(nextPc)}. The ALU and data memory sit idle.`
        : `j replaces the PC with ${hex(nextPc)}: the 26-bit target, shifted left two bits, joined to the top of PC + 4.`;
      break;
    }
    case 'jr': case 'jalr': {
      add(['reg'], ['rs']);
      control = ctl({ RegDst: d.klass === 'jalr' ? 1 : 'X', MemtoReg: 'X', Jump: 1, RegWrite: d.klass === 'jalr' ? 1 : 0, ALUOp: 'X' });
      nextPc = u32(rsV);
      values.rs = hex(rsV);
      caption = `${name} reads ${REG_NAMES[d.rs]} and loads it into the PC, returning to ${hex(nextPc)}.`;
      break;
    }
    case 'muldiv': {
      add(['reg', 'alusrc', 'alu', 'hilo'], ['rs', 'rt', 'rd1_alu', 'rd2_alusrc', 'alusrc_alu', 'hilo', 'pc4']);
      control = ctl({ RegDst: 'X', MemtoReg: 'X', ALUOp: '10' });
      values.rs = hex(rsV); values.rt = hex(rtV);
      caption = `${name} feeds ${REG_NAMES[d.rs]} and ${REG_NAMES[d.rt]} to the multiply/divide unit, which writes the special registers HI and LO.`;
      break;
    }
    case 'mfhilo': {
      add(['reg', 'regdst', 'hilo', 'memtoreg'], ['rd_dst', 'dst_reg', 'hilo', 'wb_loop', 'pc4']);
      control = ctl({ RegDst: 1, RegWrite: 1, ALUOp: 'X' });
      caption = `${name} copies ${name === 'mfhi' ? 'HI' : 'LO'} into ${REG_NAMES[d.rd]}.`;
      break;
    }
    case 'mthilo': {
      add(['reg', 'alu', 'hilo'], ['rs', 'rd1_alu', 'hilo', 'pc4']);
      control = ctl({ RegDst: 'X', MemtoReg: 'X', ALUOp: 'X' });
      caption = `${name} copies ${REG_NAMES[d.rs]} into ${name === 'mthi' ? 'HI' : 'LO'}.`;
      break;
    }
    case 'syscall': {
      wires.add('pc4');
      control = ctl({ RegDst: 'X', MemtoReg: 'X', ALUOp: 'X' });
      caption = `syscall hands control to the environment, which reads $v0 = ${s32(regs[2] ?? 0)} to choose the service. The datapath only advances the PC.`;
      break;
    }
    case 'fp': {
      wires.add('pc4');
      control = ctl({ RegDst: 'X', MemtoReg: 'X', ALUOp: 'X' });
      caption = `${name} runs in Coprocessor 1, the floating-point unit, beside this datapath; the integer datapath only fetches it and advances the PC.`;
      break;
    }
    case 'cop0': {
      wires.add('pc4');
      control = ctl({ RegDst: 'X', MemtoReg: 'X', ALUOp: 'X' });
      caption = `${name} talks to Coprocessor 0, which holds Status, Cause and EPC for exceptions.`;
      break;
    }
    case 'nop': {
      wires.add('pc4');
      caption = 'nop is sll $zero, $zero, 0: every unit idles and only the PC advances.';
      break;
    }
    default:
      wires.add('pc4');
      caption = 'This word does not decode to an instruction the datapath knows.';
  }
  values.next = hex(nextPc);
  return { units, wires, control, nextPc, taken, values, caption };
}

export function mixClass(d: Decoded): string {
  switch (d.klass) {
    case 'load': case 'fpload': return 'load';
    case 'store': case 'fpstore': return 'store';
    case 'branch': return 'branch';
    case 'jump': case 'jal': case 'jr': case 'jalr': return 'jump';
    case 'muldiv': case 'mfhilo': case 'mthilo': return 'muldiv';
    case 'fp': return 'fp';
    case 'syscall': return 'syscall';
    default: return 'alu';
  }
}

/** Resources an instruction uses, for the textbook's multi-cycle pipeline glyphs. */
export function stageUse(d: Decoded) {
  const writes = ['rtype', 'shift', 'itype', 'lui', 'load', 'jal', 'jalr', 'mfhilo'].includes(d.klass);
  const reads = !['jump', 'jal', 'nop', 'lui', 'syscall'].includes(d.klass);
  const mem = ['load', 'store', 'fpload', 'fpstore'].includes(d.klass);
  const alu = !['jump', 'jal', 'nop', 'syscall'].includes(d.klass);
  return { reads, alu, mem, writes };
}
