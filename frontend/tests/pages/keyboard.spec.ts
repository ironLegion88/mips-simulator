import { expect, open, PAGES, test } from './test';

const FACTORIAL = '?example=factorial&step=22&input=3';

test('every page has a title and one main heading of its own', async ({ page }) => {
  const titles = new Set<string>();
  for (const path of Object.keys(PAGES)) {
    await page.goto(path);
    await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
    titles.add(await page.title());
  }
  expect([...titles]).toEqual(['Opcodile, a MIPS32 simulator', 'Datapath · Opcodile', 'Memory · Opcodile', 'Run profile · Opcodile', 'Convert · Opcodile', 'Learn · Opcodile']);
});

test('the first Tab offers to skip the navigation', async ({ page }) => {
  await open(page, '/learn');
  await page.keyboard.press('Tab');
  const skip = page.getByRole('link', { name: 'Skip to the content' });
  await expect(skip).toBeFocused();
  await expect(skip).toBeInViewport();
  await page.keyboard.press('Enter');
  const content = page.getByRole('main').locator('#content');
  await expect(content).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(content.locator(':focus')).toHaveCount(1);
});

test('the keyboard scrolls a page after the skip link and after a click in its text', async ({ page }) => {
  await open(page, '/learn');
  const content = page.locator('#content'), top = () => content.evaluate((el) => el.scrollTop);
  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter');
  await page.keyboard.press('PageDown');
  await expect.poll(top).toBeGreaterThan(200);
  await page.keyboard.press('Home');
  await expect.poll(top).toBe(0);
  await page.getByRole('link', { name: 'Learn' }).focus();
  await page.getByText('Every example opens in Code').click();
  await page.keyboard.press('PageDown');
  await expect.poll(top).toBeGreaterThan(200);
});

test('the arrow keys change the inspector tab', async ({ page }) => {
  await open(page, '/');
  const tab = (name: string) => page.getByRole('tab', { name });
  await tab('Registers').focus();
  await page.keyboard.press('ArrowRight');
  await expect(tab('Stack')).toBeFocused();
  await expect(tab('Stack')).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('tabpanel', { name: 'Stack' })).toBeVisible();
  await page.keyboard.press('End');
  await expect(tab('CP0')).toBeFocused();
  await page.keyboard.press('ArrowRight');
  await expect(tab('Registers')).toBeFocused();
  await page.keyboard.press('ArrowLeft');
  await expect(tab('CP0')).toBeFocused();
  await page.keyboard.press('Alt+ArrowLeft'); // the browser's own
  await expect(tab('CP0')).toHaveAttribute('aria-selected', 'true');
  await page.keyboard.press('Home');
  await page.keyboard.press('Tab'); // one stop for all tabs
  await expect(page.getByRole('tabpanel', { name: 'Registers' })).toBeFocused();
});

test('the arrow keys go past the console while a program waits for input', async ({ page }) => {
  await open(page, '/?example=factorial&step=6');
  await expect(page.locator('header [role=status]')).toHaveText(/^Waiting/);
  const input = page.getByLabel(/^The program is waiting for/);
  await expect(input).toBeFocused();
  await page.getByRole('tab', { name: 'Console' }).focus();
  await page.keyboard.press('ArrowLeft');
  await page.keyboard.press('ArrowRight');
  await expect(input).toBeVisible();
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('tab', { name: 'FPU' })).toBeFocused();
  await page.getByRole('tab', { name: 'Console' }).click();
  await expect(input).toBeFocused();
});

test('the run controls and the console keep the focus after each use', async ({ page }) => {
  await open(page, `/${FACTORIAL}`);
  const status = page.locator('header [role=status]');
  const press = async (name: string, ...steps: number[]) => {
    const button = page.getByRole('button', { name, exact: true });
    await button.focus();
    for (const n of steps) {
      await page.keyboard.press('Enter');
      await expect(status).toHaveText(new RegExp(` · step ${n}$`));
      await expect(button).toBeFocused();
      await expect(button).toBeEnabled();
    }
  };
  await press('Step', 23, 24);
  await press('Step back', 23, 22);
  await open(page, '/?example=factorial&step=6');
  const input = page.getByLabel(/^The program is waiting for/);
  await expect(input).toBeFocused();
  await page.keyboard.type('3');
  await page.keyboard.press('Enter');
  await expect(status).toHaveText(/^Paused/);
  const closed = page.getByLabel(/^Input opens when/);
  await expect(closed).toBeFocused();
  await expect(closed).toBeDisabled();
  await page.keyboard.type('4');
  await expect(closed).toHaveValue('');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Send' })).not.toBeFocused(); // closed controls are no stop
});

test('dismissing a notice puts the focus on the page', async ({ page }) => {
  await open(page, '/?example=load-use&step=60');
  await page.keyboard.press('F10'); // the program has ended, says the notice
  const dismiss = page.getByRole('button', { name: 'Dismiss' });
  await dismiss.focus();
  await page.keyboard.press('Enter');
  await expect(dismiss).toHaveCount(0);
  await expect(page.locator('#content')).toBeFocused();
});

test('F5 and F10 with Ctrl, Alt or the Windows key are left to the browser', async ({ page }) => {
  await open(page, `/${FACTORIAL}`);
  const taken = (key: string, more: Record<string, boolean>) => page.evaluate(({ key, more }) =>
    !document.body.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true, ...more })), { key, more });
  for (const key of ['F5', 'F10']) for (const more of ['ctrlKey', 'altKey', 'metaKey']) expect(await taken(key, { [more]: true }), `${more} ${key}`).toBe(false);
  await expect(page.locator('header [role=status]')).toHaveText(/ · step 22$/);
  expect(await taken('F10', {})).toBe(true);
  await expect(page.locator('header [role=status]')).toHaveText(/ · step 23$/);
});

test('a choice is one stop, and the arrow keys change it', async ({ page }) => {
  await open(page, `/${FACTORIAL}`);
  const row = page.getByRole('row').filter({ hasText: '$sp' });
  await expect(row).toContainText('0x7FFFEF');
  await page.getByRole('tabpanel').focus();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('radio', { name: 'Hex' })).toBeFocused();
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('radio', { name: 'Signed', exact: true })).toBeChecked();
  await expect(row).toContainText('21474');
  await page.keyboard.press('Shift+Tab');
  await expect(page.getByRole('tabpanel')).toBeFocused();

  await open(page, `/memory${FACTORIAL}`);
  const caches = page.getByRole('radiogroup', { name: 'Cache' });
  await caches.getByRole('radio', { name: 'L1 data' }).focus();
  await page.keyboard.press('ArrowRight');
  await expect(caches.getByRole('radio', { name: 'L1 instruction' })).toBeChecked();
  await expect(page.getByLabel('Write policy')).toHaveCount(0);
});

test('the words of Convert are one choice', async ({ page }) => {
  await open(page, '/convert');
  const words = page.getByRole('radio', { name: /^Read the bits of/ }), bits = page.getByRole('region', { name: 'Bit fields of the selected word' });
  await words.first().focus();
  await expect(bits).toContainText('addiu $v0, $zero, 4');
  await page.keyboard.press('ArrowDown');
  await expect(words.nth(1)).toBeFocused();
  await expect(bits).toContainText('lui $at, 0x1001');
  await page.keyboard.press('Shift+Tab');
  await expect(page.getByRole('button', { name: '.bin' })).toBeFocused();
  await page.getByRole('row').nth(4).click();
  await expect(words.nth(3)).toBeChecked();

  // The heading stays on top of the words that scroll under it
  await words.last().focus();
  const heading = page.getByRole('columnheader', { name: 'Address' });
  expect(await heading.evaluate((el) => {
    const box = el.getBoundingClientRect(), above = el.closest('table')!.parentElement!.scrollTop;
    return above > 100 && el.contains(document.elementFromPoint(box.left + 30, box.top + box.height / 2));
  })).toBe(true);
});

test('the pipeline diagram shows the current cycle and scrolls with the arrow keys', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 844 });
  await open(page, `/datapath${FACTORIAL}`);
  const diagram = page.getByRole('region', { name: /^Pipeline diagram/ });
  // In view, and not in the part that fades out at an edge where the figure goes on
  const inView = () => diagram.evaluate((el) => {
    const column = el.querySelector('.sig.on')!.getBoundingClientRect(), box = el.getBoundingClientRect(), fade = box.width / 10;
    const rest = el.scrollWidth - el.clientWidth - el.scrollLeft;
    return column.left >= box.left + (el.scrollLeft > 4 ? fade : 0) && column.right <= box.right - (rest > 4 ? fade : 0);
  });
  expect(await inView()).toBe(true);
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, `/datapath${FACTORIAL}`);
  expect(await inView()).toBe(true);
  const before = await diagram.evaluate((el) => el.scrollLeft);
  await page.keyboard.press('Tab');
  await diagram.focus();
  await expect(diagram.locator('..')).toHaveCSS('outline-style', 'solid'); // around the mask, which would hide it
  await page.keyboard.press('ArrowLeft');
  await expect.poll(() => diagram.evaluate((el) => el.scrollLeft)).toBeLessThan(before);
  await page.keyboard.press('Home');
  await page.keyboard.press('F10');
  await expect(page.locator('header [role=status]')).toHaveText(/step 23$/);
  await expect.poll(inView).toBe(true);
});

test('Tab can leave the editor', async ({ page }) => {
  await open(page, '/');
  const editor = page.locator('.monaco-editor');
  await editor.locator('.view-lines').click();
  await expect(editor.locator(':focus')).toHaveCount(1);
  await page.keyboard.press('Control+M');
  await page.keyboard.press('Tab');
  await expect(editor.locator(':focus')).toHaveCount(0);
  await page.keyboard.press('Shift+Tab');
  await page.keyboard.press('Control+M');
});
