import { expect, open, test } from './test';

test('the address box reads hex and says when it cannot read an entry', async ({ page }) => {
  await open(page, '/memory');
  const box = page.getByRole('textbox', { name: 'Go to address' }), shown = page.getByRole('heading', { level: 2, name: /^0x/ });
  const go = async (text: string) => { await box.fill(text); await page.keyboard.press('Enter'); };
  await go('10040000');
  await expect(shown).toHaveText('0x10040000 in heap');
  await go('$sp');
  await expect(page.getByRole('alert').filter({ hasText: '“$sp” is not an address.' })).toBeVisible();
  await expect(box).toHaveAttribute('aria-invalid', 'true');
  await expect(shown).toHaveText('0x10040000 in heap');
  await box.fill('7fffeffc');
  await expect(box).not.toHaveAttribute('aria-invalid');
  await page.keyboard.press('Enter');
  await expect(shown).toHaveText('0x7FFFEFF0 in stack');
});
