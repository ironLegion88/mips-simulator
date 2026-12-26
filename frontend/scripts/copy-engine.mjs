// Puts what the simulator needs to run inside a browser into public/engine: Pyodide (Python compiled to
// WebAssembly) from node_modules, and the simulator core from backend/ with the worker that runs it. Each
// goes in a directory named after its version or content, so a browser can keep it for good and only
// fetches what changed. manifest.json says where they are.
//
// With --dev the core's directory is always core-dev: after a change to backend/, run this again
// (npm run engine) and reload the page. It stays beside the other one, so that preparing a build does not
// break a development server, nor the other way round.
import { createHash } from 'node:crypto';
import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const frontend = join(dirname(fileURLToPath(import.meta.url)), '..');
const repo = join(frontend, '..');
const pyodide = join(frontend, 'node_modules', 'pyodide');
const engine = join(frontend, 'public', 'engine');

const PYODIDE_SCRIPTS = ['pyodide.mjs', 'pyodide.asm.mjs'];
const PYODIDE_DATA = ['pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json'];
/** The core's directories, not searched any deeper: backend/ also holds the tests and perhaps a virtual environment. */
const CORE_DIRS = ['backend', 'backend/isa', ...readdirSync(join(repo, 'backend', 'isa')).map((name) => `backend/isa/${name}`)
  .filter((dir) => existsSync(join(repo, dir, '__init__.py')))];
/** Flask's part of the backend. */
const NOT_CORE = ['backend/app.py'];

/** The core as one JSON object: each file's path and text. */
function core() {
  const paths = CORE_DIRS.flatMap((dir) => readdirSync(join(repo, dir)).filter((f) => f.endsWith('.py')).map((f) => `${dir}/${f}`));
  const files = paths.filter((p) => !NOT_CORE.includes(p)).sort()
    .map((p) => [p, readFileSync(join(repo, p), 'utf8').replace(/\r\n/g, '\n')]);
  return JSON.stringify(Object.fromEntries(files));
}

if (!existsSync(pyodide)) {
  console.error('[copy-engine] pyodide is not installed; run npm install first.');
  process.exit(1);
}
const { version } = JSON.parse(readFileSync(join(pyodide, 'package.json'), 'utf8'));
const text = core();
const worker = readFileSync(join(frontend, 'src', 'lib', 'engine', 'worker.mjs'), 'utf8').replace(/\r\n/g, '\n');
const dev = process.argv.includes('--dev');
const manifest = {
  pyodide: `pyodide-${version}`,
  core: `core-${dev ? 'dev' : createHash('sha256').update(text).update(worker).digest('hex').slice(0, 12)}`,
  /** Bytes that worker.mjs counts while it downloads, to show how much is done; a compressed reply does not say. */
  bytes: Buffer.byteLength(text),
};

mkdirSync(engine, { recursive: true });
for (const name of readdirSync(engine)) {
  const old = dev ? /^pyodide-/ : /^(pyodide|core)-(?!dev$)/;
  if (old.test(name) && name !== manifest.pyodide && name !== manifest.core) rmSync(join(engine, name), { recursive: true });
}
mkdirSync(join(engine, manifest.pyodide), { recursive: true });
for (const file of [...PYODIDE_SCRIPTS, ...PYODIDE_DATA]) {
  const [from, to] = [join(pyodide, file), join(engine, manifest.pyodide, file)];
  if (!existsSync(to) || statSync(to).size !== statSync(from).size) copyFileSync(from, to);
  if (PYODIDE_DATA.includes(file)) manifest.bytes += statSync(from).size;
}
mkdirSync(join(engine, manifest.core), { recursive: true });
writeFileSync(join(engine, manifest.core, 'core.json'), text);
writeFileSync(join(engine, manifest.core, 'worker.mjs'), worker);
writeFileSync(join(engine, 'manifest.json'), `${JSON.stringify(manifest, null, 2)}\n`);
console.log(`[copy-engine] ${manifest.pyodide} and ${manifest.core} are in public/engine`);
