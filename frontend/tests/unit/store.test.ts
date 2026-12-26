import { beforeEach, describe, expect, it, vi } from 'vitest';
import { isaOf } from '@/isa';
import { EXAMPLES } from '@/isa/mips32/examples';
import type { AssembleResult } from '@/lib/types';
import { FakeEngine, machine } from './fake-engine';

const DRAFT = 'mips-studio.source.v1', REPLACED = 'mips-studio.replaced.v1', CONFIG = 'mips-studio.config.v1';
const THREE = 'first\nsecond\nthird';

let storage: Map<string, string>;

/** The app as it opens: a store of its own, with what the browser kept and an address. */
async function open({ draft, config, search = '', ready = true }: { draft?: unknown; config?: unknown; search?: string; ready?: boolean } = {}) {
  vi.resetModules();
  const engine = new FakeEngine();
  vi.doMock('@/lib/engine', async () => ({ ...await vi.importActual<object>('@/lib/engine/types'), createEngine: () => engine }));
  if (draft !== undefined) storage.set(DRAFT, typeof draft === 'string' ? draft : JSON.stringify(draft));
  if (config !== undefined) storage.set(CONFIG, JSON.stringify(config));
  vi.stubGlobal('window', { location: { search } });
  const { useStudio, ...rest } = await import('@/lib/store');
  const { EngineError } = await import('@/lib/engine');
  const app = () => useStudio.getState();
  app().init();
  if (ready) engine.status({ phase: 'ready', fresh: true });
  await settled();
  return { ...rest, app, engine, EngineError };
}

/** The app with this program in the editor. */
const openWith = (source: string, breakpoints: number[] = []) =>
  open({ draft: { fileName: 'test.s', source, exampleId: null, breakpoints } });

/** Everything that waits for an answer has had it. */
const settled = async () => { for (let i = 0; i < 30; i++) await Promise.resolve(); };

/** A promise to settle by hand. */
function later<T>() {
  let resolve!: (value: T) => void, reject!: (reason: unknown) => void;
  const promise = new Promise<T>((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}

beforeEach(() => {
  storage = new Map();
  vi.stubGlobal('localStorage', { getItem: (k: string) => storage.get(k) ?? null, setItem: (k: string, v: string) => { storage.set(k, v); } });
  vi.stubGlobal('document', { documentElement: { dataset: {} } });
  vi.useRealTimers();
});

describe('opening the app', () => {
  it('starts with the first example, assembled and not loaded', async () => {
    const { app, engine } = await open();
    expect(app()).toMatchObject({ exampleId: EXAMPLES[0].id, source: EXAMPLES[0].source, assembledFor: EXAMPLES[0].source, loadedFor: null });
    expect(engine.load).not.toHaveBeenCalled();
  });

  it('brings back the draft with its breakpoints', async () => {
    const { app, engine } = await openWith(THREE, [2]);
    expect(app()).toMatchObject({ fileName: 'test.s', source: THREE, breakpoints: [2] });
    expect(engine.setBreakpoints).toHaveBeenLastCalledWith([0x00400004]);
  });

  it('ignores a draft it cannot read', async () => {
    const { app } = await open({ draft: '{"source": ' });
    expect(app().exampleId).toBe(EXAMPLES[0].id);
  });

  it('works in a browser that refuses storage', async () => {
    const refuse = () => { throw new Error('denied'); };
    vi.stubGlobal('localStorage', { getItem: refuse, setItem: refuse });
    const { app } = await open();
    app().setTheme('dark');
    expect(app()).toMatchObject({ theme: 'dark', source: EXAMPLES[0].source });
  });

  it('gives the simulator the saved configuration, and forgets one it refuses', async () => {
    const { engine } = await open({ config: { forwarding: false } });
    expect(engine.setConfig).toHaveBeenCalledWith({ forwarding: false });

    const second = await open({ config: { forwarding: 'maybe' }, ready: false });
    second.engine.setConfig.mockRejectedValueOnce(new second.EngineError('refused', 'forwarding must be true or false'));
    second.engine.status({ phase: 'ready', fresh: true });
    await settled();
    expect(storage.get(CONFIG)).toBe('');
    expect(second.app().notice).toBeNull();
  });
});

describe('editing', () => {
  it('saves the draft at once and assembles after a pause in typing', async () => {
    const { app, engine } = await openWith('first');
    engine.assemble.mockClear();
    vi.useFakeTimers();
    app().setSource('first\nsec');
    app().setSource(THREE);
    expect(JSON.parse(storage.get(DRAFT)!).source).toBe(THREE);
    expect(engine.assemble).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1000);
    expect(engine.assemble.mock.calls).toEqual([[THREE]]);
    expect(app().assembled?.machine_code).toHaveLength(3);
  });

  it('keeps the last good program beside the errors of a new text', async () => {
    const { app } = await openWith(THREE);
    const good = app().assembled;
    app().setSource('first\nbad');
    expect(await app().assemble()).toBeNull();
    expect(app()).toMatchObject({ assembled: good, assembledFor: THREE, problems: [{ line: 2 }] });
  });

  it('takes only the newest text when it changes during assembly', async () => {
    const { app, engine } = await openWith('first');
    const slow = later<AssembleResult>();
    engine.assemble.mockReturnValueOnce(slow.promise);
    app().setSource('bad');
    const answer = app().assemble();
    app().setSource(THREE);
    slow.resolve({ machine_code: [], errors: [{ line: 1, message: 'old' }], data_segment: '', address_map: {} });
    expect((await answer)?.machine_code).toHaveLength(3);
    expect(app()).toMatchObject({ assembledFor: THREE, problems: [] });
  });

  it('starts a new program without breakpoints', async () => {
    const { app } = await openWith(THREE, [2]);
    app().newFile();
    expect(app()).toMatchObject({ fileName: 'untitled.s', exampleId: null, breakpoints: [], loadedFor: null });
    expect(JSON.parse(storage.get(DRAFT)!)).toMatchObject({ fileName: 'untitled.s', breakpoints: [] });
  });

  it('opens an example loaded, with its breakpoints', async () => {
    const { app, engine } = await openWith(THREE);
    const example = EXAMPLES.find((e) => e.breakpoints.length > 0 && e.id !== EXAMPLES[0].id)!;
    app().openExample(example.id);
    await settled();
    expect(app()).toMatchObject({ source: example.source, loadedFor: example.source, breakpoints: example.breakpoints, sim: { state: 'loaded' } });
    expect(engine.setBreakpoints.mock.lastCall?.[0]).toHaveLength(example.breakpoints.length);
  });
});

describe('a program of the user that another one replaces', () => {
  const mine = { fileName: 'test.s', source: THREE, exampleId: null, breakpoints: [2] };
  const kept = () => JSON.parse(storage.get(REPLACED) || 'null');

  it('comes back with its name and breakpoints, after an example and after an empty program', async () => {
    const { app } = await openWith(THREE, [2]);
    for (const replace of [() => app().openExample(EXAMPLES[1].id), () => app().newFile()]) {
      replace();
      await settled();
      expect(app().replaced).toEqual(mine);
      expect(app().source).not.toBe(THREE);
      app().undoReplace();
      await settled();
      expect(app()).toMatchObject({ ...mine, replaced: null, assembledFor: THREE, loadedFor: null });
      expect(JSON.parse(storage.get(DRAFT)!)).toEqual(mine);
      expect(kept()).toBeNull();
    }
  });

  it('is kept while examples are only looked at, and gives way to a newer one', async () => {
    const { app } = await openWith(THREE, [2]);
    app().openExample(EXAMPLES[1].id);
    app().openExample(EXAMPLES[2].id);
    app().newFile();
    expect(app().replaced).toEqual(mine);
    app().openExample(EXAMPLES[1].id);
    app().setSource('first');
    app().openExample(EXAMPLES[2].id);
    expect(app().replaced).toMatchObject({ fileName: EXAMPLES[1].file, source: 'first', exampleId: EXAMPLES[1].id });
  });

  it('changes places with a program written since', async () => {
    const { app } = await openWith(THREE, [2]);
    app().newFile();
    app().setSource('first');
    app().undoReplace();
    expect(app()).toMatchObject({ ...mine, replaced: { fileName: 'untitled.s', source: 'first' } });
    app().undoReplace();
    expect(app()).toMatchObject({ source: 'first', replaced: mine });
  });

  it('is still there after the page is opened again, until it is let go', async () => {
    const first = await openWith(THREE, [2]);
    first.app().openExample(EXAMPLES[1].id);
    const second = await open();
    expect(second.app()).toMatchObject({ exampleId: EXAMPLES[1].id, replaced: mine });
    second.app().forgetReplaced();
    expect((await open()).app().replaced).toBeNull();
  });

  it('is kept when a link opens an example, and is no longer replaced without the link', async () => {
    const linked = await open({ draft: mine, search: `?example=${EXAMPLES[1].id}` });
    expect(linked.app()).toMatchObject({ exampleId: EXAMPLES[1].id, replaced: mine });
    expect((await open()).app()).toMatchObject({ ...mine, replaced: null });
  });

  it('is not an unchanged example, an empty program or nothing at all', async () => {
    const { app } = await open();
    app().openExample(EXAMPLES[1].id);
    app().newFile();
    app().openExample(EXAMPLES[2].id);
    app().setSource(' \n');
    app().newFile();
    expect(app().replaced).toBeNull();
  });

  it('does not stop the app when what was kept cannot be read', async () => {
    for (const damaged of ['{"source": ', '5', '{"fileName": "test.s"}', 'null']) {
      storage.set(REPLACED, damaged);
      expect((await open()).app()).toMatchObject({ replaced: null, exampleId: EXAMPLES[0].id });
    }
  });
});

describe('stepping', () => {
  it('loads the program first, and only once', async () => {
    const { app, engine } = await openWith(THREE);
    await app().step();
    await app().step();
    expect(engine.load).toHaveBeenCalledTimes(1);
    expect(app()).toMatchObject({ loadedFor: THREE, busy: false, sim: { steps: 2, state: 'paused' }, prev: { steps: 1 } });
  });

  it('loads again after an edit', async () => {
    const { app, engine } = await openWith(THREE);
    await app().step();
    app().setSource('first\nsecond');
    await app().step();
    expect(engine.load).toHaveBeenCalledTimes(2);
    expect(app()).toMatchObject({ loadedFor: 'first\nsecond', sim: { steps: 1 } });
  });

  it('says so at the end of the program, and can go back', async () => {
    const { app, engine } = await openWith('only');
    await app().step();
    expect(app().sim?.state).toBe('finished');
    await app().step();
    expect(engine.step).toHaveBeenCalledTimes(1);
    expect(app()).toMatchObject({ busy: false, notice: { kind: 'info', text: expect.stringContaining('has ended') } });
    await app().stepBack();
    expect(app()).toMatchObject({ sim: { steps: 0, state: 'paused' }, notice: null });
  });

  it('points at the errors instead of running', async () => {
    const { app, engine } = await openWith('bad\nbad');
    await app().step();
    expect(engine.load).not.toHaveBeenCalled();
    expect(app()).toMatchObject({ busy: false, notice: { kind: 'error', text: 'Fix the 2 errors in the editor before running.' } });
  });

  it('shows the console instead when the program waits for input', async () => {
    const { app, engine } = await openWith(THREE);
    await app().step();
    engine.report({ state: 'input_wait', input_kind: 'int' });
    expect(app().inspector).toBe('console');
    app().setInspector('stack');
    await app().step();
    expect(engine.step).toHaveBeenCalledTimes(1);
    expect(app()).toMatchObject({ busy: false, inspector: 'console' });
    await app().provideInput('5');
    expect(engine.input).toHaveBeenCalledWith('5');
    expect(app().sim).toMatchObject({ steps: 2, state: 'paused' });
  });

  it('does one thing at a time', async () => {
    const { app, engine } = await openWith(THREE);
    await Promise.all([app().step(), app().step(), app().run()]);
    expect(engine.step).toHaveBeenCalledTimes(1);
    expect(engine.run).not.toHaveBeenCalled();
  });

  it('does nothing during a run, or back without a program', async () => {
    const { app, engine } = await openWith(THREE);
    await app().stepBack();
    await app().run();
    await app().step();
    await app().stepBack();
    expect(engine.step).not.toHaveBeenCalled();
    expect(engine.stepBack).not.toHaveBeenCalled();
    expect(app()).toMatchObject({ busy: false, notice: null, sim: { state: 'running' } });
  });

  it('takes a state without an instruction set for MIPS32, and none of one it does not know', async () => {
    const { app, engine } = await openWith(THREE);
    await app().step();
    expect(app()).toMatchObject({ isa: 'mips32', sim: { steps: 1 }, notice: null });
    engine.step.mockResolvedValueOnce(machine({ isa: 'z80', state: 'paused', steps: 2 }));
    await app().step();
    expect(app()).toMatchObject({ isa: 'mips32', busy: false, sim: { steps: 1 }, notice: { kind: 'error', text: 'This page does not know the instruction set "z80".' } });
  });

  it('shows why the simulator refused', async () => {
    const { app, engine, EngineError } = await openWith(THREE);
    engine.step.mockRejectedValueOnce(new EngineError('refused', 'Not now'));
    await app().step();
    expect(app()).toMatchObject({ busy: false, notice: { kind: 'error', text: 'Not now' } });
  });
});

describe('running', () => {
  it('runs until the simulator reports how it stopped', async () => {
    const { app, engine } = await openWith(THREE, [2]);
    await app().run();
    expect(engine.setBreakpoints).toHaveBeenLastCalledWith([0x00400004]);
    expect(app()).toMatchObject({ busy: false, sim: { state: 'running' } });
    engine.report({ state: 'paused', steps: 1 });
    expect(app()).toMatchObject({ sim: { state: 'paused', steps: 1 }, notice: null });
  });

  it('starts over when the program has ended', async () => {
    const { app, engine } = await openWith('only');
    await app().step();
    await app().run();
    expect(engine.load).toHaveBeenCalledTimes(2);
    expect(app().sim).toMatchObject({ state: 'running', steps: 0 });
  });

  it('is not running if the run could not start', async () => {
    const { app, engine, EngineError } = await openWith(THREE);
    engine.run.mockRejectedValueOnce(new EngineError('unreachable', 'No answer'));
    await app().run();
    expect(app()).toMatchObject({ busy: false, sim: { state: 'loaded' }, notice: { text: 'No answer', offline: true } });
  });

  it('shows what stopped it: an error, or a message with a pause', async () => {
    const { app, engine } = await openWith(THREE);
    await app().run();
    engine.report({ state: 'paused', error: 'Paused after 1,000,000 instructions.' });
    expect(app().notice).toEqual({ kind: 'info', text: 'Paused after 1,000,000 instructions.' });
    app().dismissNotice();
    engine.report({ state: 'paused' }); // the same message does not come back
    expect(app().notice).toBeNull();
    engine.report({ state: 'error', error: 'Address error' });
    expect(app().notice).toEqual({ kind: 'error', text: 'Address error' });
  });

  it('marks new output as unread until the console is open', async () => {
    const { app, engine } = await openWith(THREE);
    await app().run();
    engine.report({ output: 'Hello' });
    expect(app().consoleUnread).toBe(true);
    app().setInspector('console');
    expect(app().consoleUnread).toBe(false);
    engine.report({ output: 'Hello, Ada' });
    expect(app().consoleUnread).toBe(false);
    app().setInspector('registers');
    engine.report({ output: 'Ada!', output_dropped: 7 }); // the console dropped its oldest text
    expect(app().consoleUnread).toBe(true);
  });

  it('says why the simulator could not load a program', async () => {
    const { app, engine, EngineError } = await openWith(THREE);
    engine.load.mockRejectedValueOnce(new EngineError('refused', 'The data does not fit'));
    await app().run();
    expect(engine.run).not.toHaveBeenCalled();
    expect(app()).toMatchObject({ busy: false, loadedFor: null, notice: { kind: 'error', text: 'The data does not fit' } });
  });
});

describe('changing the program during a run', () => {
  it('ends the run, whose program is gone from the editor', async () => {
    const { app, engine, isLive } = await openWith(THREE);
    await app().run();
    engine.report({ steps: 1 });
    expect(isLive(app())).toBe(true);
    app().setSource(`${THREE} #`);
    await settled();
    expect(engine.pause).toHaveBeenCalledTimes(1);
    expect(isLive(app())).toBe(false);
    app().setSource(THREE); // undone: the machine is where the edit stopped it
    expect(isLive(app())).toBe(true);
    expect(app().sim).toMatchObject({ state: 'paused', steps: 1 });
  });

  it('ends it for a new program too', async () => {
    const { app, engine } = await openWith(THREE);
    await app().run();
    app().newFile();
    await settled();
    expect(engine.pause).toHaveBeenCalledTimes(1);
  });

  it('leaves a stopped program alone', async () => {
    const { app, engine } = await openWith(THREE);
    await app().step();
    app().setSource('first');
    await settled();
    expect(engine.pause).not.toHaveBeenCalled();
  });
});

describe('breakpoints', () => {
  it('stop at the first instruction of their line', async () => {
    const { app, engine } = await openWith('first\nla two words\nthird');
    app().toggleBreakpoint(3);
    app().toggleBreakpoint(2);
    await settled();
    expect(app().breakpoints).toEqual([2, 3]);
    expect(engine.setBreakpoints).toHaveBeenLastCalledWith([0x00400004, 0x0040000c]);
    app().toggleBreakpoint(3);
    await settled();
    expect(engine.setBreakpoints).toHaveBeenLastCalledWith([0x00400004]);
    expect(JSON.parse(storage.get(DRAFT)!).breakpoints).toEqual([2]);
  });

  it('move with their lines, and stop there', async () => {
    const { app, engine } = await openWith(THREE, [2]);
    app().setSource(`\n${THREE}`, [3]);
    expect(app().breakpoints).toEqual([3]);
    expect(JSON.parse(storage.get(DRAFT)!).breakpoints).toEqual([3]);
    await app().run();
    expect(engine.setBreakpoints).toHaveBeenLastCalledWith([0x00400004]);
  });

  it('on a line without an instruction stop nothing', async () => {
    const { app, engine } = await openWith('first\n\nthird');
    app().toggleBreakpoint(2);
    await settled();
    expect(engine.setBreakpoints).toHaveBeenLastCalledWith([]);
  });
});

describe('the configuration', () => {
  it('is saved as the simulator took it, with its message shown', async () => {
    const { app, engine } = await openWith(THREE);
    engine.setConfig.mockResolvedValueOnce({ ...machine({ config: { forwarding: false } as never }), message: 'Timed from here on.' });
    await app().setConfig({ forwarding: false });
    expect(JSON.parse(storage.get(CONFIG)!)).toEqual({ forwarding: false });
    expect(app()).toMatchObject({ applying: false, notice: { kind: 'info', text: 'Timed from here on.' }, sim: { config: { forwarding: false } } });
    expect(app().sim).not.toHaveProperty('message');
  });

  it('goes to the simulator as the part that changed, and is saved whole', async () => {
    const { app, engine } = await openWith(THREE);
    const l1d = { size: 4096, block: 16, assoc: 2, write_policy: 'write-back', replacement: 'lru', miss_penalty: 20 };
    engine.setConfig.mockResolvedValueOnce(machine({ config: { l1d } as never }));
    await app().setConfig({ l1d: { miss_penalty: 20 } });
    expect(engine.setConfig).toHaveBeenLastCalledWith({ l1d: { miss_penalty: 20 } });
    expect(JSON.parse(storage.get(CONFIG)!)).toEqual({ l1d });
  });

  it('stays as it was when the simulator refuses a value', async () => {
    const { app, engine, EngineError } = await openWith(THREE);
    engine.current = machine({ config: { ex_cycles: { multiply: 4, divide: 10 } } as never });
    await app().setConfig({});
    engine.setConfig.mockRejectedValueOnce(new EngineError('refused', 'between 1 and 100'));
    await app().setConfig({ ex_cycles: { multiply: 0 } });
    expect(app()).toMatchObject({ notice: { kind: 'error', text: 'between 1 and 100' }, sim: { config: { ex_cycles: { multiply: 4, divide: 10 } } } });
    expect(JSON.parse(storage.get(CONFIG)!)).toEqual({ ex_cycles: { multiply: 4, divide: 10 } });
  });

  it('says that it is being applied only when that takes long', async () => {
    const { app, engine } = await openWith(THREE);
    vi.useFakeTimers();
    const slow = later<ReturnType<typeof machine>>();
    engine.setConfig.mockReturnValueOnce(slow.promise);
    const done = app().setConfig({ predictor: '2bit' });
    await vi.advanceTimersByTimeAsync(200);
    expect(app().applying).toBe(false);
    await vi.advanceTimersByTimeAsync(200);
    expect(app().applying).toBe(true);
    slow.resolve(machine());
    await done;
    expect(app().applying).toBe(false);
    await app().setConfig({ predictor: '1bit' }); // a quick one
    await vi.advanceTimersByTimeAsync(1000);
    expect(app().applying).toBe(false);
  });
});

describe('when the simulator goes away', () => {
  it('drops the machine if the simulator stopped, and loads again afterwards', async () => {
    const { app, engine } = await openWith(THREE, [2]);
    await app().step();
    engine.status({ phase: 'failed', message: 'The simulator stopped.' });
    expect(app()).toMatchObject({ sim: null, loadedFor: null, engineStatus: { phase: 'failed' } });
    app().restartEngine();
    expect(engine.restart).toHaveBeenCalled();
    engine.current = machine();
    engine.setBreakpoints.mockClear();
    engine.status({ phase: 'ready', fresh: true });
    await settled();
    expect(engine.setBreakpoints).toHaveBeenLastCalledWith([0x00400004]);
    await app().step();
    expect(engine.load).toHaveBeenCalledTimes(2);
    expect(app().sim?.steps).toBe(1);
  });

  it('keeps the machine while a server is out of reach, and takes the notice away when it is back', async () => {
    const { app, engine } = await openWith(THREE);
    await app().step();
    engine.status({ phase: 'offline', message: 'Cannot reach the simulator' });
    expect(app()).toMatchObject({ sim: { steps: 1 }, notice: { offline: true } });
    engine.status({ phase: 'ready', fresh: false });
    await settled();
    expect(app()).toMatchObject({ sim: { steps: 1 }, loadedFor: THREE, notice: null });
  });

  it('does not assemble the text again that it was stopped on, until asked', async () => {
    const { app, engine, EngineError, isStuckOn } = await openWith('first');
    const stopped = Object.assign(new EngineError('stopped', 'Stopped'), { begun: true });
    engine.assemble.mockRejectedValueOnce(stopped);
    app().setSource(THREE);
    await app().assemble();
    expect(app().notice).toBeNull(); // the status of the engine says that it stopped
    engine.assemble.mockClear();
    engine.status({ phase: 'ready', fresh: true });
    await settled();
    expect(engine.assemble).not.toHaveBeenCalled();
    expect(app().notice).toMatchObject({ kind: 'info', text: expect.stringContaining('has not tried again') });
    expect(isStuckOn(THREE)).toBe(true); // so Convert leaves it alone too
    expect(isStuckOn('first')).toBe(false);
    await app().run();
    expect(engine.assemble).toHaveBeenCalledWith(THREE);
    expect(app().sim?.state).toBe('running');
    expect(isStuckOn(THREE)).toBe(false);
  });
});

describe('links', () => {
  const example = EXAMPLES[1];

  it('open an example at a step, on a tab', async () => {
    const { app, engine } = await open({ search: `?example=${example.id}&step=5&tab=stack` });
    expect(engine.step).toHaveBeenCalledWith(5);
    expect(app()).toMatchObject({ exampleId: example.id, loadedFor: example.source, inspector: 'stack', sim: { steps: 5 } });
  });

  it('answer the program\'s questions on the way', async () => {
    const { app, engine } = await open({ ready: false });
    engine.step.mockImplementationOnce(async () => engine.current = { ...engine.current, steps: 2, state: 'input_wait' });
    await app().openLink(new URLSearchParams(`example=${example.id}&step=6&input=41`));
    expect(engine.input).toHaveBeenCalledWith('41');
    expect(app().sim).toMatchObject({ steps: 6, state: 'paused' });
  });

  it('stop at a question without an answer, with the console open', async () => {
    const { app, engine } = await open({ ready: false });
    engine.step.mockImplementationOnce(async () => engine.current = { ...engine.current, steps: 2, state: 'input_wait' });
    await app().openLink(new URLSearchParams(`example=${example.id}&step=6&tab=stack`));
    expect(app()).toMatchObject({ inspector: 'console', sim: { steps: 2, state: 'input_wait' } });
  });

  it('keep the run controls waiting until the program is in place', async () => {
    const { app, engine } = await open({ ready: false });
    const slow = later<ReturnType<typeof machine>>();
    engine.step.mockReturnValueOnce(slow.promise);
    const done = app().openLink(new URLSearchParams(`example=${example.id}&step=6`));
    await settled();
    expect(app().busy).toBe(true);
    await app().step();
    expect(engine.step).toHaveBeenCalledTimes(1);
    slow.resolve({ ...engine.current, steps: 6, state: 'paused' });
    await done;
    expect(app()).toMatchObject({ busy: false, sim: { steps: 6 } });
  });

  it('give way to another program', async () => {
    const { app, engine } = await open({ ready: false });
    const slow = later<ReturnType<typeof machine>>();
    engine.step.mockReturnValueOnce(slow.promise);
    const done = app().openLink(new URLSearchParams(`example=${example.id}&step=6&tab=stack`));
    await settled();
    app().openExample(EXAMPLES[2].id);
    await settled();
    slow.resolve({ ...engine.current, steps: 6, state: 'paused' });
    await done;
    expect(app()).toMatchObject({ busy: false, inspector: 'registers', loadedFor: EXAMPLES[2].source, sim: { steps: 0, state: 'loaded' } });
  });

  it('opens the tab it names, also one that only this instruction set has', async () => {
    for (const tab of ['registers', 'stack', 'memory', 'console', 'fpu', 'cp0']) { // ids that are in links
      const { app, TABS } = await open({ search: `?example=${example.id}&tab=${tab}` });
      expect(app().inspector).toBe(tab);
      const ids = [...TABS, ...isaOf(app().isa).panels].map((t) => t.id);
      expect(ids.filter((id) => id === tab)).toHaveLength(1);
    }
  });

  it('go no further than 5,000 steps, and ignore steps, tabs and examples that make no sense', async () => {
    const far = await open({ search: `?example=${example.id}&step=9999999` });
    expect(far.engine.step.mock.calls[0]).toEqual([5000]);
    const odd = await open({ search: `?example=${example.id}&step=soon&tab=secrets` });
    expect(odd.engine.step).not.toHaveBeenCalled();
    expect(odd.app()).toMatchObject({ inspector: 'registers', sim: { state: 'loaded' } });
    const unknown = await open({ search: '?example=nothing' });
    expect(unknown.app()).toMatchObject({ exampleId: EXAMPLES[0].id, loadedFor: null });
  });
});

describe('what the last step changed', () => {
  it('is what the simulator says, with the old values', async () => {
    const { changedRegisters } = await open();
    const sim = machine({ last_change: { registers: [8, 9], old_registers: { 8: 3 } } });
    const before = machine({ registers: Array.from({ length: 32 }, (_, n) => n) });
    expect([...changedRegisters(sim, before)]).toEqual([[8, 3], [9, 9]]);
  });

  it('is the difference of two states if the simulator does not say', async () => {
    const { changedRegisters } = await open();
    const before = machine(), after = machine({ registers: before.registers.map((v, n) => (n === 4 ? 7 : v)) });
    expect([...changedRegisters(after, before)]).toEqual([[4, 0]]);
    expect(changedRegisters(after, null).size).toBe(0);
    expect(changedRegisters(null, null).size).toBe(0);
  });
});
