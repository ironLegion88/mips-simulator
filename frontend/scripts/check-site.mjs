/*
 * Checks the built site in Chrome, with no backend: every example, opened from Learn and run to its end,
 * must print what the simulator prints under CPython, in as many steps. An error in the console, a failed
 * request or a request to another origin fails the check too. From frontend/:
 *
 *   npm run build && node --no-warnings scripts/check-site.mjs
 *
 * The site is served from out/ by Cloudflare's local server, so its addresses and headers are the real
 * ones. With an address (https://...) it checks the site there instead. PYTHON names the interpreter to
 * compare with; the default is backend/venv's, or else "python".
 */
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';
import { EXAMPLES } from '../src/isa/mips32/examples.ts';

const frontend = join(dirname(fileURLToPath(import.meta.url)), '..');
const repo = join(frontend, '..');
const PYTHON = process.env.PYTHON
  ?? ['backend/venv/Scripts/python.exe', 'backend/venv/bin/python'].map((p) => join(repo, p)).find((p) => existsSync(p)) ?? 'python';
const PAGES = { '/': 'Code', '/datapath': 'Datapath', '/memory': 'Memory', '/profile': 'Profile', '/convert': 'Convert', '/learn': 'Learn' };
const AT_ONCE = 4;
const PATIENCE = 30_000;

/** What each example does under CPython: what it was given to read, what it printed and how it ended. */
const EXPECTED = `
import json, sys
from backend.session import Session
GIVEN = {"int": "5", "float": "2.5", "double": "3.25", "string": "Hello, Ada", "char": "x"}
results = {}
for name, source in json.load(sys.stdin).items():
    session, given = Session(), []
    def ask(op, params=None):
        status, body = session.request(op, params)
        assert status == 200, (name, op, body)
        return body
    program = ask("assemble", {"assembly": source})
    state = ask("load", {k: program[k] for k in ("machine_code", "data_segment", "entry_point")})
    while state["state"] in ("loaded", "paused", "input_wait"):
        if state["state"] == "input_wait":
            given.append(GIVEN[state["input_kind"]])
            state = ask("input", {"input_data": given[-1]})
            continue
        run = ask("run")["run"]
        while session.is_running(run):
            state = session.advance(run) or state
    assert state["state"] == "finished", (name, state["error"])
    results[name] = {"given": given, "output": state["output"], "end": f"Finished, exit {state['exit_code']} \\u00b7 step {state['steps']}"}
json.dump(results, sys.stdout)
`;

function expected() {
  const { status, stdout, stderr, error } = spawnSync(PYTHON, ['-c', EXPECTED], {
    cwd: repo, encoding: 'utf8', input: JSON.stringify(Object.fromEntries(EXAMPLES.map((e) => [e.id, e.source]))),
  });
  if (status !== 0) throw new Error(`${PYTHON} could not run the examples: ${error?.message ?? stderr}`);
  return JSON.parse(stdout);
}

/** Cloudflare's local server on out/. */
async function serve() {
  if (!existsSync(join(frontend, 'out', 'index.html'))) throw new Error('out/ holds no site; run "npm run build" first');
  const { unstable_startWorker: startWorker } = await import('wrangler');
  const worker = await startWorker({
    config: join(frontend, 'wrangler.jsonc'),
    dev: { server: { hostname: '127.0.0.1', port: 0 }, inspector: false, watch: false, logLevel: 'error' },
  });
  return { site: (await worker.url).origin, close: () => worker.dispose() };
}

const failures = [];
let count = 0;
function check(ok, what) {
  count += 1;
  if (!ok) failures.push(what);
}

/** What the host must answer, whatever the page does with it. */
async function checkReplies(site) {
  const get = (path) => fetch(site + path, { redirect: 'manual' });
  for (const path of [...Object.keys(PAGES), '/no-such-page']) {
    const reply = await get(path), policy = reply.headers.get('content-security-policy') ?? '';
    check(reply.status === (path === '/no-such-page' ? 404 : 200), `${path} answers ${reply.status}`);
    check(/(^|; )default-src 'self';/.test(policy) && /frame-ancestors 'none'/.test(policy), `${path} has the policy "${policy}"`);
    check(reply.headers.get('x-content-type-options') === 'nosniff', `${path} lets a browser guess types`);
  }
  // A browser that keeps "not found" is stuck with it, so no answer may be used again without asking
  const { pyodide, core } = JSON.parse(readFileSync(join(frontend, 'public', 'engine', 'manifest.json'), 'utf8'));
  for (const path of ['/', `/engine/${core}/worker.mjs`, '/engine/core-0/worker.mjs', '/_next/static/chunks/gone.js']) {
    const cache = (await get(path)).headers.get('cache-control') ?? '';
    check(/max-age=0|no-cache/.test(cache) && !/immutable/.test(cache), `${path} is cached: "${cache}"`);
  }
  check((await get('/engine/core-dev/core.json')).status === 404, "the development server's simulator is on the site");
  const notices = await (await get('/THIRD-PARTY-NOTICES.txt')).text();
  check(notices.includes(`${pyodide.replace('-', '/tree/')}>`), `the notices do not say where the source of ${pyodide} is`);
}

/** Opens a page. `problems` collects what must not happen. */
async function visit(context, site, path) {
  const page = await context.newPage(), problems = new Set(), requests = [];
  page.setDefaultTimeout(PATIENCE);
  page.on('console', (m) => { if (m.type() === 'error') problems.add(`console: ${m.text()}`); });
  page.on('pageerror', (e) => problems.add(`error: ${e}`));
  page.on('response', (r) => { if (r.status() >= 400) problems.add(`${r.status()}: ${r.url()}`); });
  page.on('request', (r) => {
    requests.push(r.url());
    const { protocol, origin } = new URL(r.url());
    if (!['blob:', 'data:'].includes(protocol) && origin !== site) problems.add(`another origin: ${r.url()}`);
  });
  await page.goto(site + path);
  const status = page.locator('header [role=status]');
  /** The status line once it matches. */
  const until = async (want) => {
    for (const end = Date.now() + PATIENCE; Date.now() < end; await page.waitForTimeout(30)) {
      const text = await status.innerText();
      if (want(text)) return text;
      if (/^Simulator|error/.test(text)) break;
    }
    const notices = await page.locator('main [role=alert]').allInnerTexts();
    throw new Error([`the page says "${await status.innerText()}"`, ...notices, ...problems].join('; ').replaceAll('\n', ' '));
  };
  const goTo = async (name) => {
    await page.getByRole('navigation', { name: 'Modes' }).first().getByRole('link', { name, exact: true }).click();
    await page.waitForURL(site + Object.keys(PAGES).find((p) => PAGES[p] === name));
  };
  return { page, problems, requests, until, goTo, close: () => page.close() };
}

/** A page opened by its own address. */
async function checkPage(context, site, path) {
  const { problems, requests, until, close } = await visit(context, site, path);
  await until((text) => /^Ready · \d+ instructions$/.test(text));
  check(requests.some((url) => url.endsWith('/core.json')), `${path}: the simulator's own requests were not seen, so not checked`);
  check(!problems.size, `${path}: ${[...problems].join('; ')}`);
  await close();
}

async function checkExample(context, site, example, { given, output, end }) {
  const { page, problems, until, goTo, close } = await visit(context, site, '/learn');
  await until((text) => /^Ready/.test(text));
  await page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: example.title, exact: true }) }).getByRole('button', { name: 'Open in Code' }).click();
  await page.waitForURL(`${site}/`);
  let text = await until((s) => /^Loaded/.test(s));
  await page.locator('.monaco-editor .pc-line').first().waitFor();
  if (example.breakpoints.length) {
    const marked = await page.locator('.monaco-editor .bp-glyph').first().waitFor({ timeout: 5000 }).then(() => true, () => false);
    check(marked, `${example.id}: its breakpoints are not marked`);
  }

  // Run, and go on after each breakpoint and read, up to the end
  const lines = [...given];
  for (let turns = 0; !/^Finished/.test(text); turns++) {
    if (turns > 200) throw new Error(`it does not end: ${text}`);
    if (/^Waiting for/.test(text)) {
      await page.getByRole('textbox', { name: /waiting for/ }).fill(lines.shift() ?? '');
      await page.getByRole('button', { name: 'Send' }).click();
    } else await page.getByRole('toolbar').first().getByRole('button', { name: /^(Run|Continue)/ }).click();
    const before = text;
    text = await until((s) => s !== before && !/^Running/.test(s));
  }
  check(text === end, `${example.id}: "${text}" instead of "${end}"`);
  check(!lines.length, `${example.id}: did not read ${JSON.stringify(lines)}`);
  await page.getByRole('tab', { name: /Console/ }).click();
  const printed = await page.getByLabel('Program output').evaluate((pre) => (pre.firstChild instanceof Text ? pre.firstChild.data : ''));
  check(printed === output, `${example.id}: printed ${JSON.stringify(printed)} instead of ${JSON.stringify(output)}`);

  // Every other view of the finished program
  for (const name of ['Datapath', 'Memory', 'Profile', 'Convert', 'Code']) {
    await goTo(name);
    await page.locator('main').getByRole('heading').or(page.locator('main .monaco-editor')).first().waitFor();
    check(await until(() => true) === text, `${example.id}: ${name} changed the machine`);
  }
  check(!problems.size, `${example.id}: ${[...problems].join('; ')}`);
  await close();
}

const address = process.argv[2];
const results = expected();
const { site, close } = address ? { site: new URL(address).origin, close: async () => {} } : await serve();
const browser = await chromium.launch({ channel: 'chrome' });
try {
  await checkReplies(site);
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const jobs = [
    ...Object.keys(PAGES).map((path) => [path, () => checkPage(context, site, path)]),
    ...EXAMPLES.map((example) => [example.id, () => checkExample(context, site, example, results[example.id])]),
  ];
  const work = async ([name, run]) => run().catch((e) => check(false, `${name}: ${e.message.split('\n')[0]}`));
  await work(jobs.shift());        // a first visit, which downloads everything; the others find it in the cache
  await Promise.all(Array.from({ length: AT_ONCE }, async () => { while (jobs.length) await work(jobs.shift()); }));
} finally {
  await browser.close();
  await close();
}
console.log(failures.length ? `${failures.length} of ${count} checks of ${site} failed:\n  ${failures.join('\n  ')}`
  : `${count} checks of ${site} passed: ${Object.keys(PAGES).length} pages and ${EXAMPLES.length} examples in Chrome`);
process.exit(failures.length ? 1 : 0);
