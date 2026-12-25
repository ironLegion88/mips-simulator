/*
 * Checks that the simulator core gives the same answers under Pyodide, the Python that runs in a browser,
 * as under CPython. It uses the files that copy-engine.mjs prepares for the browser. From frontend/:
 *
 *   node scripts/copy-engine.mjs && node scripts/check-core.mjs
 *
 * Two parts run at the same time: every program against its reference trace (tools/traces.py), and the
 * answers to tools/session_script.py against CPython's. PYTHON names the interpreter to compare with; the
 * default is backend/venv's, or else "python".
 */
import { spawn } from 'node:child_process';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const self = fileURLToPath(import.meta.url);
const repo = join(dirname(self), '..', '..');
const engine = join(repo, 'frontend', 'public', 'engine');
const PYTHON = process.env.PYTHON
  ?? ['backend/venv/Scripts/python.exe', 'backend/venv/bin/python'].map((p) => join(repo, p)).find((p) => existsSync(p)) ?? 'python';

/** Programs and scripts the checks need beside the core. */
const EXTRA = ['tools', 'backend/tests/mars_programs', 'conformance/mips32/programs', 'conformance/mips32/traces'];

async function startCore() {
  const manifest = JSON.parse(readFileSync(join(engine, 'manifest.json'), 'utf8'));
  const directory = join(engine, manifest.pyodide);
  const { loadPyodide } = await import(pathToFileURL(join(directory, 'pyodide.mjs')).href);
  const python = await loadPyodide({ indexURL: directory });
  const write = (path, data) => {
    python.FS.mkdirTree(`/core/${dirname(path)}`);
    python.FS.writeFile(`/core/${path}`, data);
  };
  Object.entries(JSON.parse(readFileSync(join(engine, manifest.core, 'core.json'), 'utf8'))).forEach(([path, text]) => write(path, text));
  for (const dir of EXTRA) {
    for (const f of readdirSync(join(repo, dir), { withFileTypes: true })) if (f.isFile()) write(`${dir}/${f.name}`, readFileSync(join(repo, dir, f.name)));
  }
  python.runPython('import sys; sys.path.insert(0, "/core")');
  return python;
}

const PARTS = {
  async traces() {
    const python = await startCore();
    const [programs, records, problems] = python.runPython(`
import logging
from tools import traces
logging.disable(logging.CRITICAL)
problems, records = [], 0
for name, path in traces.programs().items():
    lines, timing = traces.record(path)
    records += len(lines)
    problem = traces.problems(name, lines, timing)
    if problem:
        problems.append(f"{name}: {problem}")
[len(traces.programs()), records, problems]`).toJs();
    if (!programs || problems.length) throw new Error(`${problems.length} of ${programs} programs differ from their reference traces:\n${problems.slice(0, 10).join('\n')}`);
    return `${programs} programs match their reference traces (${records} lines)`;
  },

  async answers() {
    const expected = output(PYTHON, [join(repo, 'tools', 'session_script.py')]);
    const python = await startCore();
    const actual = python.runPython('from tools import session_script\n"\\n".join(session_script.answers())').split('\n');
    const version = python.runPython('sys.version.split()[0]');
    const wanted = (await expected).trimEnd().split(/\r?\n/);
    const differ = wanted.flatMap((line, i) => (line === actual[i] ? [] : [parting(line, actual[i] ?? 'no answer')]));
    if (differ.length || actual.length !== wanted.length) throw new Error(`${differ.length} of ${wanted.length} answers differ (${actual.length} given):\n${differ.slice(0, 10).join('\n')}`);
    return `${actual.length} answers are the same under Python ${version} in Pyodide`;
  },
};

/** Two different answers, around the place where they part. */
function parting(expected, actual) {
  let at = 0;
  while (at < expected.length && expected[at] === actual[at]) at++;
  const show = (text) => text.slice(Math.max(0, at - 80), at + 120);
  return `${expected.slice(0, 60)}...\n    CPython: ...${show(expected)}\n    Pyodide: ...${show(actual)}`;
}

/** What a command prints, or an error with what it printed if it fails. */
function output(command, args) {
  return new Promise((resolve, reject) => {
    let [text, errors] = ['', ''];
    const child = spawn(command, args, { cwd: repo });
    child.stdout.on('data', (data) => { text += data; });
    child.stderr.on('data', (data) => { errors += data; });
    child.on('error', reject);
    child.on('close', (code) => (code === 0 ? resolve(text) : reject(new Error((errors || text).trim()))));
  });
}

const part = process.argv[2];
if (part) {
  await PARTS[part]().then((text) => console.log(text), (e) => { console.error(e.message); process.exitCode = 1; });
} else {
  const results = await Promise.allSettled(Object.keys(PARTS).map((name) => output(process.execPath, [self, name])));
  for (const r of results) console.log(r.status === 'fulfilled' ? r.value.trim() : r.reason.message);
  if (results.some((r) => r.status === 'rejected')) process.exitCode = 1;
}
