import { draft, expect, open, test } from './test';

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

test('the words around $gp are shown, and an address past the program says where it ends', async ({ page }) => {
  await draft(page, '.text\nmain: li $t1, 0x1234\n sw $t1, 0($gp)\n');
  await open(page, '/memory');
  await page.keyboard.press('F5');
  await expect(page.locator('header [role=status]')).toHaveText(/^Finished/);
  const address = page.getByLabel('Go to address'), heading = page.getByRole('heading', { level: 2, name: / in / });
  await address.fill('10008000');
  await address.press('Enter');
  await expect(heading).toHaveText('0x10008000 in .data');
  await expect(page.locator('main').getByText('00001234', { exact: true })).toBeVisible();
  await address.fill('00500000');
  await address.press('Enter');
  await expect(heading).toHaveText('0x00500000 in .text');
  await expect(page.getByText('There are no instructions here: the last one of this program is at 0x00400004.')).toBeVisible();
});
