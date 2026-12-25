import { MIPS32 } from '@/isa/mips32/table.generated';

export interface RefEntry {
  mn: string;
  syntax: string;
  format: 'R' | 'I' | 'J' | 'FR' | 'FI' | 'pseudo';
  group: 'Arithmetic' | 'Logic & shifts' | 'Compare' | 'Memory' | 'Branch & jump' | 'Multiply & divide' | 'Floating point' | 'System' | 'Pseudo';
  does: string;
  note?: string;
}

/** The Learn page's instruction reference: every table entry with a `does` line, in table order. */
export const REFERENCE: RefEntry[] = MIPS32.instructions.filter((x) => x.does).map((x) => ({
  mn: x.name,
  syntax: `${x.name} ${x.syntax}`.trim(),
  format: x.kind === 'pseudo' ? 'pseudo' : (MIPS32.formats[x.format ?? ''].family as RefEntry['format']),
  group: x.group as RefEntry['group'],
  does: x.does ?? '',
  note: x.note ?? undefined,
}));

export const REF_BY_MN = new Map(REFERENCE.map((r) => [r.mn, r]));

export const SYSCALLS: { code: number; name: string; args: string; result: string }[] = [
  { code: 1, name: 'print_int', args: '$a0 = integer', result: '' },
  { code: 2, name: 'print_float', args: '$f12 = float', result: '' },
  { code: 3, name: 'print_double', args: '$f12 = double', result: '' },
  { code: 4, name: 'print_string', args: '$a0 = address of a null-terminated string', result: '' },
  { code: 5, name: 'read_int', args: '', result: '$v0 = integer read' },
  { code: 6, name: 'read_float', args: '', result: '$f0 = float read' },
  { code: 7, name: 'read_double', args: '', result: '$f0 = double read' },
  { code: 8, name: 'read_string', args: '$a0 = buffer, $a1 = length', result: 'up to length − 1 characters, then a newline if there is room, then a NUL' },
  { code: 9, name: 'sbrk', args: '$a0 = bytes', result: '$v0 = address of new heap memory' },
  { code: 10, name: 'exit', args: '', result: '' },
  { code: 11, name: 'print_char', args: '$a0 = character', result: '' },
  { code: 12, name: 'read_char', args: '', result: '$v0 = character read' },
  { code: 13, name: 'open', args: '$a0 = file name, $a1 = 0 read, 1 write, 9 append', result: '$v0 = file descriptor, or -1' },
  { code: 14, name: 'read', args: '$a0 = fd, $a1 = buffer, $a2 = length', result: '$v0 = bytes read, 0 at the end, or -1' },
  { code: 15, name: 'write', args: '$a0 = fd, $a1 = buffer, $a2 = length', result: '$v0 = bytes written, or -1' },
  { code: 16, name: 'close', args: '$a0 = fd', result: '' },
  { code: 17, name: 'exit2', args: '$a0 = exit code', result: '' },
];
