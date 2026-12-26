/*
 * What the pages read out of a module's data. Nothing here belongs to one instruction set.
 */
import type { Environment, IsaTable, RegionSpec } from './table';
import type { IsaModule, Language } from './types';

type WithRegisters = Pick<IsaModule, 'registers'>;

/** What the notes of the pipeline call a register, from the timing model's number for it. */
export function registerName({ registers }: WithRegisters, id: number): string {
  for (const { timing_base, names, captions } of Object.values(registers)) {
    const n = timing_base === null ? -1 : id - timing_base;
    if (n in names) return captions[n] ?? names[n];
  }
  return `register ${id}`;
}

/** The name of a register that the data call "file.number", or of the program counter, "pc". */
export function nameOf({ registers }: WithRegisters, place: string): string {
  if (place === 'pc') return 'PC';
  const [file, n] = place.split('.');
  return registers[file].names[Number(n)];
}

/** The general registers of a program that was just loaded. */
export function firstRegisters({ registers: { gpr } }: WithRegisters): number[] {
  return Array.from({ length: gpr.count }, (_, n) => gpr.at_load[n] ?? gpr.at_reset[n] ?? 0);
}

/** A general register that points into the stack; `start` is where a loaded program finds it. */
export interface Pointer { n: number; name: string; start: number }

/** The stack pointer, which every machine has, and the frame pointer. */
export function stackPointers({ registers }: WithRegisters): { stack: Pointer; frame: Pointer | null } {
  const { names, pointers: { stack, frame } } = registers.gpr, start = firstRegisters({ registers });
  if (stack === undefined) throw new Error('The general registers have no stack pointer.');
  const at = (n: number) => ({ n, name: names[n], start: start[n] });
  return { stack: at(stack), frame: frame === undefined ? null : at(frame) };
}

/** The region that an address is in: the nearest one that begins at or below it. */
export const regionOf = ({ regions }: Pick<Environment, 'regions'>, address: number): RegionSpec =>
  regions.find((r) => r.first <= address >>> 0) ?? regions[regions.length - 1];

/** An instruction as Learn lists it and the editor explains it. */
export interface RefEntry {
  mn: string;
  syntax: string;
  /** "pseudo", or the letter of its format. */
  format: string;
  group: string;
  does: string;
  note?: string;
}

/** Every instruction that has a description, in the order of the table. */
export function referenceOf({ instructions, formats }: Pick<IsaTable, 'instructions' | 'formats'>): RefEntry[] {
  return instructions.filter((x) => x.does).map((x) => ({
    mn: x.name,
    syntax: `${x.name} ${x.syntax}`.trim(),
    format: x.kind === 'pseudo' ? 'pseudo' : formats[x.format ?? ''].family,
    group: x.group ?? '',
    does: x.does ?? '',
    note: x.note ?? undefined,
  }));
}

/** A line of a program without its comment. */
export const uncommented = (line: string, { comment }: Pick<Language, 'comment'>) => line.split(comment)[0].trim();

/** The instruction or directive on a line, without its label and comment. */
export const statement = (line: string, language: Pick<Language, 'comment' | 'label'>) => uncommented(line, language).replace(language.label, '');
