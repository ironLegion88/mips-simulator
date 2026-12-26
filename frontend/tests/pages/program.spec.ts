import { expect, open, test } from './test';

test('a program that an example has replaced comes back with Undo', async ({ page }) => {
  await open(page, '/');
  await page.evaluate(() => localStorage.setItem('mips-studio.source.v1', JSON.stringify({ fileName: 'mine.s', source: '.text\nmain:\n  addiu $t0, $zero, 42\n', exampleId: null, breakpoints: [] })));
  await open(page, '/');
  const menu = page.getByLabel('Open an example program'), notice = page.getByRole('main').getByRole('alert');
  await expect(notice).toHaveCount(0);
  await menu.selectOption('bubble');
  await expect(notice).toHaveText(/^Your program mine\.s was replaced\./);
  await expect(page.locator('header [role=status]')).toHaveText(/^Loaded/);
  await page.reload();
  await expect(menu).toHaveValue('bubble');
  await notice.getByRole('button', { name: 'Undo' }).press('Enter');
  await expect(notice).toHaveCount(0);
  await expect(menu.locator('option:checked')).toHaveText('mine.s');
  await expect(page.locator('.view-lines')).toContainText('42');
  await expect(page.locator('#content')).toBeFocused();
});

test('the console says how much of a long output it no longer keeps', async ({ page }) => {
  await open(page, '/');
  const source = '.data\nrow: .asciiz "0123456789abcdefghijklmnopqrstuvwxyz\\n"\n.text\nmain: li $s0, 3000\nloop: la $a0, row\n li $v0, 4\n syscall\n addi $s0, $s0, -1\n bnez $s0, loop\n';
  await page.evaluate((text) => localStorage.setItem('mips-studio.source.v1', JSON.stringify({ fileName: 'long.s', source: text, exampleId: null, breakpoints: [] })), source);
  await open(page, '/');
  await page.keyboard.press('F5');
  await expect(page.locator('header [role=status]')).toHaveText(/^Finished/, { timeout: 30_000 });
  await page.getByRole('tab', { name: /^Console/ }).click();
  const output = page.getByLabel('Program output');
  await expect(output).toHaveText(/^The first [0-9]+,[0-9]{3} characters are no longer kept\./);
  await expect(output).toContainText('0123456789abcdefghijklmnopqrstuvwxyz');
});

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
