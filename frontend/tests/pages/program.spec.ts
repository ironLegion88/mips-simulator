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
