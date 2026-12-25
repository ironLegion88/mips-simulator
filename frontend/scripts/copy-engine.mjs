// Puts what the simulator needs to run inside a browser into public/engine: Pyodide (Python compiled to
// WebAssembly) from node_modules, and the simulator core from backend/. Each goes in a directory named
// after its version or content, so a browser can keep it for good and only fetches what changed.
// manifest.json says where they are.
import { createHash } from 'node:crypto';
import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const frontend = join(dirname(fileURLToPath(import.meta.url)), '..');
const repo = join(frontend, '..');
const pyodide = join(frontend, 'node_modules', 'pyodide');
const engine = join(frontend, 'public', 'engine');

const PYODIDE_FILES = ['pyodide.mjs', 'pyodide.asm.mjs', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json'];
/** The core's directories, not searched any deeper: backend/ also holds the tests and perhaps a virtual environment. */
const CORE_DIRS = ['backend', 'backend/isa', 'backend/isa/mips32'];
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
const manifest = {
  pyodide: `pyodide-${version}`,
  core: `core-${createHash('sha256').update(text).digest('hex').slice(0, 12)}`,
  /** Bytes to download, by file; a compressed reply does not say. */
  sizes: {},
};

mkdirSync(engine, { recursive: true });
for (const name of readdirSync(engine)) {
  if (name !== manifest.pyodide && name !== manifest.core) rmSync(join(engine, name), { recursive: true });
}
mkdirSync(join(engine, manifest.pyodide), { recursive: true });
for (const file of PYODIDE_FILES) {
  const [from, to] = [join(pyodide, file), join(engine, manifest.pyodide, file)];
  if (!existsSync(to) || statSync(to).size !== statSync(from).size) copyFileSync(from, to);
  manifest.sizes[file] = statSync(from).size;
}
mkdirSync(join(engine, manifest.core), { recursive: true });
writeFileSync(join(engine, manifest.core, 'core.json'), text);
manifest.sizes['core.json'] = Buffer.byteLength(text);
writeFileSync(join(engine, 'manifest.json'), `${JSON.stringify(manifest, null, 2)}\n`);
console.log(`[copy-engine] ${manifest.pyodide} and ${manifest.core} are in public/engine`);
