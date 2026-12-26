/*
 * What the pages read out of a module's data. Nothing here belongs to one instruction set.
 */
import type { IsaTable } from './table';
import type { IsaModule, Language } from './types';

/** What the notes of the pipeline call a register, from the timing model's number for it. */
export function registerName({ registers }: Pick<IsaModule, 'registers'>, id: number): string {
  for (const { timing_base, names, captions } of Object.values(registers)) {
    const n = timing_base === null ? -1 : id - timing_base;
    if (n in names) return captions[n] ?? names[n];
  }
  return `register ${id}`;
}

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
