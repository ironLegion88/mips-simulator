import { expect, open, test } from './test';

test('Convert starts with the program of the editor, also when it is opened first', async ({ page }) => {
  await open(page, '/');
  await page.evaluate(() => localStorage.setItem('mips-studio.source.v1', JSON.stringify({ fileName: 'mine.s', source: '.text\nmain:\n  addiu $t0, $zero, 42\n', exampleId: null, breakpoints: [] })));
  await open(page, '/convert');
  const text = page.getByRole('textbox', { name: 'Assembly source' });
  await expect(text).toHaveValue(/\$zero, 42/);
  await expect(page.getByRole('radio', { name: /^Read the bits of/ })).toHaveCount(1);
  await text.fill('nop');
  await page.getByRole('button', { name: 'Use mine.s' }).click();
  await expect(text).toHaveValue(/\$zero, 42/);
});

test('Convert gives the targets of branches in the listing a label', async ({ page }) => {
  await open(page, '/convert');
  await page.getByRole('radio', { name: 'Disassemble' }).check();
  await page.getByLabel('Hex words').fill('0x11000001\n0x08100000\n0x15000001\n0x0C140000');
  const listing = page.getByRole('region', { name: 'Disassembly' });
  await expect(listing.getByRole('radio', { name: /^Read the bits of/ })).toHaveCount(4);
  await expect(listing.getByRole('cell')).toContainText([
    '0x00400000', 'L_00400000: beq $t0, $zero, L_00400008', '0x11000001',
    '0x00400004', 'j L_00400000', '0x08100000',
    '0x00400008', 'L_00400008: bne $t0, $zero, L_00400010', '0x15000001', // the end of the listing
    '0x0040000C', 'jal 0x00500000', '0x0C140000',
  ]);
});
