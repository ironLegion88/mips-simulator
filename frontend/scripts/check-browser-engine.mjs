/*
 * Checks the browser engine in Chrome: the engine contract, then start-up, hangs, crashes and failed
 * downloads. It serves the files that copy-engine.mjs prepared. From frontend/:
 *
 *   node scripts/copy-engine.mjs && npx tsc -p scripts/tsconfig.engine-web.json && node scripts/check-browser-engine.mjs
 *
 * With an argument it runs only the checks whose name contains it.
 */
import { existsSync, readFileSync } from 'node:fs';
import http from 'node:http';
import { dirname, extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const frontend = join(dirname(fileURLToPath(import.meta.url)), '..');
const engine = join(frontend, 'public', 'engine');
const checks = join(frontend, '.engine-check', 'web');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.wasm': 'application/wasm', '.zip': 'application/zip' };

/** Addresses that serve the engine with something wrong: a file missing the first time, or other Python code. */
const MISSING_ONCE = { 'no-core': 'core.json', 'no-python': 'pyodide.asm.wasm', 'no-worker': 'worker.mjs', 'no-loader': 'pyodide.mjs' };
const CHANGED = {
  'endless-assembly': ['    def _assemble(self, data):\n', '    def _assemble(self, data):\n        while "# hang" in str(data):\n            pass\n'],
  'slow-memory': ['    def _memory(self, data):\n', '    def _memory(self, data):\n        import time\n        time.sleep(11)\n        return self._real_memory(data)\n\n    def _real_memory(self, data):\n'],
  'broken-run': ['    def advance_json(self, run):\n', '    def advance_json(self, run):\n        if self.simulator.steps_executed > 500:\n            raise RuntimeError("the run broke")\n'],
};
const PAGE = '<!doctype html><script type="importmap">{"imports": {"assert/strict": "/checks/assert.mjs"}}</script>';

const failedOnce = new Set();
function find(url) {
  const [, top, ...rest] = normalize(new URL(url, 'http://localhost').pathname).replaceAll('\\', '/').split('/');
  const path = rest.join('/'), name = rest.at(-1);
  if (!top) return { type: '.html', data: PAGE };
  if (top === 'checks') {
    const file = path === 'assert.mjs' ? join(frontend, 'scripts', 'assert-in-browser.mjs') : join(checks, extname(path) ? path : `${path}.js`);
    return existsSync(file) && { type: '.js', data: readFileSync(file) };
  }
  if (MISSING_ONCE[top] === name && !failedOnce.has(top)) { failedOnce.add(top); return null; }
  const file = join(engine, path);
  if (!existsSync(file) || !name) return null;
  if (!CHANGED[top] || name !== 'core.json') return { type: extname(file), data: readFileSync(file) };
  const core = JSON.parse(readFileSync(file, 'utf8')), [from, to] = CHANGED[top];
  if (!core['backend/session.py'].includes(from)) throw new Error(`${top}: backend/session.py no longer contains ${from.trim()}`);
  core['backend/session.py'] = core['backend/session.py'].replace(from, to);
  return { type: '.json', data: JSON.stringify(core) };
}

const server = http.createServer((req, res) => {
  const found = find(req.url);
  if (!found) { res.writeHead(404).end(); return; }
  res.writeHead(200, { 'Content-Type': TYPES[found.type] ?? 'application/octet-stream', 'Cache-Control': 'no-cache' }).end(found.data);
});
await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));

const browser = await chromium.launch({ channel: 'chrome' });
let failures;
try {
  const page = await browser.newPage();
  await page.goto(`http://127.0.0.1:${server.address().port}/`);
  const files = JSON.parse(readFileSync(join(engine, 'manifest.json'), 'utf8'));
  const result = await page.evaluate(async ([files, only]) => (await import('/checks/scripts/browser-engine-cases')).run(files, only), [files, process.argv[2] ?? '']);
  failures = result.failures;
  console.log(failures.length ? `${failures.length} of ${result.count} engine checks failed in Chrome:\n  ${failures.join('\n  ')}`
    : `${result.count} engine checks passed in Chrome ${browser.version()}`);
} finally {
  await browser.close();
  server.close();
}
process.exit(failures.length ? 1 : 0);
