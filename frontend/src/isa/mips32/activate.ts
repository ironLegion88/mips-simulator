/*
 * The single-cycle datapath of MIPS32: which units, wires and control signals each instruction uses.
 */
import { hex, s32, u32 } from '../../lib/format';
import type { Activation as Path, Signal, StageUse } from '../types';
import { REG_NAMES, type Decoded } from './decode';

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

export const SIGNALS = [
  { name: 'RegDst', does: 'write rd (1) or rt (0)' },
  { name: 'ALUSrc', does: 'ALU input B is the immediate (1) or a register (0)' },
  { name: 'MemtoReg', does: 'write back memory data (1) or the ALU result (0)' },
  { name: 'RegWrite', does: 'the register file is written' },
  { name: 'MemRead', does: 'data memory is read' },
  { name: 'MemWrite', does: 'data memory is written' },
  { name: 'Branch', does: 'a taken branch may replace PC + 4' },
  { name: 'Jump', does: 'the jump target replaces PC + 4' },
  { name: 'ALUOp', does: 'tells ALU control which operation family' },
] as const;

export type SignalName = (typeof SIGNALS)[number]['name'];
export type Control = Record<Exclude<SignalName, 'ALUOp'>, Signal> & { ALUOp: string };

export interface Activation extends Path {
  control: Control;
  values: Partial<Record<'rs' | 'rt' | 'imm' | 'alu' | 'mem' | 'next' | 'wb', string>>;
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
    case 'sllv': return b << (a & 31);
    case 'srlv': return b >>> (a & 31);
    case 'srav': return b >> (a & 31);
    case 'clz': return Math.clz32(a);
    case 'clo': return Math.clz32(~a);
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
      const counts = name === 'clz' || name === 'clo'; // these read rs alone
      const usesRs = d.klass === 'rtype', usesRt = !counts;
      add(['reg', 'regdst', 'alu', 'memtoreg'], ['rd_dst', 'dst_reg', 'alu_wb', 'wb_loop', 'pc4']);
      if (usesRs) add([], ['rs', 'rd1_alu']);
      if (usesRt) add(['alusrc'], ['rt', 'rd2_alusrc', 'alusrc_alu']);
      control = ctl({ RegDst: 1, ALUSrc: usesRt ? 0 : 'X', RegWrite: 1, ALUOp: '10' });
      const res = aluCompute(d, rsV, rtV);
      if (usesRs) values.rs = hex(rsV);
      if (usesRt) values.rt = hex(rtV);
      if (res !== null) values.alu = hex(res);
      caption = `${name} on the single-cycle datapath. The register file reads ${counts ? REG_NAMES[d.rs] : usesRs ? 'two registers' : REG_NAMES[d.rt]}, the ALU ${counts ? `counts its leading ${name === 'clz' ? 'zeros' : 'ones'}` : d.klass === 'shift' ? 'shifts it' : 'combines them'}, and the result is written back to ${REG_NAMES[d.rd]}; data memory sits idle.`;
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
      control = ctl({ RegDst: 'X', MemtoReg: 'X', Jump: 1, RegWrite: d.klass === 'jal' ? 1 : 0, ALUOp: 'X' });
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
      // As in MARS, jalr writes the link before it reads a target held in the same register
      const linkFirst = d.klass === 'jalr' && d.rs === d.rd && d.rd !== 0;
      nextPc = linkFirst ? u32(pc + 4) : u32(rsV);
      values.rs = hex(rsV);
      caption = linkFirst
        ? `jalr writes the return address to ${REG_NAMES[d.rd]} first, so the PC goes on to ${hex(nextPc)}. MIPS32 leaves the use of one register for both undefined.`
        : `${name} reads ${REG_NAMES[d.rs]} and loads it into the PC, returning to ${hex(nextPc)}.`;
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

/** Resources an instruction uses, for the textbook's multi-cycle pipeline glyphs. */
export function stageUse(d: Decoded): StageUse {
  const writes = ['rtype', 'shift', 'itype', 'lui', 'load', 'jal', 'jalr', 'mfhilo'].includes(d.klass);
  const reads = !['jump', 'jal', 'nop', 'lui', 'syscall'].includes(d.klass);
  const mem = ['load', 'store', 'fpload', 'fpstore'].includes(d.klass);
  const alu = !['jump', 'jal', 'nop', 'syscall'].includes(d.klass);
  return { reads, alu, mem, writes };
}
