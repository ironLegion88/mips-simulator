import { expect, open, test } from './test';

test('the errors of Convert lead to their lines', async ({ page }) => {
  await open(page, '/convert');
  const text = page.getByRole('textbox', { name: 'Assembly source' });
  const line = (i: number) => (i % 5 ? ` li $t0, ${i}` : ` oops${i} $t0, a long comment follows # ${'so that it does not fit '.repeat(8)}`);
  await text.fill(Array.from({ length: 60 }, (_, i) => line(i + 1)).join('\n'));
  const errors = page.getByRole('region', { name: 'Assembly errors' });
  await expect(errors).toContainText('12 assembly errors');
  await expect(errors.getByRole('listitem')).toHaveCount(12);
  await errors.getByRole('button', { name: 'line 55' }).click();
  await expect(text).toBeFocused();
  const chosen = await text.evaluate((el: HTMLTextAreaElement) => ({
    text: el.value.slice(el.selectionStart, el.selectionEnd), top: 16 + 54 * 24 - el.scrollTop, height: el.clientHeight, wraps: el.scrollHeight > 60 * 24 + 32,
  }));
  expect(chosen.text).toBe(line(55));
  expect(chosen.wraps).toBe(false);
  expect(chosen.top).toBeGreaterThanOrEqual(0);
  expect(chosen.top).toBeLessThan(chosen.height);
});
