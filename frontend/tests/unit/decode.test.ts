import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { decode, formatName, lookup, operandValues, rtl } from '@/isa/mips32/decode';
import { MIPS32 } from '@/isa/mips32/table.generated';

interface Golden { name: string; word: number; operands: Record<string, number> }

/** One word per instruction, written by tools/gen_isa.py. The Python side has the same test (backend/tests/test_isa_golden.py). */
const golden: Golden[] = JSON.parse(readFileSync(new URL('../../../isa/mips32/golden.json', import.meta.url), 'utf8')).cases;

describe('decoding', () => {
  it('has a golden word for every instruction that has an encoding', () => {
    const encoded = MIPS32.instructions.filter((e) => e.base !== null).map((e) => e.name);
    expect(new Set(golden.map((c) => c.name))).toEqual(new Set(encoded));
  });

  it.each(golden)('reads $name from its golden word', ({ name, word, operands }) => {
    const index = lookup(word);
    expect(index).not.toBeNull();
    const spec = MIPS32.instructions[index!];
    expect(spec.name).toBe(name);
    expect(operandValues(spec, word)).toEqual(operands);
    expect(decode(word).mnemonic).toBe(name);
  });

  // One field away from an instruction in the table: other instructions, which it does not have
  it.each([
    ['rotr', 0x00294842], ['rotrv', 0x01494846], ['bc1fl', 0x45020002], ['bc1tl', 0x45030002],
    ['bc1t on condition 1', 0x45050002], ['c.eq.s on condition 1', 0x46041132],
  ])('does not take %s for an instruction it knows', (_, word) => {
    expect(lookup(word)).toBeNull();
    expect(decode(word).text).toMatch(/^\.word/);
  });

  it('gives the fields of every word the 32 bits it has', () => {
    for (const { name, word } of golden) {
      const { fields } = decode(word);
      expect(fields.reduce((n, f) => n + f.bits, 0), name).toBe(32);
      expect(fields.reduce((w, f) => w * 2 ** f.bits + f.value, 0), name).toBe(word);
    }
  });

  // Coprocessor words split unlike the textbook's R and I formats, and name registers of their own
  it.each([
    ['mfc0 $t0, $12', 0x40086000, 'Coprocessor 0 format', 'opcode=COP0 rs=mfc0 rt=$t0 rd=Status ($12) 0=unused sel=0'],
    ['eret', 0x42000018, 'Coprocessor 0 format', 'opcode=COP0 CO=1: funct picks the operation 0=unused funct=eret'],
    ['mtc1 $t2, $f10', 0x448a5000, 'Coprocessor 1 format', 'opcode=COP1 fmt=mtc1 rt=$t2 fs=$f10 0=unused'],
    ['bc1t +3', 0x45010003, 'Coprocessor 1 format', 'opcode=COP1 fmt=BC, branch cc=flag 0 nd=0: not a "likely" branch tf=1: if the flag is set immediate=3 words from PC+4'],
    ['lwc1 $f4, 8($t0)', 0xc5040008, 'Coprocessor 1 format', 'opcode=lwc1 rs=$t0 ft=$f4 immediate=offset 8'],
    ['add.s $f0, $f2, $f4', 0x46041000, 'Coprocessor 1 format', 'opcode=COP1 fmt=single ft=$f4 fs=$f2 fd=$f0 funct=add'],
    ['add $t2, $t0, $t1', 0x01095020, 'R-format', 'opcode=SPECIAL rs=$t0 rt=$t1 rd=$t2 shamt=0 funct=add'],
    ['break 3', 0x000000cd, 'R-format', 'opcode=SPECIAL code=3 funct=break'],
    ['break', 0x0000000d, 'R-format', 'opcode=SPECIAL code=0 funct=break'],
    ['bltz $t0, +1', 0x05000001, 'I-format', 'opcode=bltz rs=$t0 rt=condition immediate=1 word from PC+4'],
  ])('names the fields of %s', (text, word, format, fields) => {
    const d = decode(word);
    expect(d.text).toBe(text);
    expect(formatName(d)).toBe(format);
    expect(d.fields.map((x) => `${x.name}=${x.note}`).join(' ')).toBe(fields);
  });
});

describe('text', () => {
  it.each([
    [0x23bdfff8, 'addi $sp, $sp, -8', '$sp ← $sp + -8'],
    [0xafbf0004, 'sw $ra, 4($sp)', null],
    [0x3c011001, 'lui $at, 0x1001', null],
    [0x11000003, 'beq $t0, $zero, +3', null],
    [0x0c100009, 'jal 0x00400024', null],
    [0x0000000c, 'syscall', null],
    [0x46041000, 'add.s $f0, $f2, $f4', null],
  ])('writes %i as %s', (word, text, effect) => {
    expect(decode(word).text).toBe(text);
    if (effect) expect(rtl(decode(word))).toBe(effect);
  });

  it('says what every instruction does', () => {
    for (const { name, word } of golden) expect(rtl(decode(word)), name).not.toMatch(/[{}]|undefined/);
  });
});
