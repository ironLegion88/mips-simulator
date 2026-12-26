import AxeBuilder from '@axe-core/playwright';
import type { Page } from '@playwright/test';
import { draft, expect, open, PAGES, scroll, test } from './test';

/** Desktop, tablet and phone. */
const WIDTHS = [1440, 820, 390];
const FACTORIAL = '?example=factorial&step=22&input=3';

/** What axe finds against WCAG 2.2 A and AA, one line for each element. */
async function violations(page: Page, where: string) {
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  return violations.flatMap((v) => v.nodes.map((n) => `${where}: ${v.id}: ${n.target.join(' ')}: ${n.any[0]?.message ?? v.help}`));
}

/** Changes the width of the window and waits until the page has followed: it measures what became too wide, and draws again. */
async function resize(page: Page, width: number) {
  await page.setViewportSize({ width, height: 900 });
  await page.evaluate(() => new Promise<void>((done) => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(done)))));
}

for (const theme of ['light', 'dark']) {
  for (const path of Object.keys(PAGES)) {
    test(`axe finds nothing on ${path}, ${theme}`, async ({ page }) => {
      const found: string[] = [];
      for (const program of ['', FACTORIAL]) {
        await open(page, `${path}${program}${program ? '&' : '?'}theme=${theme}`);
        for (const width of WIDTHS) {
          await resize(page, width);
          found.push(...await violations(page, `${program ? 'at step 22' : 'at the start'}, ${width}px`));
        }
      }
      expect(found).toEqual([]);
    });
  }
}

for (const theme of ['light', 'dark']) {
  test(`axe finds nothing in the other views of the code page and of Convert, ${theme}`, async ({ page }) => {
    const found: string[] = [];
    await open(page, `/${FACTORIAL}&theme=${theme}`);
    for (const tab of ['Stack', 'Data', 'Console', 'FPU', 'CP0']) {
      await page.getByRole('tab', { name: tab }).click();
      found.push(...await violations(page, tab));
    }
    await open(page, `/?example=factorial&step=6&theme=${theme}`);
    await page.getByLabel(/^The program is waiting for/).fill('three');
    await page.keyboard.press('Enter');
    await expect(page.getByRole('alert').filter({ hasText: 'integer' })).toBeVisible();
    found.push(...await violations(page, 'refused input'));

    await page.locator('.monaco-editor .view-lines').click();
    await page.keyboard.type('nonsense ');
    await expect(page.getByRole('region', { name: 'Assembly errors' })).toBeVisible();
    found.push(...await violations(page, 'assembly errors'));

    await page.getByRole('link', { name: 'Convert' }).click();
    await page.getByRole('radio', { name: 'Disassemble' }).check();
    await page.getByRole('textbox').fill('0x24020004\n0x0000000c\nnot a word');
    await expect(page.getByRole('radio', { name: /^Read the bits of/ }).first()).toBeVisible();
    found.push(...await violations(page, 'Convert, words to assembly'));
    expect(found).toEqual([]);
  });
}

for (const theme of ['light', 'dark']) {
  test(`axe finds nothing in the editor's box to find and replace, ${theme}`, async ({ page }) => {
    await draft(page, '.text\nzero: move $t0, $zero # zero\n');
    await open(page, `/?theme=${theme}`);
    await page.locator('.monaco-editor .view-lines').click();
    await page.keyboard.press('Control+H');
    await page.locator('.find-widget .find-part textarea').fill('zero');
    await expect(page.locator('.monaco-editor :is(.findMatchInline, .currentFindMatchInline)')).toHaveCount(3); // a label, a register, a comment
    const found: string[] = [];
    for (const width of [1440, 360]) {
      await resize(page, width);
      found.push(...await violations(page, `${width}px`));
    }
    expect(found).toEqual([]);
  });
}

test('the hints in empty text boxes are as dark as the quietest text', async ({ page }) => {
  for (const [path, box] of [['/learn', 'mnemonic or what it does'], ['/memory', '0x10010000']]) {
    for (const theme of ['light', 'dark']) {
      await page.goto(`${path}?theme=${theme}`);
      const [hint, quiet] = await page.getByPlaceholder(box).evaluate((el) => {
        const probe = document.body.appendChild(Object.assign(document.createElement('i'), { style: 'color: var(--ink-3)' }));
        const colours = [getComputedStyle(el, '::placeholder').color, getComputedStyle(probe).color];
        probe.remove();
        return colours;
      });
      expect(hint, `${path}, ${theme}`).toBe(quiet);
    }
  }
});

test('long output and long lists of errors can be read with the keyboard', async ({ page }) => {
  await draft(page, `.data
row: .asciiz "a line of output\\n"
.text
main: li $s0, 80
loop: la $a0, row
 li $v0, 4
 syscall
 addi $s0, $s0, -1
 bnez $s0, loop
`);
  await open(page, '/');
  await page.keyboard.press('F5');
  await expect(page.locator('header [role=status]')).toHaveText(/^Finished/);
  await page.getByRole('tab', { name: 'Console' }).click();
  const output = page.getByRole('log', { name: 'Program output' });
  const found = await violations(page, 'long output');
  await output.focus();
  expect(await scroll(output, 'Home')).toBe(0);
  expect(await scroll(output, 'End')).toBeGreaterThan(500);

  await draft(page, '.text\n' + Array.from({ length: 12 }, (_, i) => `nonsense${i} $t0, $t1\n`).join(''));
  await open(page, '/');
  await page.keyboard.press('F10');
  const errors = page.getByRole('region', { name: 'Assembly errors' });
  await expect(errors.getByRole('listitem')).toHaveCount(12);
  found.push(...await violations(page, 'many errors'));
  await errors.focus();
  await page.keyboard.press('End');
  await expect(errors.getByRole('listitem').last()).toBeInViewport();
  expect(found).toEqual([]);
});
