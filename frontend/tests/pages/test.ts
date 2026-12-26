import { test as base, expect, type BrowserContext, type Locator, type Page } from '@playwright/test';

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

/** Makes a program the draft that the next page opened in this tab starts with. */
export const draft = (page: Page, source: string) => page.addInitScript((text) =>
  localStorage.setItem('mips-studio.source.v1', JSON.stringify({ fileName: 'mine.s', source: text, exampleId: null, breakpoints: [] })), source);

/** Opens an address and waits until the simulator has assembled the program, or stepped to where the link says, and the page shows it. */
export async function open(page: Page, address: string) {
  const { pathname, searchParams: link } = new URL(address, 'http://page');
  await page.goto(address);
  // With input in the link, the program waits for it for a moment on its way to the step
  const there = link.has('input') ? new RegExp(` · step ${link.get('step')}$`) : link.has('step') ? /^(Paused|Finished|Waiting for .+ in the console|Stopped)/ : /^(Ready|Loaded) · |^\d+ assembly errors?$/;
  await expect(page.locator('header [role=status]')).toHaveText(there, { timeout: 60_000 });
  // A link's program is "Ready" before it is loaded; until then the page ignores Run and Step, also from the keyboard
  await expect(page.locator('[role=toolbar] [title$="(F5)"][aria-disabled=true]')).toHaveCount(0);
  if (pathname === '/convert') await expect(page.getByRole('radio', { name: /^Read the bits of/ }).first()).toBeAttached(); // assembled on its own
}

/**
 * Presses a key that scrolls an element, and gives its scrollTop once it has come to rest. Chrome animates the way there,
 * and drops a key that is pressed between the last step and the end of it.
 */
export async function scroll(element: Locator, key: string) {
  const scrolling = await element.evaluateHandle((el) => ({
    ended: new Promise<number>((done) => el.addEventListener('scrollend', () => done(el.scrollTop), { once: true })),
  }));
  await element.page().keyboard.press(key);
  return scrolling.evaluate(({ ended }) => ended);
}
