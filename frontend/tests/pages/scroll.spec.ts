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

test('a cache table that is too wide scrolls inside its panel', async ({ page }) => {
  await open(page, '/memory?example=matrix&step=300');
  const width = () => page.locator('#content').evaluate((el) => el.scrollWidth - el.clientWidth);
  await page.getByLabel('Ways').selectOption('8');
  await expect(page.getByRole('region', { name: 'Cache sets, scrolls sideways' })).toBeVisible();
  expect(await width()).toBe(0);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await width()).toBe(0);
});

test('Learn lists its sections on a phone too', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, '/learn');
  await page.getByRole('navigation', { name: 'On this page' }).getByRole('link', { name: 'Differences from MARS' }).click();
  await expect(page.getByRole('heading', { name: 'Differences from MARS' })).toBeInViewport();
});
