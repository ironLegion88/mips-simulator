import { describe, expect, it } from 'vitest';
import { isaOf } from '@/isa';
import { firstRegisters, nameOf, referenceOf, regionOf, registerName, stackPointers, statement, uncommented } from '@/isa/derive';
import type { InstrSpec, RegionSpec, RegisterFileSpec } from '@/isa/table';
import { machine } from './fake-engine';

const mips = isaOf('mips32');

describe('the instruction sets', () => {
  it('are found by the id that the simulator gives', () => {
    expect(mips).toMatchObject({ id: 'mips32', name: 'MIPS32' });
    expect(isaOf(undefined)).toBe(mips); // a simulator that does not say
    expect(() => isaOf('z80')).toThrow('does not know the instruction set "z80"');
  });

  it('have words of their own to disassemble', () => {
    const words = mips.sampleWords.split('\n').map((hex) => mips.decode(parseInt(hex, 16)));
    expect(words.map((d) => d.text)).toEqual(['addi $sp, $sp, -8', 'sw $ra, 4($sp)', 'sw $a0, 0($sp)', 'slti $t0, $a0, 2', 'beq $t0, $zero, +3']);
  });

  it('show their other registers with or without a state', () => {
    expect(mips.extraRegisters(null)).toEqual([{ name: 'HI', value: 0, changed: false }, { name: 'LO', value: 0, changed: false }]);
    const last_change = { pc_from: 0, registers: [], fpu: [], hi: true, lo: false, memory: [] };
    expect(mips.extraRegisters(machine({ hi: 7, lo: 9, last_change }))).toEqual([{ name: 'HI', value: 7, changed: true }, { name: 'LO', value: 9, changed: false }]);
  });
});

/** Two register files of a machine that is not MIPS32. */
const file = (spec: Partial<RegisterFileSpec>): RegisterFileSpec => ({
  id: '', count: 0, width: 32, names: {}, numeric: null, zero: null, timing_base: null, at_reset: {}, at_load: {}, pointers: {}, captions: {}, roles: {}, ...spec,
});
const registers = {
  gpr: file({ count: 32, names: { 0: 'zero', 1: 'ra', 2: 'sp', 31: 't6' }, timing_base: 0, at_load: { 2: 0xfffffff0 }, pointers: { stack: 2 } }),
  csr: file({ count: 4096, names: { 0x300: 'mstatus' } }),
  flags: file({ count: 1, names: { 0: 'V' }, captions: { 0: 'the overflow flag' }, timing_base: 32 }),
};

describe('registerName', () => {
  it('reads the number of the timing model', () => {
    expect([0, 1, 31, 32].map((id) => registerName({ registers }, id))).toEqual(['zero', 'ra', 't6', 'the overflow flag']);
  });

  it('gives the number of a register without a name', () => {
    expect([5, 33, 0x300].map((id) => registerName({ registers }, id))).toEqual(['register 5', 'register 33', 'register 768']);
  });
});

describe('the registers', () => {
  it('have names by file and number', () => {
    expect(['gpr.2', 'csr.768', 'pc'].map((place) => nameOf({ registers }, place))).toEqual(['sp', 'mstatus', 'PC']);
  });

  it('start with what loading a program puts in them', () => {
    expect(firstRegisters({ registers }).slice(0, 4)).toEqual([0, 0, 0xfffffff0, 0]);
  });

  it('point into the stack, with or without a frame pointer', () => {
    expect(stackPointers({ registers })).toEqual({ stack: { n: 2, name: 'sp', start: 0xfffffff0 }, frame: null });
    expect(() => stackPointers({ registers: { gpr: registers.csr } })).toThrow('no stack pointer');
  });
});

describe('regionOf', () => {
  const region = (id: string, first: number): RegionSpec => ({ id, label: id, first, base: first, name: null, note: null, pointer: null });
  const regions = [region('stack', 0x80000000), region('text', 0x1000), region('reserved', 0)];

  it('finds the nearest region below an address, which may be negative as a number', () => {
    expect([0, 0xfff, 0x1000, 0x7fffffff, 0x80000000, -4].map((a) => regionOf({ regions }, a).id)).toEqual(['reserved', 'reserved', 'text', 'text', 'stack', 'stack']);
  });
});

describe('referenceOf', () => {
  const entry = (spec: Partial<InstrSpec>) => ({ kind: 'real', syntax: '', format: null, group: null, does: null, note: null, ...spec }) as InstrSpec;
  const formats = { U: { fields: {}, key: [], family: 'U', sources: [] } };

  it('lists what has a description, in order', () => {
    const instructions = [
      entry({ name: 'lui', format: 'U', syntax: 'rd, imm', group: 'Arithmetic', does: 'loads the upper bits', note: 'then addi' }),
      entry({ name: 'custom', format: 'U' }),
      entry({ name: 'ret', kind: 'pseudo', group: 'Pseudo', does: 'returns' }),
    ];
    expect(referenceOf({ instructions, formats })).toEqual([
      { mn: 'lui', syntax: 'lui rd, imm', format: 'U', group: 'Arithmetic', does: 'loads the upper bits', note: 'then addi' },
      { mn: 'ret', syntax: 'ret', format: 'pseudo', group: 'Pseudo', does: 'returns', note: undefined },
    ]);
  });
});

describe('a line of a program', () => {
  it('is quoted without its comment', () => {
    expect(uncommented('  loop: addi $t0, $t0, 1   # count', mips.language)).toBe('loop: addi $t0, $t0, 1');
    expect(uncommented('ldr r0, [r1] // load', { comment: '//' })).toBe('ldr r0, [r1]');
    expect(uncommented('# only this', mips.language)).toBe('');
  });

  it('has a statement after its label', () => {
    expect(statement('  loop: addi $t0, $t0, 1   # count: up', mips.language)).toBe('addi $t0, $t0, 1');
    expect(statement('main:', mips.language)).toBe('');
    expect(statement('    lw $t0, 4($sp)', mips.language)).toBe('lw $t0, 4($sp)');
  });
});
