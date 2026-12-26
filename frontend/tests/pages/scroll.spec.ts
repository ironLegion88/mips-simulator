import { expect, open, PAGES, test } from './test';

test('only the content of a page scrolls, not the page around it', async ({ page }) => {
  await open(page, '/?example=factorial&step=22&input=3');
  /** By how many pixels an element can scroll, across and down. */
  const slack = (selector: string) => page.locator(selector).evaluate((el) => [el.scrollWidth - el.clientWidth, el.scrollHeight - el.clientHeight]);
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    for (const [path, name] of [...Object.entries(PAGES).slice(1), ['/', PAGES['/']]]) {
      await page.getByRole('navigation').getByRole('link', { name, exact: true }).click();
      await expect(page).toHaveURL((url) => url.pathname === path);
      expect(await slack('html'), `${name}, ${width} pixels`).toEqual([0, 0]);
    }
    for (const tab of await page.getByRole('tab').all()) {
      await tab.click();
      const where = `${await tab.innerText()}, ${width} pixels`;
      expect(await slack('html'), where).toEqual([0, 0]);
      if (width === 1440) expect(await slack('#content'), where).toEqual([0, 0]); // each half of Code scrolls by itself
    }
  }
});
