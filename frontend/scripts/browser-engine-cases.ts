/*
 * What only the browser engine does, as checks that run in a page: starting up, hanging and crashing.
 * check-browser-engine.mjs serves broken copies of the engine's files under other addresses.
 */
import assert from 'assert/strict';
import { BrowserEngine, type EngineFiles } from '../src/lib/engine/browser';
import { Client, contract, limited, PROGRAMS, refusal } from './engine-contract';

/** 24 macros that each use the one before twice: the assembler expands them for minutes. */
const ENDLESS_TEXT = `${Array.from({ length: 24 }, (_, i) => `%macro m${i}()\n${i ? `m${i - 1}()\nm${i - 1}()` : 'nop\nnop'}\n%end_macro\n`).join('')}.text\nmain: m23()\n`;

const phases = (client: Client) => client.statuses.map((s) => s.phase).filter((p, i, all) => p !== all[i - 1]);

const cases: { name: string; check: (at: (base: string) => BrowserEngine) => Promise<void> }[] = [
  {
    name: 'starting up reports how much is downloaded',
    check: async (at) => {
      const client = new Client(at('/engine/'));
      await client.phase('ready', 60_000);
      const sizes = client.statuses.flatMap((s) => (s.phase === 'starting' && s.total ? [[s.loaded ?? 0, s.total]] : []));
      assert(sizes.length > 5, `only ${sizes.length} reports`);
      assert(sizes.every(([loaded], i) => !i || loaded >= sizes[i - 1][0]), 'it went back');
      const [loaded, total] = sizes[sizes.length - 1];
      assert.equal(loaded, total);
      assert.deepEqual(client.statuses[client.statuses.length - 1], { phase: 'ready', fresh: true });
      client.engine.dispose();
    },
  },
  {
    name: 'a program that hangs the assembler, and a restart',
    check: async (at) => {
      const client = new Client(at('/engine/'));
      const { engine } = client;
      await client.phase('ready', 60_000);
      const waiting = [refusal(engine.assemble(ENDLESS_TEXT), 'stopped'), refusal(engine.memory(0x10010000, 4), 'stopped')];
      await client.phase('slow', 15_000);
      engine.restart();
      // Only the first was being worked on; the second is safe to ask again
      assert.deepEqual((await Promise.all(waiting)).map((e) => e.begun), [true, false]);
      await client.phase('ready', 60_000);
      assert.deepEqual(phases(client), ['starting', 'ready', 'slow', 'starting', 'ready']);
      await client.open(PROGRAMS.tiny);
      await engine.run();
      await client.end('finished', 100);
      engine.dispose();
    },
  },
  {
    name: 'an answer that takes long arrives all the same',
    check: async (at) => {
      const client = new Client(at('/slow-memory/'));
      await client.phase('ready', 60_000);
      const answer = client.engine.memory(0x10010000, 4);
      await client.phase('slow', 15_000);
      assert.equal((await answer).words.length, 4);
      assert.deepEqual(client.statuses[client.statuses.length - 1], { phase: 'ready', fresh: false });
      client.engine.dispose();
    },
  },
  {
    name: 'a crash during a run',
    check: async (at) => {
      const client = new Client(at('/broken-run/'));
      const { engine } = client;
      await client.open(PROGRAMS.endless);
      await engine.run();
      await client.phase('failed', 15_000);
      await refusal(engine.state(), 'stopped');
      const last = client.statuses[client.statuses.length - 1];
      assert(last.phase === 'failed' && /the run broke/.test(last.message), JSON.stringify(last));
      engine.dispose();
    },
  },
  ...['/no-core/', '/no-python/', '/no-worker/', '/no-loader/'].map((base) => ({
    name: `a download that fails: ${base}`,
    check: async (at: (base: string) => BrowserEngine) => {
      const client = new Client(at(base));
      assert.equal((await refusal(client.engine.assemble(PROGRAMS.tiny), 'stopped')).begun, false);
      await client.phase('failed', 1000);
      assert.deepEqual(phases(client), ['starting', 'failed']);
      // Each address works from the second time on
      client.engine.restart();
      await client.phase('ready', 60_000);
      await client.open(PROGRAMS.tiny);
      client.engine.dispose();
    },
  })),
  {
    name: 'files that were never prepared',
    check: async () => {
      const client = new Client(new BrowserEngine(null, '/engine/'));
      assert.deepEqual(phases(client), ['starting', 'failed']);
      await refusal(client.engine.state(), 'stopped');
    },
  },
];

/** Runs every check whose name contains `only`, a few at a time, and returns what failed. */
export async function run(files: EngineFiles, only: string, together = 4) {
  const at = (base: string) => new BrowserEngine(files, base);
  const queue = [
    ...cases.map(({ name, check }) => ({ name, body: () => check(at) })),
    ...contract.map(({ name, check }) => ({ name, body: () => check(() => at('/engine/'), 100) })),
  ].filter(({ name }) => name.includes(only));
  const count = queue.length, failures: string[] = [];
  await Promise.all(Array.from({ length: together }, async () => {
    for (let next = queue.shift(); next; next = queue.shift()) {
      try { await limited(next.body); } catch (e) { failures.push(`${next.name}\n    ${(e as Error).message}`); }
    }
  }));
  return { count, failures };
}
