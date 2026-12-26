import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { REG_NAMES } from '@/isa/mips32/decode';
import { ENVIRONMENT, REGISTERS } from '@/isa/mips32/table.generated';
import { firstRegisters, nameOf, regionOf, registerName, stackPointers } from '@/isa/derive';
import { SYSCALLS } from '@/lib/reference';

/**
 * The registers and the environment of MIPS32 (isa/mips32/registers.toml and environment.toml): the generated data and
 * what the pages show agree with values that are written out. backend/tests/test_isa_machine.py does this for the simulator.
 */
const expected = JSON.parse(readFileSync(new URL('../../../backend/tests/fixtures/mips32_machine.json', import.meta.url), 'utf8'));
const address = (a: number) => `0x${a.toString(16).padStart(8, '0')}`;

describe('registers', () => {
  it('have the names and roles that the pages show', () => {
    expect(Object.values(REGISTERS.gpr.names)).toEqual(expected.names.gpr);
    expect(Object.values(REGISTERS.fpr.names)).toEqual(expected.names.fpr);
    expect(REGISTERS.cp0.names).toEqual(expected.names.cp0);
    expect(Object.values(REGISTERS.gpr.roles)).toEqual(expected.roles);
    expect(REG_NAMES).toEqual(expected.names.gpr);
  });

  it('are called by the names that the pipeline notes use', () => {
    expect(expected.captions.map((_: string, n: number) => registerName({ registers: REGISTERS }, n))).toEqual(expected.captions);
  });

  it('start with the values of a loaded program', () => {
    const start = Object.fromEntries(['gpr', 'cp0'].map((id) => {
      const values = Object.entries({ ...REGISTERS[id].at_reset, ...REGISTERS[id].at_load });
      return [id, Object.fromEntries(values.map(([n, v]) => [n, address(v)]))];
    }));
    expect(start).toEqual(expected.loaded);
    const first = firstRegisters({ registers: REGISTERS });
    expect(first).toHaveLength(32);
    expect(Object.fromEntries(first.flatMap((v, n) => (v ? [[n, address(v)]] : [])))).toEqual(expected.loaded.gpr);
    expect(stackPointers({ registers: REGISTERS })).toEqual({ stack: { n: 29, name: '$sp', start: 0x7fffeffc }, frame: { n: 30, name: '$fp', start: 0 } });
  });
});

describe('the environment', () => {
  it('allows at each address what the simulator allows', () => {
    for (const [a, access] of Object.entries(expected.access)) {
      const allowed = ENVIRONMENT.segments.filter((s) => s.first <= Number(a) && Number(a) <= s.last).flatMap((s) => s.access);
      expect(allowed, a).toEqual(access);
    }
  });

  it('calls each address what the Memory page calls it', () => {
    for (const [a, label] of Object.entries(expected.regions)) {
      expect(regionOf(ENVIRONMENT, Number(a)).label, a).toBe(label);
    }
    const shown = ENVIRONMENT.regions.filter((r) => r.name).map(({ id, name, base, note }) => ({ id, name, base: address(base), note }));
    expect(shown).toEqual(expected.shown);
  });

  it('has the start addresses, exceptions and syscalls that the pages show', () => {
    const { start } = ENVIRONMENT;
    expect({ text: address(start.text), data: address(start.data), heap: address(start.heap) }).toEqual(expected.start);
    expect(address(ENVIRONMENT.exception_vector)).toBe(expected.vector);
    expect(Object.fromEntries(ENVIRONMENT.exception_causes.map((c) => [c.code, c.text]))).toEqual(expected.causes);
    expect(ENVIRONMENT.syscalls.map(({ number, name, args, result, input }) => ({ code: number, name, args, result, input }))).toEqual(expected.syscalls);
    expect(nameOf({ registers: REGISTERS }, ENVIRONMENT.syscall_number)).toBe('$v0');
    expect(SYSCALLS).toEqual(ENVIRONMENT.syscalls.map(({ number, name, args, result }) => ({ code: number, name, args, result })));
  });
});
