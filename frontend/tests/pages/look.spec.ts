import { expect, open, PAGES, test } from './test';

// Each system draws text a little differently, and the reference pictures come from CI's
test.skip(process.platform !== 'linux', 'the reference pictures were taken on Linux');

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
      await page.setViewportSize({ width, height: path === '/learn' ? 900 : Math.min(height, 2600) });
      await page.evaluate(() => document.fonts.ready);
      await expect(page).toHaveScreenshot(`${name.toLowerCase()}-${screen}.png`);
    });
  }
}
