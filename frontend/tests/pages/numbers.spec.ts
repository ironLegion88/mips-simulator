import { expect, open, test } from './test';

test('the Stack tab counts the bytes that were pushed', async ({ page }) => {
  await open(page, '/?example=factorial');
  await page.keyboard.press('F10');
  await page.getByRole('tab', { name: 'Stack' }).click();
  const summary = page.getByRole('tabpanel').getByText(/bytes in use/);
  await expect(summary).toContainText('$sp = 0x7FFFEFFC · 0 bytes in use');
  await open(page, '/?example=factorial&step=26&input=3');
  await page.getByRole('tab', { name: 'Stack' }).click();
  await expect(summary).toContainText('$sp = 0x7FFFEFE4 · 24 bytes in use');
});

test('the hot spots of Profile agree with where the cycles went', async ({ page }) => {
  await open(page, '/profile?example=factorial&step=22&input=3');
  const table = (caption: RegExp) => page.locator('section, div').filter({ has: page.getByText(caption) }).last().getByRole('table');
  const cells = async (caption: RegExp, column: number) => (await table(caption).locator(`tbody tr td:nth-child(${column})`).allInnerTexts()).map(Number);
  const [, stalls, flushes] = await cells(/^Table 1\./, 2);
  const sum = (ns: number[]) => ns.reduce((a, b) => a + b, 0);
  expect(sum(await cells(/^Table 6\./, 5))).toBe(stalls + flushes); // all lines that ran are in the table
  await page.setViewportSize({ width: 390, height: 844 });
  const lost = page.getByRole('columnheader', { name: 'Lost' });
  await lost.evaluate((el) => document.querySelector('#content')!.scrollTo({ top: el.getBoundingClientRect().top }));
  await expect(lost).toBeInViewport({ ratio: 1 }); // without scrolling sideways
});
