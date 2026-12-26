/*
 * The rules in src/lib/engine/types.ts, as checks that any Engine must pass. check-http-engine.ts runs
 * them against the Python server, check-browser-engine.mjs in Chrome.
 */
import assert from 'assert/strict';
import { EngineError, type Engine, type EngineStatus } from '../src/lib/engine/types';
import type { PipelineState, SimState } from '../src/lib/types';

export const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/** Runs one check. One that waits for an answer which never comes fails too. */
export const limited = (check: () => Promise<void>, seconds = 90) =>
  Promise.race([check(), sleep(seconds * 1000).then(() => { throw new Error(`not finished after ${seconds} s`); })]);

export const PROGRAMS = {
  endless: 'main:\n    addi $t0, $t0, 1\n    j main\n',
  /** 4,003 instructions: some tenths of a second. */
  brief: 'main:\n    li $t0, 2000\nloop:\n    addi $t0, $t0, -1\n    bgtz $t0, loop\n    li $v0, 10\n    syscall\n',
  tiny: 'main:\n    li $v0, 10\n    syscall\n',
  echo: 'main:\n    li $v0, 5\n    syscall\n    move $a0, $v0\n    li $v0, 1\n    syscall\n    li $v0, 10\n    syscall\n',
};

/** An engine and everything it reported, in order. */
export class Client {
  states: SimState[] = [];
  statuses: EngineStatus[] = [];

  constructor(readonly engine: Engine) {
    engine.start({ onState: (s) => { this.states.push(s); }, onStatus: (s) => { this.statuses.push(s); } });
  }

  async until(what: string, test: () => boolean, ms = 10_000) {
    for (const end = Date.now() + ms; !test(); await sleep(5)) {
      assert(Date.now() < end, `${what}: nothing after ${ms} ms (states ${this.seen()}; statuses ${this.statuses.map((s) => s.phase)})`);
    }
  }

  phase(phase: EngineStatus['phase'], ms?: number) { return this.until(`status "${phase}"`, () => this.statuses.at(-1)?.phase === phase, ms); }
  seen() { return this.states.map((s) => s.state).join(' ') || 'none'; }
  ends() { return this.states.filter((s) => s.state !== 'running'); }

  /** Loads a program, without breakpoints, and forgets what was reported before. */
  async open(source: string) {
    await this.engine.setBreakpoints([]);
    const program = await this.engine.assemble(source);
    assert.deepEqual(program.errors, []);
    const loaded = await this.engine.load(program);
    assert.equal(loaded.state, 'loaded');
    assert.equal(loaded.isa, 'mips32');
    this.states = [];
    return loaded;
  }

  /** Waits for a run's last state, and long enough after it to see one too many. */
  async end(state: SimState['state'], quiet: number) {
    await this.until(`a run ending in "${state}"`, () => this.ends().length > 0);
    await sleep(quiet);
    assert.deepEqual(this.ends().map((s) => s.state), [state]);
    assert.equal(this.states.at(-1)?.state, state, 'a "running" state arrived after the last one');
    return this.states.at(-1) as SimState;
  }
}

export async function refusal(request: Promise<unknown>, kind: EngineError['kind']) {
  const error = await request.then(() => null, (e: unknown) => e);
  assert(error instanceof EngineError, `expected an EngineError, got ${error}`);
  assert.equal(error.kind, kind);
  return error;
}

/** quiet: how long, in ms, a state that should not arrive could take to turn up. */
export const contract: { name: string; check: (make: () => Engine, quiet: number) => Promise<void> }[] = [
  {
    name: 'requests made while starting, or before, wait, and all are answered in order',
    check: async (make) => {
      const engine = make();
      const early = engine.memory(0x10010000, 4); // a page may ask before anyone has started the engine
      const client = new Client(engine);
      assert.equal((await early).words.length, 4);
      const answered: number[] = [];
      const requests: (() => Promise<unknown>)[] = [
        () => engine.assemble(PROGRAMS.brief + '# a comment\n'.repeat(3000)), () => engine.memory(0x10010000, 4), () => engine.state(),
        () => engine.disassemble(['0x00000000']), () => engine.memory(0x10010000, 256), () => engine.setBreakpoints([]),
      ];
      await Promise.all([...requests, ...requests, ...requests].map((ask, i) => ask().then(() => answered.push(i))));
      assert.deepEqual(answered, [...answered.keys()]);
      assert.deepEqual([...new Set(client.statuses.map((s) => s.phase))], ['starting', 'ready']);
      engine.dispose();
    },
  },
  {
    name: 'a refusal rejects, and a reply with a state resolves',
    check: async (make) => {
      const { engine } = new Client(make());
      assert.equal((await engine.reset()).state, 'idle');
      assert.equal((await refusal(engine.run(), 'refused')).status, 400);
      assert.match((await refusal(engine.memory(0x10010000, 100_000), 'refused')).message, /between 1 and/);
      const program = await engine.assemble(PROGRAMS.tiny);
      const broken = { ...program, machine_code: program.machine_code.map((w) => ({ ...w, hex: 'not a word' })) };
      assert.equal((await engine.load(program)).state, 'loaded');
      assert.match((await refusal(engine.load(broken), 'refused')).message, /^Word 1 of the machine code/);
      assert.equal((await engine.state()).state, 'loaded'); // the program before it is still there
      const { errors } = await engine.assemble('main:\n    frobnicate $t0\n');
      assert.equal(errors.length, 1);
      engine.dispose();
    },
  },
  {
    name: 'steps, counted steps, step back, configuration and memory',
    check: async (make) => {
      const client = new Client(make());
      const { engine } = client;
      await client.open(PROGRAMS.brief);
      assert.equal((await engine.step()).steps, 1);
      assert.equal((await engine.step(1000)).steps, 1001);
      assert.equal((await engine.stepBack()).steps, 1000);
      const changed = await engine.setConfig({ forwarding: false });
      assert.equal(changed.config?.forwarding, false);
      assert.equal(changed.steps, 1000);
      assert.equal(typeof changed.message, 'string');
      await engine.setConfig({ forwarding: true });
      assert.equal((await engine.memory(0x10010002, 4)).base, 0x10010000);
      const last = await engine.step(5000);
      assert.equal(last.state, 'finished');
      assert.equal(last.steps, 4003);
      assert.deepEqual(client.states, [], 'a reply was also reported as an event');
      engine.dispose();
    },
  },
  {
    name: 'every cycle of the pipeline diagram, unless the program runs',
    check: async (make) => {
      const client = new Client(make());
      const { engine } = client;
      await client.open(PROGRAMS.brief);
      assert.equal((await refusal(engine.pipeline(1), 'refused')).status, 400); // nothing has been executed
      const state = await engine.step(20), now = state.pipeline as PipelineState, [first] = now.trace;
      const last = Math.max(...now.trace.map((row) => row.wb ?? row.if));
      const cycles = Array.from({ length: last - first.if + 1 }, (_, i) => first.if + i);
      const views = await Promise.all(cycles.map((cycle) => engine.pipeline(cycle)));
      assert.deepEqual(views.map((view) => view.cycle), cycles);
      assert.deepEqual(views[now.cycle - first.if], now);
      assert.equal(views[0].stages.IF?.pc, first.pc);
      assert.deepEqual(views[0].trace, now.trace);
      for (const cycle of [first.if - 1, last + 1]) {
        assert.match((await refusal(engine.pipeline(cycle), 'refused')).message, new RegExp(`shows cycles ${first.if} to ${last}`));
      }
      assert.deepEqual(await engine.state(), state); // looking changed nothing

      await client.open(PROGRAMS.endless);
      await engine.run();
      assert.equal((await refusal(engine.pipeline(1), 'refused')).status, 409);
      const paused = (await engine.pause()).pipeline as PipelineState;
      assert.deepEqual(await engine.pipeline(paused.cycle), paused);
      engine.dispose();
    },
  },
  {
    name: 'a run reports one last state, however short it is',
    check: async (make, quiet) => {
      const client = new Client(make());
      for (const source of [PROGRAMS.tiny, PROGRAMS.brief, PROGRAMS.tiny]) {
        await client.open(source);
        await client.engine.run();
        const last = await client.end('finished', quiet);
        assert.equal(last.steps, source === PROGRAMS.tiny ? 2 : 4003);
      }
      client.engine.dispose();
    },
  },
  {
    name: 'a run stops for a breakpoint and for input, and goes on',
    check: async (make, quiet) => {
      const client = new Client(make());
      const { engine } = client;
      await client.open(PROGRAMS.echo);
      const print = 0x0040000c; // li $v0, 1
      await engine.setBreakpoints([print]);
      await engine.run();
      await client.end('input_wait', quiet);
      assert.notEqual((await engine.input('42')).state, 'input_wait');
      client.states = [];
      await engine.run();
      let last = await client.end('paused', quiet);
      assert.equal(last.pc, print);
      await engine.setBreakpoints([]);
      client.states = [];
      await engine.run();
      last = await client.end('finished', quiet);
      assert.equal(last.output, '42\n42'); // the typed line, then the printed number
      engine.dispose();
    },
  },
  ...(['pause', 'load', 'reset'] as const).map((call) => ({
    name: `nothing of a run arrives after ${call}`,
    check: async (make: () => Engine, quiet: number) => {
      const client = new Client(make());
      const { engine } = client;
      const program = await engine.assemble(PROGRAMS.tiny);
      for (const wait of [0, 20, 60, 130]) {
        await client.open(PROGRAMS.endless);
        // Not awaited: a caller may ask for the next thing at once
        const started = engine.run();
        if (wait) { await started; await sleep(wait); }
        const s = await (call === 'load' ? engine.load(program) : engine[call]());
        await started;
        assert.equal(s.state, { pause: 'paused', load: 'loaded', reset: 'idle' }[call]);
        assert.deepEqual(client.ends(), [], 'the run reported a last state although the call ended it');
        client.states = [];
        await sleep(quiet);
        assert.equal(client.seen(), 'none');
      }
      engine.dispose();
    },
  })),
  {
    name: 'state() never answers "running" for a run that has reported its end',
    check: async (make, quiet) => {
      const client = new Client(make());
      const { engine } = client;
      for (let i = 0; i < 3; i++) {
        await client.open(PROGRAMS.brief);
        await engine.run();
        const s = await engine.state();
        if (client.ends().length) assert.equal(s.state, 'finished');
        await client.end('finished', quiet);
      }
      engine.dispose();
    },
  },
  {
    name: 'restart() and dispose() reject what has no answer',
    check: async (make, quiet) => {
      const client = new Client(make());
      const { engine } = client;
      await client.open(PROGRAMS.endless);
      const waiting = [engine.assemble(PROGRAMS.brief), engine.state(), engine.memory(0, 1)];
      const refused = Promise.all(waiting.map((request) => refusal(request, 'stopped')));
      engine.restart();
      await refused;
      await client.phase('ready');
      await client.open(PROGRAMS.brief);
      await engine.run();
      await client.end('finished', quiet);

      await client.open(PROGRAMS.endless);
      await engine.run();
      const last = refusal(engine.state(), 'stopped');
      engine.dispose();
      await last;
      await refusal(engine.state(), 'stopped');
      const { length } = client.states;
      await sleep(quiet);
      assert.equal(client.states.length, length, 'a state arrived after dispose()');
    },
  },
];
