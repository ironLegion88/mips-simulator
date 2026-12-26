/*
 * The simulator inside a Web Worker: Python (Pyodide) and one Session of the core (backend/session.py).
 * All behaviour is in the Session; this file loads it and carries messages. scripts/copy-engine.mjs puts
 * it beside core.json in public/engine. It is not bundled, so it uses nothing but the browser.
 *
 * In:  { pyodide }           once: the address of Pyodide's directory
 *      { id, op, params }    a request
 * Out: { loaded }            bytes downloaded so far
 *      { ready: true }
 *      { id, answer }        JSON text of { status, body }
 *      { state }             JSON text of a state of the run in progress
 *      { failed }            why the worker is of no more use
 */
const SLICE_SECONDS = 0.01;

let session = null;
let started = null;

/** Turns the event loop once, so that waiting requests are served. A timer would add 4 ms each time. */
const channel = new MessageChannel();
const waiting = [];     // two runs can overlap for a moment: one just ended, one just started
channel.port1.onmessage = () => waiting.shift()();
const turn = () => new Promise((resolve) => { waiting.push(resolve); channel.port2.postMessage(null); });

const fail = (error) => postMessage({ failed: String(error?.message ?? error).trim().split('\n').at(-1) });

/** Counts what everything downloads from here on, Pyodide's own requests included. */
function countDownloads() {
  const plain = self.fetch;
  let loaded = 0;
  self.fetch = async (...args) => {
    const reply = await plain(...args);
    if (!reply.ok) throw new Error(`Could not download ${reply.url} (${reply.status})`);
    const counted = reply.body.pipeThrough(new TransformStream({
      transform(chunk, out) {
        loaded += chunk.byteLength;
        postMessage({ loaded });
        out.enqueue(chunk);
      },
    }));
    return new Response(counted, { headers: reply.headers });
  };
}

async function start(pyodide) {
  countDownloads();
  const [{ loadPyodide }, core] = await Promise.all([
    import(`${pyodide}pyodide.mjs`),
    fetch(new URL('core.json', import.meta.url)).then((reply) => reply.json()),
  ]);
  const python = await loadPyodide({ indexURL: pyodide });
  for (const [path, text] of Object.entries(core)) {
    const file = `/core/${path}`;
    python.FS.mkdirTree(file.slice(0, file.lastIndexOf('/')));
    python.FS.writeFile(file, text);
  }
  session = python.runPython(`
import logging, sys
sys.path.insert(0, "/core")
logging.disable(logging.CRITICAL)
from backend.session import Session
Session(slice_seconds=${SLICE_SECONDS})`);
  postMessage({ ready: true });
}

async function drive(run) {
  while (session.is_running(run)) {
    const state = session.advance_json(run);
    if (state) postMessage({ state });
    await turn();
  }
}

function serve({ id, op, params }) {
  const answer = session.request_json(op, JSON.stringify(params ?? null));
  postMessage({ id, answer });
  if (op !== 'run') return;
  const { status, body } = JSON.parse(answer);
  if (status === 200) drive(body.run).catch(fail);
}

self.onmessage = ({ data }) => {
  if (data.pyodide) started = start(data.pyodide);
  else started = started.then(() => serve(data));
  started.catch(fail);
};
self.onunhandledrejection = ({ reason }) => fail(reason);
