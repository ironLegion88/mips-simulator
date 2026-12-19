'use client';

import { create } from 'zustand';
import { api, ApiError, connectSocket, socketConnected } from './api';
import { EXAMPLES } from './examples';
import { TEXT_BASE } from './format';
import type { AsmProblem, AssembleResult, SimConfig, SimState } from './types';

export type InspectorTab = 'registers' | 'stack' | 'memory' | 'console' | 'fpu' | 'cp0';
export type Theme = 'light' | 'dark';

interface Store {
  fileName: string;
  source: string;
  exampleId: string | null;

  assembled: AssembleResult | null;
  assembledFor: string | null;
  problems: AsmProblem[];
  loadedFor: string | null;

  sim: SimState | null;
  prev: SimState | null;
  changeTick: number;

  breakpoints: number[];
  connected: boolean | null;
  busy: boolean;
  /** `offline` marks the "can't reach the simulator" notice, which only a reply from the backend clears. */
  notice: { kind: 'error' | 'info'; text: string; offline?: boolean } | null;
  consoleUnread: boolean;

  theme: Theme;
  inspector: InspectorTab;

  init: () => void;
  setSource: (text: string) => void;
  openExample: (id: string) => void;
  newFile: () => void;
  assemble: () => Promise<AssembleResult | null>;
  ensureLoaded: () => Promise<boolean>;
  step: () => Promise<void>;
  stepBack: () => Promise<void>;
  run: () => Promise<void>;
  pause: () => Promise<void>;
  reset: () => Promise<void>;
  provideInput: (value: string) => Promise<void>;
  toggleBreakpoint: (line: number) => void;
  setConfig: (c: Partial<SimConfig>) => Promise<void>;
  setTheme: (t: Theme) => void;
  setInspector: (t: InspectorTab) => void;
  dismissNotice: () => void;
  openLink: (p: URLSearchParams) => Promise<void>;
}

const SOURCE_KEY = 'mips-studio.source.v1';
const THEME_KEY = 'mips-studio.theme';
const safeGet = (k: string) => { try { return localStorage.getItem(k); } catch { return null; } };
const safeSet = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* storage unavailable */ } };

let assembleTimer: ReturnType<typeof setTimeout> | null = null;
/** When the last state pushed over the socket arrived; a run streams one about every 50 ms. */
let lastPush = 0;
/** How long a run may go without a socket update before the store asks the server directly. */
const PUSH_SILENCE_MS = 1500;
const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
/** Set when the socket goes down, so its next connect re-syncs with a backend that may have restarted. */
let socketLost = false;
/** A request that never reached the backend, as opposed to one the backend answered with an error. */
const unreachable = (e: unknown) => e instanceof ApiError && e.status === undefined;

export const lineForAddress = (r: AssembleResult | null, addr: number): number | null => {
  if (!r) return null;
  const v = r.address_map[String(addr >>> 0)];
  return typeof v === 'number' ? v : null;
};

export const addressesForLine = (r: AssembleResult | null, line: number): number[] =>
  r ? Object.entries(r.address_map).filter(([, l]) => l === line).map(([a]) => Number(a)) : [];

export const wordAt = (r: AssembleResult | null, addr: number): number | null => {
  if (!r) return null;
  const i = ((addr >>> 0) - TEXT_BASE) / 4;
  const w = r.machine_code[i];
  return w ? parseInt(w.hex, 16) >>> 0 : null;
};

export const useStudio = create<Store>((set, get) => {
  const fail = (e: unknown) => set({
    busy: false,
    notice: { kind: 'error', text: e instanceof ApiError || e instanceof Error ? e.message : String(e), offline: unreachable(e) || undefined },
    ...(unreachable(e) ? { connected: false } : {}),
  });
  const clearOffline = () => { if (get().notice?.offline) set({ notice: null }); };

  const accept = (s: SimState) => {
    const before = get().sim;
    const outputGrew = (s.output?.length ?? 0) > (before?.output?.length ?? 0);
    // A paused state can carry a message too (the run's step limit); show each new one once.
    const fresh = s.error && s.error !== before?.error ? s.error : null;
    set({
      prev: before,
      sim: s,
      changeTick: get().changeTick + 1,
      consoleUnread: get().consoleUnread || (outputGrew && get().inspector !== 'console'),
      inspector: s.state === 'input_wait' ? 'console' : get().inspector,
      notice: s.state === 'error' && s.error ? { kind: 'error', text: s.error }
        : s.state === 'paused' && fresh ? { kind: 'info', text: fresh }
        : get().notice,
    });
  };

  const syncBreakpoints = async () => {
    const { assembled, breakpoints } = get();
    if (!assembled) return;
    const addrs = breakpoints.flatMap((l) => addressesForLine(assembled, l).slice(0, 1));
    try { await api.breakpoints(addrs); } catch { /* reported by the next call */ }
  };

  /** Keeps a run from looking stuck: if socket updates stop (no socket, or it dropped), poll the state until the run ends. */
  const watchRun = async () => {
    let delay = 400;
    let reported = false;
    while (get().sim?.state === 'running') {
      await sleep(delay);
      if (get().sim?.state !== 'running') return;
      if (socketConnected() && Date.now() - lastPush < PUSH_SILENCE_MS) continue;
      try {
        accept(await api.state());
        if (reported) clearOffline();
        reported = false;
      } catch (e) {
        if (!reported) fail(e); // say so once, then keep trying quietly
        reported = true;
      }
      delay = Math.min(Math.round(delay * 1.5), 2000);
    }
  };

  /** After the socket reconnects: a restarted backend holds no program or breakpoints, so take its state as it is. */
  const resync = async () => {
    try {
      const s = await api.state();
      set({ sim: s, prev: null, changeTick: get().changeTick + 1, connected: true, loadedFor: s.state === 'idle' ? null : get().loadedFor });
      clearOffline();
      await get().assemble();
      await syncBreakpoints();
    } catch { /* still unreachable; the next connect tries again */ }
  };

  /** Loads an assembled program. A rejected load comes back as a state with `state: 'error'`, not a thrown error. */
  const loadProgram = async (r: AssembleResult, source: string): Promise<boolean> => {
    const s = await api.load(r);
    if (s.state === 'error') {
      set({ loadedFor: null, prev: null, sim: s, changeTick: get().changeTick + 1, notice: { kind: 'error', text: s.error ?? 'The simulator could not load the program.' } });
      return false;
    }
    set({ loadedFor: source, prev: null, sim: s, changeTick: get().changeTick + 1, notice: null, consoleUnread: false });
    await syncBreakpoints();
    return true;
  };

  return {
    fileName: 'factorial.s',
    source: EXAMPLES[0].source,
    exampleId: EXAMPLES[0].id,
    assembled: null, assembledFor: null, problems: [], loadedFor: null,
    sim: null, prev: null, changeTick: 0,
    breakpoints: [], connected: null, busy: false, notice: null, consoleUnread: false,
    theme: 'light', inspector: 'registers',

    init: () => {
      const saved = safeGet(SOURCE_KEY);
      if (saved) {
        try {
          const p = JSON.parse(saved) as { fileName: string; source: string; exampleId: string | null; breakpoints: number[] };
          set({ fileName: p.fileName, source: p.source, exampleId: p.exampleId, breakpoints: p.breakpoints ?? [] });
        } catch { /* ignore corrupt draft */ }
      }
      const theme = (document.documentElement.dataset.theme as Theme) || 'light';
      set({ theme });
      connectSocket((s) => { lastPush = Date.now(); accept(s); }, (c) => {
        set({ connected: c });
        if (!c) socketLost = true;
        else if (socketLost) { socketLost = false; void resync(); }
      });
      const link = new URLSearchParams(window.location.search);
      if (link.get('example')) { void get().openLink(link); return; }
      api.state().then((s) => set({ sim: s, connected: true })).catch(() => set({ connected: false }));
      void get().assemble();
    },

    setSource: (text) => {
      set({ source: text });
      const { fileName, exampleId, breakpoints } = get();
      safeSet(SOURCE_KEY, JSON.stringify({ fileName, source: text, exampleId, breakpoints }));
      if (assembleTimer) clearTimeout(assembleTimer);
      assembleTimer = setTimeout(() => { void get().assemble(); }, 450);
    },

    openExample: (id) => {
      const ex = EXAMPLES.find((e) => e.id === id);
      if (!ex) return;
      set({ fileName: ex.file, source: ex.source, exampleId: ex.id, breakpoints: ex.breakpoints ?? [], loadedFor: null, notice: null });
      safeSet(SOURCE_KEY, JSON.stringify({ fileName: ex.file, source: ex.source, exampleId: ex.id, breakpoints: ex.breakpoints ?? [] }));
      void get().assemble().then(() => get().reset());
    },

    newFile: () => {
      const src = '# untitled.s\n.text\nmain:\n    \n    li    $v0, 10\n    syscall\n';
      set({ fileName: 'untitled.s', source: src, exampleId: null, breakpoints: [], loadedFor: null });
      safeSet(SOURCE_KEY, JSON.stringify({ fileName: 'untitled.s', source: src, exampleId: null, breakpoints: [] }));
      void get().assemble();
    },

    assemble: async () => {
      const source = get().source;
      try {
        const r = await api.assemble(source);
        if (get().source !== source) return null; // a newer edit is on its way
        set({ assembled: r.errors.length ? get().assembled : r, assembledFor: r.errors.length ? get().assembledFor : source, problems: r.errors, connected: true });
        clearOffline();
        return r.errors.length ? null : r;
      } catch (e) {
        set({ connected: false });
        if (unreachable(e)) set({ notice: { kind: 'error', text: (e as ApiError).message, offline: true } });
        return null;
      }
    },

    ensureLoaded: async () => {
      const { source, loadedFor, sim } = get();
      if (loadedFor === source && sim && sim.state !== 'idle') return true;
      let r = get().assembledFor === source ? get().assembled : null;
      if (!r) r = await get().assemble();
      if (!r) {
        if (get().notice?.offline) return false; // assemble() already said the simulator can't be reached
        set({ notice: { kind: 'error', text: get().problems.length ? `Fix ${get().problems.length === 1 ? 'the error' : `the ${get().problems.length} errors`} in the editor before running.` : 'The program could not be assembled.' } });
        return false;
      }
      try { return await loadProgram(r, source); } catch (e) { fail(e); return false; }
    },

    step: async () => {
      if (get().busy) return;
      set({ busy: true });
      try {
        if (!(await get().ensureLoaded())) { set({ busy: false }); return; }
        const st = get().sim?.state;
        if (st === 'finished' || st === 'error') { set({ busy: false, notice: { kind: 'info', text: 'The program has ended. Reset to run it again, or step back to look around.' } }); return; }
        if (st === 'input_wait') { set({ busy: false, inspector: 'console' }); return; }
        if (get().notice?.kind === 'info') set({ notice: null });
        accept(await api.step());
      } catch (e) { fail(e); }
      set({ busy: false });
    },

    stepBack: async () => {
      if (get().busy) return;
      set({ busy: true });
      try { accept(await api.stepBack()); } catch (e) { fail(e); }
      set({ busy: false });
    },

    run: async () => {
      if (get().busy) return;
      set({ busy: true });
      try {
        if (!(await get().ensureLoaded())) { set({ busy: false }); return; }
        const st = get().sim?.state;
        if (st === 'finished' || st === 'error') {
          await get().reset();
          if (!(await get().ensureLoaded())) { set({ busy: false }); return; }
        }
        if (get().sim?.state === 'input_wait') { set({ busy: false, inspector: 'console' }); return; }
        const s = get().sim;
        if (s) set({ sim: { ...s, state: 'running', error: null }, notice: get().notice?.kind === 'info' ? null : get().notice });
        try { await api.run(); } catch (e) {
          if (s && get().sim?.state === 'running') set({ sim: s }); // the run never started
          throw e;
        }
        void watchRun();
      } catch (e) { fail(e); }
      set({ busy: false });
    },

    pause: async () => {
      try { accept(await api.pause()); } catch (e) { fail(e); }
    },

    reset: async () => {
      try {
        const r = get().assembledFor === get().source ? get().assembled : await get().assemble();
        if (r) {
          await loadProgram(r, get().source);
        } else {
          accept(await api.reset());
        }
      } catch (e) { fail(e); }
    },

    provideInput: async (value) => {
      try { accept(await api.input(value)); } catch (e) { fail(e); }
    },

    toggleBreakpoint: (line) => {
      const has = get().breakpoints.includes(line);
      const breakpoints = has ? get().breakpoints.filter((l) => l !== line) : [...get().breakpoints, line].sort((a, b) => a - b);
      set({ breakpoints });
      const { fileName, source, exampleId } = get();
      safeSet(SOURCE_KEY, JSON.stringify({ fileName, source, exampleId, breakpoints }));
      void syncBreakpoints();
    },

    setConfig: async (c) => {
      try {
        const r = await api.setConfig(c);
        const s = await api.state();
        accept(s);
        if (r.message) set({ notice: { kind: 'info', text: r.message } });
      } catch (e) { fail(e); }
    },

    setTheme: (t) => {
      document.documentElement.dataset.theme = t;
      safeSet(THEME_KEY, t);
      set({ theme: t });
    },

    setInspector: (t) => set({ inspector: t, consoleUnread: t === 'console' ? false : get().consoleUnread }),
    dismissNotice: () => set({ notice: null }),

    /** Deep link: ?example=factorial&step=22&input=5&tab=stack opens an example already stepped to a point. */
    openLink: async (p) => {
      const ex = EXAMPLES.find((e) => e.id === p.get('example'));
      if (!ex) return;
      set({ fileName: ex.file, source: ex.source, exampleId: ex.id, breakpoints: ex.breakpoints ?? [], loadedFor: null });
      const r = await get().assemble();
      if (!r) return;
      try {
        if (!(await loadProgram(r, ex.source))) return;
        const s = get().sim as SimState;
        const inputs = (p.get('input') ?? '').split(',').filter((v) => v.length);
        const steps = Math.min(5000, Math.max(0, Number(p.get('step') ?? 0) || 0));
        let cur = s;
        for (let i = 0; i < steps; i++) {
          if (cur.state === 'input_wait') {
            const v = inputs.shift();
            if (v === undefined) break;
            const prevState = cur;
            cur = await api.input(v);
            set({ prev: prevState, sim: cur });
          }
          if (cur.state === 'finished' || cur.state === 'error') break;
          const before = cur;
          cur = await api.step();
          set({ prev: before, sim: cur, changeTick: get().changeTick + 1 });
        }
        const tab = p.get('tab') as InspectorTab | null;
        if (tab && ['registers', 'stack', 'memory', 'console', 'fpu', 'cp0'].includes(tab)) set({ inspector: tab });
        if (cur.state === 'input_wait') set({ inspector: 'console' });
      } catch (e) { fail(e); }
    },
  };
});

/** Registers written by the most recent step, from the server when it says, otherwise by diff. */
export function changedRegisters(sim: SimState | null, prev: SimState | null): Map<number, number> {
  const out = new Map<number, number>();
  if (!sim) return out;
  const lc = sim.last_change;
  if (lc?.registers) {
    lc.registers.forEach((n) => out.set(n, lc.old_registers?.[String(n)] ?? prev?.registers?.[n] ?? 0));
    return out;
  }
  if (!prev) return out;
  sim.registers.forEach((v, i) => { if (prev.registers[i] !== v) out.set(i, prev.registers[i]); });
  return out;
}
