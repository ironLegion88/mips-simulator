/*
 * Checks the HTTP engine against the Python server: the engine contract under four network conditions,
 * then what happens when the server goes away. It starts its own servers on free ports. From frontend/:
 *
 *   npx tsc -p scripts/tsconfig.engine.json && node .engine-check/scripts/check-http-engine.js
 *
 * PYTHON names the interpreter; the default is backend/venv's, or else "python".
 */
import assert from 'assert/strict';
import { spawn, type ChildProcess } from 'child_process';
import { existsSync } from 'fs';
import http from 'http';
import net, { type AddressInfo } from 'net';
import { join } from 'path';
import { HttpEngine } from '../src/lib/engine/http';
import { Client, contract, limited, PROGRAMS, refusal, sleep } from './engine-contract';

const ROOT = join(__dirname, '..', '..', '..');
const PYTHON = process.env.PYTHON
  ?? ['backend/venv/Scripts/python.exe', 'backend/venv/bin/python'].map((p) => join(ROOT, p)).find(existsSync) ?? 'python';
const SERVE = "import sys; from backend.app import serve; serve(int(sys.argv[1]))";

const cleanUp: (() => void)[] = [];
process.on('exit', () => cleanUp.forEach((f) => f()));

const freePort = () => new Promise<number>((resolve) => {
  const probe = net.createServer().listen(0, '127.0.0.1', () => {
    const { port } = probe.address() as AddressInfo;
    probe.close(() => resolve(port));
  });
});

class Server {
  private process: ChildProcess | null = null;
  constructor(readonly port: number) { cleanUp.push(() => this.process?.kill()); }
  get origin() { return `http://127.0.0.1:${this.port}`; }

  async start() {
    let log = '';
    const child = this.process = spawn(PYTHON, ['-c', SERVE, String(this.port)], { cwd: ROOT, env: { ...process.env, LOG_LEVEL: 'ERROR' } });
    child.stderr?.on('data', (text) => { log += text; });
    for (const end = Date.now() + 30_000; ; await sleep(50)) {
      if (await fetch(`${this.origin}/api/ping`).then((r) => r.ok, () => false)) return this;
      assert(child.exitCode === null && Date.now() < end, `The server did not start:\n${log}`);
    }
  }

  async kill() {
    const child = this.process as ChildProcess;
    const gone = new Promise((resolve) => child.once('exit', resolve));
    child.kill('SIGKILL');
    await gone;
    this.process = null;
  }
}

interface Network { name: string; blockSocket?: boolean; pushDelay?: number; replyDelay?: (path: string) => number; answer?: { status: number; body: string } }

/** A proxy that can hold back replies and pushed states, refuse the socket, or answer by itself. */
async function through(server: Server, network: Network) {
  const proxy = http.createServer((req, res) => {
    const path = req.url ?? '';
    if (network.blockSocket && path.startsWith('/socket.io')) { req.socket.destroy(); return; }
    if (network.answer) { req.resume(); res.writeHead(network.answer.status).end(network.answer.body); return; }
    const forward = http.request({ host: '127.0.0.1', port: server.port, path, method: req.method, headers: req.headers }, (reply) => {
      setTimeout(() => { res.writeHead(reply.statusCode ?? 502, reply.headers); reply.pipe(res); }, network.replyDelay?.(path) ?? 0);
    });
    forward.on('error', () => req.socket.destroy());
    req.pipe(forward);
  });
  proxy.on('upgrade', (req, client: net.Socket) => {
    if (network.blockSocket) { client.destroy(); return; }
    const upstream = net.connect(server.port, '127.0.0.1', () => {
      const headers = Object.entries(req.headers).map(([k, v]) => `${k}: ${v}\r\n`).join('');
      upstream.write(`${req.method} ${req.url} HTTP/1.1\r\n${headers}\r\n`);
      client.pipe(upstream);
    });
    upstream.on('data', (chunk) => setTimeout(() => { if (client.writable) client.write(chunk); }, network.pushDelay ?? 0));
    const close = () => { client.destroy(); upstream.destroy(); };
    for (const end of [client, upstream]) end.on('close', close).on('error', close);
  });
  await new Promise<void>((resolve) => proxy.listen(0, '127.0.0.1', resolve));
  cleanUp.push(() => { proxy.close(); proxy.closeAllConnections(); });
  return `http://127.0.0.1:${(proxy.address() as AddressInfo).port}`;
}

const failures: string[] = [];
let passed = 0;
async function check(name: string, body: () => Promise<void>) {
  try { await limited(body); passed++; } catch (e) { failures.push(`${name}\n    ${(e as Error).message.replace(/\n/g, '\n    ')}`); }
}

const NETWORKS: Network[] = [
  { name: 'ordinary network' },
  { name: 'pushed states arrive late', pushDelay: 150 },
  { name: 'replies arrive late', replyDelay: (path) => (path.endsWith('/run') ? 200 : path.endsWith('/state') ? 500 : /\/(load|reset|pause)$/.test(path) ? 60 : 0) },
  { name: 'no socket', blockSocket: true },
];

const conditions = NETWORKS.map(async (network) => {
  const origin = await through(await new Server(await freePort()).start(), network);
  for (const { name, check: body } of contract) {
    await check(`${network.name}: ${name}`, () => body(() => new HttpEngine(origin), 100 + (network.pushDelay ?? 0)));
  }
});

const outages = (async () => {
  const server = await new Server(await freePort()).start();

  await check('a page opened during a run follows it to its end', async () => {
    const first = new Client(new HttpEngine(server.origin));
    const second = new Client(new HttpEngine(await through(server, { name: 'no socket', blockSocket: true })));
    await first.open(PROGRAMS.endless);
    await first.engine.run();
    assert.equal((await second.engine.state()).state, 'running');
    await first.engine.pause();
    await second.end('paused', 100);
    first.engine.dispose();
    second.engine.dispose();
  });

  await check("a pause leaves another client's next run alone", async () => {
    const slowPause = await through(server, { name: 'pause answers late', replyDelay: (path) => (path.endsWith('/pause') ? 400 : 0) });
    const [first, second] = [new Client(new HttpEngine(slowPause)), new Client(new HttpEngine(server.origin))];
    await Promise.all([first.phase('ready'), second.phase('ready')]);
    await first.open(PROGRAMS.endless);
    await first.engine.run();
    const paused = first.engine.pause();
    await second.end('paused', 0);
    second.states = [];
    await second.engine.run();
    assert.equal((await paused).state, 'paused');
    first.states = [];
    await first.until('the second run', () => first.states.length > 1);
    assert.equal((await first.engine.state()).state, 'running');
    await second.engine.pause();
    await first.end('paused', 100);
    first.engine.dispose();
    second.engine.dispose();
  });

  await check('a refused load does not lose the end of the run', async () => {
    const slowLoad = await through(server, { name: 'load answers late', replyDelay: (path) => (path.endsWith('/load') ? 1500 : 0) });
    const client = new Client(new HttpEngine(slowLoad));
    await client.open(PROGRAMS.brief);
    const program = await client.engine.assemble(PROGRAMS.tiny);
    await client.engine.run();
    await refusal(client.engine.load({ ...program, entry_point: 4 }), 'refused');
    assert.equal(client.ends().length, 1); // at once, not only when the server is asked for its state
    await client.end('finished', 100);
    client.engine.dispose();
  });

  for (const answer of [{ status: 502, body: '<h1>Bad Gateway</h1>' }, { status: 500, body: '{"error": "Internal server error"}' }]) {
    await check(`a server that answers ${answer.status} at first, and again during a run`, async () => {
      const network: Network = { name: 'answers for the server', blockSocket: true, answer };
      const client = new Client(new HttpEngine(await through(server, network)));
      await client.phase('offline');
      network.answer = undefined;
      await client.phase('ready');
      await client.open(PROGRAMS.endless);
      await client.engine.run();
      network.answer = answer;
      await client.phase('offline');
      network.answer = undefined;
      await client.phase('ready');
      assert.equal((await client.engine.pause()).state, 'paused');
      client.engine.dispose();
    });
  }

  await check('a server that stops during a run', async () => {
    const client = new Client(new HttpEngine(server.origin));
    const { engine } = client;
    await client.open(PROGRAMS.endless);
    await engine.run();
    await client.until('a running state', () => client.states.length > 0);
    await server.kill();
    await client.phase('offline');
    assert.equal((await refusal(engine.state(), 'unreachable')).status, undefined);
    assert.deepEqual(client.ends(), []);
    assert.deepEqual(client.statuses.map((s) => s.phase), ['starting', 'ready', 'offline']);

    await server.start();
    await client.phase('ready');
    assert.deepEqual(client.statuses.at(-1), { phase: 'ready', fresh: true });
    await client.end('idle', 300); // the run is lost, and says so once
    await client.open(PROGRAMS.brief);
    await engine.run();
    await client.until('the socket to work again', () => client.states.some((s) => s.state === 'finished'));
    engine.dispose();
  });

  await check('a server that is not there at first', async () => {
    await server.kill();
    const client = new Client(new HttpEngine(server.origin));
    await refusal(client.engine.assemble(PROGRAMS.tiny), 'unreachable');
    await client.phase('offline');
    await server.start();
    await client.phase('ready');
    await client.open(PROGRAMS.tiny);
    client.engine.dispose();
  });
})();

Promise.all([...conditions, outages]).then(() => {
  if (failures.length) console.error(`${failures.length} of ${failures.length + passed} engine checks failed:\n  ${failures.join('\n  ')}`);
  else console.log(`${passed} engine checks passed`);
  process.exit(failures.length ? 1 : 0);
}, (e) => { console.error(e); process.exit(1); });
