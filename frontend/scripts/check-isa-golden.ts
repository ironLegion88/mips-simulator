/*
 * Checks the client decoder against isa/mips32/golden.json, the words tools/gen_isa.py derives from
 * the instruction table (backend/tests/test_isa_golden.py checks the Python side). From frontend/:
 *
 *   npx tsc -p scripts/tsconfig.isa.json && node .isa-check/scripts/check-isa-golden.js
 */
import { readFileSync } from 'fs';
import { join } from 'path';
import { decode, lookup, operandValues } from '../src/isa/mips32/decode';
import { MIPS32 } from '../src/isa/mips32/table.generated';

interface Case { name: string; word: number; operands: Record<string, number> }

const file = process.argv[2] ?? join(__dirname, '..', '..', '..', 'isa', 'mips32', 'golden.json');
const cases: Case[] = JSON.parse(readFileSync(file, 'utf-8')).cases;
const failures: string[] = [];

for (const c of cases) {
  const at = `${c.name} (0x${c.word.toString(16).padStart(8, '0')})`;
  const index = lookup(c.word);
  if (index === null) { failures.push(`${at}: decodes to nothing`); continue; }
  const spec = MIPS32.instructions[index];
  if (spec.name !== c.name) failures.push(`${at}: decodes to ${spec.name}`);
  const got = operandValues(spec, c.word);
  if (JSON.stringify(got) !== JSON.stringify(c.operands)) failures.push(`${at}: operands ${JSON.stringify(got)}, expected ${JSON.stringify(c.operands)}`);
  const d = decode(c.word);
  if (d.mnemonic !== c.name) failures.push(`${at}: decode() names it ${d.mnemonic}`);
}

// Words one field away from an instruction in the table, which are other instructions it does not have.
const RESERVED: [string, number][] = [
  ['rotr', 0x00294842], ['rotrv', 0x01494846], ['bc1fl', 0x45020002], ['bc1tl', 0x45030002],
  ['bc1t on condition 1', 0x45050002], ['c.eq.s on condition 1', 0x46041132],
];
for (const [name, word] of RESERVED) {
  const d = decode(word);
  if (lookup(word) !== null || !d.text.startsWith('.word')) failures.push(`${name}: decodes to ${d.text}`);
}

if (failures.length) {
  console.error(`${failures.length} of ${cases.length + RESERVED.length} words disagree:\n  ${failures.join('\n  ')}`);
  process.exit(1);
}
console.log(`All ${cases.length} golden words and ${RESERVED.length} reserved words decode as expected.`);
