import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { activate, anyRegName, regRole, stageUse } from '@/isa/mips32/activate';
import { decode } from '@/isa/mips32/decode';

const PC = 0x00400010;
const T0 = 8, T1 = 9, SP = 29;
const golden: { name: string; word: number }[] = JSON.parse(readFileSync(new URL('../../../isa/mips32/golden.json', import.meta.url), 'utf8')).cases;

/** The path of one word with these register values. */
function path(word: number, values: Record<number, number> = {}, memory: Record<number, number> = {}) {
  const regs = Array.from({ length: 32 }, (_, n) => values[n] ?? 0);
  return activate(decode(word), PC, regs, (a) => memory[a]);
}

describe('the single-cycle datapath', () => {
  it('sends an add from two registers through the ALU and back', () => {
    const { units, wires, control, values, nextPc } = path(0x01095020, { [T0]: 7, [T1]: -9 }); // add $t2, $t0, $t1
    expect(units).toContain('alu');
    expect(units).not.toContain('dm');
    expect(wires).toContain('rd1_alu');
    expect(wires).toContain('wb_loop');
    expect(control).toMatchObject({ RegDst: 1, ALUSrc: 0, RegWrite: 1, MemRead: 0, MemWrite: 0, Branch: 0, Jump: 0 });
    expect(values.alu).toBe('0xFFFFFFFE');
    expect(nextPc).toBe(PC + 4);
  });

  it('counts leading bits of one register', () => {
    const clz = path(0x71005020, { [T0]: 0xff }), clo = path(0x71005021, { [T0]: -2 }); // clz $t2, $t0; clo $t2, $t0
    expect(clz.values).toMatchObject({ rs: '0x000000FF', alu: '0x00000018' });
    expect(clo.values).toMatchObject({ rs: '0xFFFFFFFE', alu: '0x0000001F' });
    for (const { values, wires, caption } of [clz, clo]) {
      expect(values.rt).toBeUndefined();
      expect(wires).toContain('rd1_alu');
      expect(wires).not.toContain('rt');
      expect(caption).toContain('reads $t0, the ALU counts its leading');
    }
  });

  it('shows what the ALU makes of every instruction that writes its result to rd', () => {
    const silent = golden.filter(({ word }) => ['rtype', 'shift'].includes(decode(word).klass) && path(word).values.alu === undefined);
    expect(silent).toEqual([]);
    expect(path(0x01285004, { [T0]: 1, [T1]: 33 }).values.alu).toBe('0x00000002'); // sllv $t2, $t0, $t1 uses the low five bits
    expect(path(0x01285007, { [T0]: -8, [T1]: 1 }).values.alu).toBe('0xFFFFFFFC'); // srav
  });

  it('reads data memory for a load and writes the word back', () => {
    const { units, wires, control, values } = path(0x8fa8fffc, { [SP]: 0x7fffeff0 }, { 0x7fffefec: 42 }); // lw $t0, -4($sp)
    expect(units).toContain('dm');
    expect(units).toContain('sext');
    expect(wires).toContain('dm_wb');
    expect(wires).toContain('wb_loop');
    expect(control).toMatchObject({ ALUSrc: 1, MemtoReg: 1, RegWrite: 1, MemRead: 1, MemWrite: 0 });
    expect(values).toMatchObject({ alu: '0x7FFFEFEC', mem: '0x0000002A', imm: '-4' });
  });

  it('writes data memory for a store, and no register', () => {
    const { wires, control, values } = path(0xafa80008, { [SP]: 0x7fffeff0, [T0]: 5 }); // sw $t0, 8($sp)
    expect(wires).toContain('rd2_dm');
    expect(wires).not.toContain('wb_loop');
    expect(control).toMatchObject({ RegWrite: 0, MemWrite: 1, MemRead: 0 });
    expect(values).toMatchObject({ alu: '0x7FFFEFF8', rt: '0x00000005' });
  });

  it('takes a branch only when its condition holds', () => {
    const beq = 0x11090003; // beq $t0, $t1, +3
    const taken = path(beq, { [T0]: 4, [T1]: 4 }), not = path(beq, { [T0]: 4 });
    expect(taken).toMatchObject({ taken: true, nextPc: PC + 4 + 12 });
    expect(taken.wires).toContain('badd_mux');
    expect(taken.wires).not.toContain('pc4');
    expect(not).toMatchObject({ taken: false, nextPc: PC + 4 });
    expect(not.wires).toContain('pc4');
    expect(not.wires).not.toContain('badd_mux');
  });

  it.each([
    ['blez', 0x19000001, [[-1, true], [0, true], [1, false]]],
    ['bgtz', 0x1d000001, [[-1, false], [0, false], [1, true]]],
    ['bltz', 0x05000001, [[-1, true], [0, false], [1, false]]],
    ['bgez', 0x05010001, [[-1, false], [0, true], [1, true]]],
  ] as [string, number, [number, boolean][]][])('compares %s with zero as signed numbers', (name, word, cases) => {
    expect(decode(word).mnemonic).toBe(name);
    for (const [value, taken] of cases) expect(path(word, { [T0]: value >>> 0 }).taken, `${name} ${value}`).toBe(taken);
  });

  it('jumps to the target, and links where the instruction says', () => {
    expect(path(0x08100000)).toMatchObject({ nextPc: 0x00400000, control: { Jump: 1, RegWrite: 0 } }); // j
    expect(path(0x0c100000)).toMatchObject({ nextPc: 0x00400000, control: { Jump: 1, RegWrite: 1 }, values: { wb: '0x00400014' } }); // jal
    expect(path(0x03e00008, { 31: 0x00400020 })).toMatchObject({ nextPc: 0x00400020, control: { Jump: 1, RegWrite: 0 } }); // jr $ra
  });

  it('describes every instruction, and always fetches', () => {
    for (const { name, word } of golden) {
      const { units, caption, values } = path(word);
      expect(units, name).toContain('pc');
      expect(units, name).toContain('im');
      expect(caption, name).toMatch(/\.$/);
      expect(caption, name).not.toMatch(/undefined|NaN|does not decode/);
      expect(values.next, name).toMatch(/^0x[0-9A-F]{8}$/);
    }
  });
});

describe('the pipeline glyphs', () => {
  it('shows which stages an instruction uses', () => {
    expect(stageUse(decode(0x01095020))).toEqual({ reads: true, alu: true, mem: false, writes: true }); // add
    expect(stageUse(decode(0x8fa8fffc))).toEqual({ reads: true, alu: true, mem: true, writes: true }); // lw
    expect(stageUse(decode(0xafa80008))).toEqual({ reads: true, alu: true, mem: true, writes: false }); // sw
    expect(stageUse(decode(0x08100000))).toEqual({ reads: false, alu: false, mem: false, writes: false }); // j
  });
});

describe('register names', () => {
  it('names every register the timing model reports', () => {
    expect([0, 31, 32, 63, 64, 65, 66].map(anyRegName)).toEqual(['$zero', '$ra', '$f0', '$f31', 'HI', 'LO', 'the FP condition flag']);
  });

  it('gives every register a role', () => {
    expect([0, 1, 2, 4, 8, 16, 24, 26, 28, 29, 30, 31].map(regRole)).toEqual([
      'always zero', 'assembler temporary', 'result', 'argument', 'temporary', 'saved', 'temporary', 'kernel',
      'global pointer', 'stack pointer', 'frame pointer', 'return address',
    ]);
  });
});
