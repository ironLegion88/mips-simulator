import AxeBuilder from '@axe-core/playwright';
import type { Page } from '@playwright/test';
import { draft, expect, open, test } from './test';

/** The present cycle is 18, and the diagram shows cycles 5 to 23. */
const AT_18 = '/datapath?example=load-use&step=14';

const slider = (page: Page) => page.getByRole('slider', { name: 'Cycle shown' });
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });

/** Waits until the stages, the highlighted column and the slider all show a cycle. */
async function shows(page: Page, cycle: number) {
  await expect(page.getByRole('list', { name: `Pipeline occupancy at cycle ${cycle}`, exact: true })).toBeVisible();
  await expect(page.getByRole('img', { name: /^Multi-cycle pipeline diagram/ }).locator('.sig.on')).toHaveText(String(cycle));
  await expect(slider(page)).toHaveValue(String(cycle));
}

test('the slider shows any cycle of the diagram, and the program stays where it is', async ({ page }) => {
  await open(page, AT_18);
  const next = page.getByRole('heading', { level: 1 }), datapath = page.getByRole('img', { name: /^Single-cycle datapath/ });
  const stage = (n: number) => page.getByRole('list', { name: /^Pipeline occupancy/ }).getByRole('listitem').nth(n);
  const [instruction, figure] = [await next.innerText(), await datapath.getAttribute('aria-label')];
  await shows(page, 18);
  await expect(slider(page)).toHaveAttribute('min', '5');
  await expect(slider(page)).toHaveAttribute('max', '23');
  await expect(page.getByText(/^Load-use hazard/)).toHaveCount(0);

  await slider(page).focus();
  const place = await slider(page).boundingBox();
  await page.keyboard.press('ArrowLeft');
  await shows(page, 17);
  await expect(page.getByText('Forwarding: $t2 goes from the MEM/WB latch straight to ALU input B')).toBeVisible();
  await page.keyboard.press('ArrowLeft');
  await page.keyboard.press('ArrowLeft');
  await shows(page, 15);
  await expect(page.getByText('Load-use hazard: add needs $t2 from lw at 0x00400010; stalls 1 cycle')).toBeVisible();
  await expect(page.getByText('The stages in cycle 15, 3 cycles before now')).toBeVisible();
  await expect(page.getByText(/^The stages, the forwarding and the note about hazards are those of cycle 15\./)).toBeVisible();
  await expect(stage(3)).toContainText('bubble (flush)');
  expect(await slider(page).boundingBox()).toEqual(place); // what comes and goes with a cycle is below the slider

  await page.keyboard.press('Home');
  await shows(page, 5);
  await expect(button(page, 'Previous cycle')).toHaveAttribute('aria-disabled', 'true');
  await expect(page.getByText(/Instructions that have not run yet/)).toHaveCount(0);
  await page.keyboard.press('End');
  await shows(page, 23);
  await expect(stage(0)).toContainText('empty');
  await expect(page.getByText(/Instructions that have not run yet are missing from the stages\.$/)).toBeVisible();

  await expect(page.locator('header [role=status]')).toHaveText(/ · step 14$/);
  await expect(next).toHaveText(instruction);
  await expect(datapath).toHaveAccessibleName(figure!);
});

test('buttons go to the next cycle, the one before and back to now, and keep the focus', async ({ page }) => {
  await open(page, AT_18);
  for (const [name, ...cycles] of [['Next cycle', 19, 20], ['Previous cycle', 19, 18, 17], ['Back to now', 18]] as [string, ...number[]][]) {
    await button(page, name).focus();
    for (const cycle of cycles) {
      await page.keyboard.press('Enter');
      await shows(page, cycle);
      await expect(button(page, name)).toBeFocused();
    }
  }
  await expect(button(page, 'Back to now')).toHaveAttribute('aria-disabled', 'true');
});

test('a step, also backwards, shows the present again', async ({ page }) => {
  await open(page, AT_18);
  await slider(page).focus();
  await page.keyboard.press('Home');
  await shows(page, 5);
  await page.keyboard.press('F10');
  await shows(page, 21);
  await page.keyboard.press('ArrowLeft');
  await shows(page, 20);
  await page.keyboard.press('Shift+F10');
  await shows(page, 18);
});

test('a fast drag ends at the cycle where the slider is let go', async ({ page }) => {
  await open(page, AT_18);
  await slider(page).scrollIntoViewIfNeeded();
  const box = (await slider(page).boundingBox())!, y = box.y + box.height / 2;
  await page.mouse.move(box.x + box.width / 2, y);
  await page.mouse.down();
  await page.mouse.move(box.x + 1, y, { steps: 40 });
  await page.mouse.move(box.x + box.width - 1, y, { steps: 40 });
  await page.mouse.up();
  await shows(page, 23);
});

test('a screen reader hears of a cycle once the slider has come to rest', async ({ page }) => {
  await open(page, AT_18);
  const heard = await page.getByRole('group', { name: 'Cycle of the pipeline diagram' }).getByRole('status').evaluateHandle((el) => {
    const texts: string[] = [];
    new MutationObserver(() => { if (el.textContent) texts.push(el.textContent); }).observe(el, { childList: true, characterData: true, subtree: true });
    return texts;
  });
  await slider(page).focus();
  for (let i = 0; i < 5; i++) await page.keyboard.press('ArrowLeft');
  await expect(slider(page)).toHaveAttribute('aria-valuetext', '13, 5 cycles before now'); // it says this at each key
  await expect.poll(() => heard.jsonValue()).toEqual(['The pipeline shows cycle 13, 5 cycles before now.']);
});

test('there is nothing to choose before the first step or during a run', async ({ page }) => {
  await draft(page, '.text\nmain: addi $t0, $t0, 1\n j main\n');
  await open(page, '/datapath');
  await expect(slider(page)).toHaveCount(0);
  await page.keyboard.press('F5');
  await expect(slider(page)).toHaveAttribute('aria-disabled', 'true');
  await page.keyboard.press('F5');
  await expect(page.locator('header [role=status]')).toHaveText(/^Paused/);
  await expect(slider(page)).not.toHaveAttribute('aria-disabled');
  await slider(page).focus();
  await page.keyboard.press('ArrowLeft');
  await expect(slider(page)).toHaveAttribute('aria-valuetext', /, 1 cycle before now$/);
});

for (const theme of ['light', 'dark']) {
  test(`the slider can be used on a phone, and axe finds nothing beside it, ${theme}`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await open(page, `${AT_18}&theme=${theme}`);
    await slider(page).focus();
    for (let i = 0; i < 3; i++) await page.keyboard.press('ArrowLeft');
    await shows(page, 15);
    for (const control of [slider(page), ...['Previous cycle', 'Next cycle', 'Back to now'].map((name) => button(page, name))]) {
      const { x, width, height } = (await control.boundingBox())!;
      expect(Math.min(width, height)).toBeGreaterThanOrEqual(24);
      expect(x + width).toBeLessThanOrEqual(390);
    }
    const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
    expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([]);
  });
}
