import { draft, expect, open, test } from './test';

test('every row of the pipeline diagram keeps its name and shows its stages', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, '/datapath?example=bubble&step=60');
  const forwarding = page.getByLabel('Forwarding');
  await forwarding.click(); // more stalls, so more cycles
  await expect(forwarding).not.toBeChecked();
  const names = page.getByRole('list', { name: 'Instructions in the pipeline diagram' }).getByRole('listitem');
  await expect(names).toHaveCount(12);
  await expect(page.getByRole('img', { name: /^Multi-cycle pipeline diagram/ }).getByText('IM', { exact: true })).toHaveCount(12);
  const diagram = page.getByRole('region', { name: /^Pipeline diagram/ });
  await expect.poll(() => diagram.evaluate((el) => el.scrollLeft)).toBeGreaterThan(200);
  await names.first().scrollIntoViewIfNeeded();
  await expect(names.first()).toBeInViewport({ ratio: 1 });
});

test('the instruction that stopped the program stays on the page, and the end says how to go on', async ({ page }) => {
  await draft(page, '.text\nmain: li $t0, 6\n lw $t1, 0($t0)\n');
  await open(page, '/datapath');
  const heading = page.getByRole('heading', { level: 1 }), figure = page.getByRole('img', { name: /^Single-cycle datapath/ });
  await page.keyboard.press('F5');
  await expect(heading).toHaveText('Stopped at: lw $t1, 0($t0)');
  await expect(page.getByText(/^Runtime exception at 0x00400004/).last()).toBeVisible();
  await expect(figure).toHaveAccessibleName(/^Single-cycle datapath for lw \$t1, 0\(\$t0\)/);
  await open(page, '/datapath?example=load-use&step=60');
  await expect(heading).toHaveText('Finished');
  await expect(page.getByText('Step back to see its instructions here again.')).toBeVisible();
});
