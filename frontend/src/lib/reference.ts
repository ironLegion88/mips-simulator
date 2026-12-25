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

/** Where the simulator behaves differently from MARS 4.5 on purpose; README.md has the same list. */
export const MARS_DIFFERENCES: { when: string; here: string; mars: string; why: string }[] = [
  {
    when: 'You type something the program cannot read, such as 12abc for an integer',
    here: 'The console says what is wrong and asks again.',
    mars: 'The program stops with a runtime exception.',
    why: 'A typing slip should not cost you the run. No instruction executes until the input is accepted.',
  },
  {
    when: 'cvt.w.s and cvt.w.d turn a fraction into an integer',
    here: 'They round to the nearest integer, and a half goes to the even one: 2.5 gives 2, 3.5 gives 4. NaN and values that do not fit give 2147483647.',
    mars: 'They cut the fraction off: 3.5 gives 3. NaN gives 0, and a value that does not fit gives the nearest integer that does.',
    why: 'MIPS32 processors start in round-to-nearest mode, and cvt.w follows the mode.',
  },
  {
    when: 'A program reads Count, Coprocessor 0 register $9',
    here: 'It goes up by 1 for each instruction executed.',
    mars: 'There is no Count, and mfc0 reads 0.',
    why: 'MIPS32 has the register, and it lets a program measure itself: read it before and after a loop and subtract.',
  },
];
