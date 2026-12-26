import type { Page } from '@playwright/test';
import { expect, open, PAGES, scroll, test } from './test';

/** By how many pixels an element can scroll, across and down. */
const slack = (page: Page, selector: string) => page.locator(selector).evaluate((el) => [el.scrollWidth - el.clientWidth, el.scrollHeight - el.clientHeight]);
/** The pages in an order that starts from Code, so that each of them is a change. */
const ROUND = [...Object.entries(PAGES).slice(1), ['/', PAGES['/']]];

test('only the content of a page scrolls, not the page around it', async ({ page }) => {
  await open(page, '/?example=factorial&step=22&input=3');
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    for (const [path, name] of ROUND) {
      await page.getByRole('navigation').getByRole('link', { name, exact: true }).click();
      await expect(page).toHaveURL((url) => url.pathname === path);
      expect(await slack(page, 'html'), `${name}, ${width} pixels`).toEqual([0, 0]);
    }
    for (const tab of await page.getByRole('tab').all()) {
      await tab.click();
      const where = `${await tab.innerText()}, ${width} pixels`;
      expect(await slack(page, 'html'), where).toEqual([0, 0]);
      if (width === 1440) expect(await slack(page, '#content'), where).toEqual([0, 0]); // each half of Code scrolls by itself
    }
  }
});

test('in a short window the header scrolls away and leaves the height to the content', async ({ page }) => {
  await open(page, '/?example=factorial&step=22&input=3');
  const header = page.getByRole('banner'), content = page.locator('#content');
  /** How many pixels down the middle of the window show the content. */
  const room = () => page.evaluate(() =>
    Array.from({ length: innerHeight }, (_, y) => document.elementFromPoint(innerWidth / 2, y)).filter((el) => el?.closest('#content')).length);
  // A small laptop at 400% zoom, and a phone on its side
  for (const [width, height, least] of [[320, 256, 200], [800, 360, 300]]) {
    await page.setViewportSize({ width, height });
    for (const [path, name] of ROUND) {
      const where = `${name}, ${width} by ${height} pixels`;
      await page.getByRole('navigation', { name: 'Modes' }).getByRole('link', { name, exact: true }).click();
      await expect(page).toHaveURL((url) => url.pathname === path);
      await page.getByRole('link', { name: 'Skip to the content' }).focus();
      await page.keyboard.press('Enter');
      await expect(content).toBeFocused();
      await expect.poll(room, { message: where }).toBeGreaterThan(least);
      for (const button of await header.getByRole('button').all()) {
        await button.focus();
        await expect(button, where).toBeInViewport({ ratio: 0.9 });
      }
      expect(await slack(page, 'html'), where).toEqual([0, 0]);
    }
  }
  await content.evaluate((el) => el.focus({ preventScroll: true }));
  expect(await scroll(header.locator('..'), 'End')).toBeGreaterThan(500);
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
