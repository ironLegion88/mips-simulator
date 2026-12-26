import { expect, open, test } from './test';

test('a breakpoint stays with its line when the program is edited', async ({ page }) => {
  await open(page, '/?example=factorial'); // it has one on line 20
  const saved = () => page.evaluate(() => JSON.parse(localStorage.getItem('mips-studio.source.v1')!).breakpoints);
  const marks = page.locator('.monaco-editor .bp-glyph');
  await page.locator('.monaco-editor .view-lines').click();
  await page.keyboard.press('Control+Home');
  await page.keyboard.type('# a line above\n# and another\n');
  await expect.poll(saved).toEqual([22]);
  await expect(marks).toHaveCount(1);

  await page.keyboard.press('Control+z');
  await expect.poll(saved).not.toEqual([22]);
  await page.keyboard.press('Control+y');
  await expect.poll(saved).toEqual([22]);

  await page.keyboard.press('F5');
  await page.getByLabel(/^The program is waiting for/).fill('3');
  await page.keyboard.press('Enter');
  await expect(page.locator('header [role=status]')).toHaveText(/^Paused at line 13/);
  await page.keyboard.press('F5');
  await expect(page.locator('header [role=status]')).toHaveText(/^Paused at line 22/);
});
