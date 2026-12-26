import { describe, expect, it } from 'vitest';
import { isaOf } from '@/isa';
import { referenceOf, registerName, statement, uncommented } from '@/isa/derive';
import type { InstrSpec, RegisterFileSpec } from '@/isa/table';

const mips = isaOf('mips32');

describe('the instruction sets', () => {
  it('are found by the id that the simulator gives', () => {
    expect(mips).toMatchObject({ id: 'mips32', name: 'MIPS32' });
    expect(isaOf(undefined)).toBe(mips); // a simulator that does not say
    expect(() => isaOf('z80')).toThrow('does not know the instruction set "z80"');
  });
});

/** Two register files of a machine that is not MIPS32. */
const file = (spec: Partial<RegisterFileSpec>): RegisterFileSpec => ({
  id: '', count: 0, width: 32, names: {}, numeric: null, zero: null, timing_base: null, at_reset: {}, at_load: {}, pointers: {}, captions: {}, roles: {}, ...spec,
});
const registers = {
  gpr: file({ count: 32, names: { 0: 'zero', 1: 'ra', 31: 't6' }, timing_base: 0 }),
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
