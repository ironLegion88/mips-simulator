import { test as base, expect, type BrowserContext, type Page } from '@playwright/test';

export { expect };

/** The routes, with what each is called. */
export const PAGES = { '/': 'Code', '/datapath': 'Datapath', '/memory': 'Memory', '/profile': 'Profile', '/convert': 'Convert', '/learn': 'Learn' } as const;

/**
 * Pages of one browser context per worker, so that only the first one downloads the simulator. A page starts without a
 * draft or settings, and an error in its console fails the test.
 */
export const test = base.extend<{ page: Page }, { warm: BrowserContext }>({
  warm: [async ({ browser }, run) => {
    const context = await browser.newContext();
    await run(context);
    await context.close();
  }, { scope: 'worker' }],
  page: async ({ warm, viewport, baseURL }, run) => {
    const page = await warm.newPage(), errors: string[] = [];
    page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
    page.on('pageerror', (e) => errors.push(String(e)));
    if (viewport) await page.setViewportSize(viewport);
    await page.emulateMedia({ reducedMotion: 'reduce' });
    const goto = page.goto.bind(page);
    page.goto = (path, options) => goto(new URL(path, baseURL).href, options);
    await run(page);
    await page.evaluate(() => localStorage.clear());
    await page.close();
    expect(errors).toEqual([]);
  },
});

/** Opens an address and waits until the simulator has the program: assembled, or where the link steps to. */
export async function open(page: Page, address: string) {
  await page.goto(address);
  await expect(page.locator('header [role=status]')).toHaveText(address.includes('?') ? /^(Paused|Finished|Waiting for \w+ in|Stopped)/ : /^Ready · /, { timeout: 60_000 });
}
