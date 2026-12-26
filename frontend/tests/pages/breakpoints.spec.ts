import { expect, open, test } from './test';

test('a breakpoint stays with its line when the program is edited', async ({ page }) => {
  await open(page, '/?example=factorial'); // it has one on line 20
  // With the text, so that a failure tells a lost line from a breakpoint that stayed behind
  const saved = () => page.evaluate(() => {
    const { source, breakpoints } = JSON.parse(localStorage.getItem('mips-studio.source.v1')!) as { source: string; breakpoints: number[] };
    return { breakpoints, start: source.split('\n').slice(0, 3) };
  });
  const edited = { breakpoints: [22], start: ['# a line above', '# and another', '# factorial.s: recursive n! with stack frames'] };
  const marks = page.locator('.monaco-editor .bp-glyph');
  await page.locator('.monaco-editor .view-lines').click();
  await page.keyboard.press('Control+Home');
  await page.keyboard.type('# a line above\n# and another\n');
  await expect.poll(saved).toEqual(edited);
  await expect(marks).toHaveCount(1);

  await page.keyboard.press('Control+z');
  await expect.poll(saved).not.toEqual(edited);
  await page.keyboard.press('Control+y');
  await expect.poll(saved).toEqual(edited);

  await page.keyboard.press('F5');
  await page.getByLabel(/^The program is waiting for/).fill('3');
  await page.keyboard.press('Enter');
  await expect(page.locator('header [role=status]')).toHaveText(/^Paused at line 13/);
  await page.keyboard.press('F5');
  await expect(page.locator('header [role=status]')).toHaveText(/^Paused at line 22/);
});
