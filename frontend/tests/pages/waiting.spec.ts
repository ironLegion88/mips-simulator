import { expect, open, test } from './test';

test('a page without the console says what the program waits for and leads there', async ({ page }) => {
  await open(page, '/datapath?example=factorial');
  await page.keyboard.press('F5');
  await expect(page.locator('header [role=status]')).toHaveText('Waiting for an integer in the console');
  await expect(page.getByRole('alert')).toContainText('The program is waiting for an integer, like 5 or -12.');
  await page.getByRole('link', { name: 'Memory' }).first().click();
  await expect(page.getByRole('alert')).toBeVisible();
  await page.getByRole('link', { name: 'Open the console' }).click();
  const input = page.getByRole('textbox', { name: /^The program is waiting for an integer/ });
  await expect(input).toBeFocused();
  await expect(page.getByRole('alert')).toHaveCount(0);
  await input.fill('3');
  await input.press('Enter');
  await expect(page.locator('header [role=status]')).toHaveText(/^Paused/);
});
