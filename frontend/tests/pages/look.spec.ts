import type { Page } from '@playwright/test';
import { expect, open, PAGES, test } from './test';

// Each system draws text a little differently, and the reference pictures come from CI's
test.skip(process.platform !== 'linux', 'the reference pictures were taken on Linux');

/** Puts the editor at its first line, as how far it scrolled depends on when its font came, and hides its scroll bars, which fade out in their own time. */
async function steady(page: Page) {
  await page.addStyleTag({ content: '.monaco-editor .scrollbar { visibility: hidden !important }' });
  // Not hover(), which may scroll the page, or the editor sideways, to reach its target
  const editor = (await page.locator('[aria-label=Editor]').boundingBox())!;
  await page.mouse.move(editor.x + editor.width / 2, editor.y + editor.height / 2);
  await expect(async () => {
    await page.mouse.wheel(0, -5000);
    await expect(page.locator('.monaco-editor .lines-content')).toHaveCSS('top', '0px', { timeout: 500 });
  }).toPass();
  await page.mouse.move(0, 0);
}

for (const [path, name] of Object.entries(PAGES)) {
  for (const { screen, width, theme } of [{ screen: 'desktop', width: 1440, theme: 'light' }, { screen: 'phone', width: 390, theme: 'dark' }]) {
    test(`${name} looks as before on a ${screen}`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await open(page, `${path}?example=factorial&step=22&input=3&theme=${theme}`);
      if (path === '/') await expect(page.locator('.monaco-editor .pc-line, .monaco-editor .pc-text').first()).toBeVisible();
      // On a phone the editor is as high as 60% of the screen, so it would grow with the picture
      await page.addStyleTag({ content: '[aria-label=Editor] { min-height: 540px !important }' });
      // The whole page, up to a point: Learn is long, and its tables say what the instruction table says
      const height = await page.locator('#content').evaluate((el) => window.innerHeight + el.scrollHeight - el.clientHeight);
      await page.setViewportSize({ width, height: path === '/learn' ? 900 : Math.min(height, 3200) });
      await page.evaluate(() => document.fonts.ready);
      if (path === '/') await steady(page);
      await expect(page).toHaveScreenshot(`${name.toLowerCase()}-${screen}.png`);
    });
  }
}
