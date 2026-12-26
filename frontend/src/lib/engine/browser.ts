import type { AssembleResult, ConfigPatch, PipelineState, SimState } from '../types';
import { EngineError, type DisassembleResult, type Engine, type EngineEvents, type EngineStatus, type MemoryWindow } from './types';

/** What scripts/copy-engine.mjs wrote into public/engine: two directories, and how many bytes the worker reports as it downloads. */
export interface EngineFiles { pyodide: string; core: string; bytes: number }

type Message = { loaded: number } | { ready: true } | { id: number; answer: string } | { state: string } | { failed: string };
interface Pending { resolve: (body: unknown) => void; reject: (e: EngineError) => void }

/** How long the worker may say nothing, in seconds, before the user hears about it. */
const PATIENCE = { starting: 20, request: 10, run: 5 };

/** The simulator in a Web Worker of this page (worker.mjs). Its messages arrive in the order it sent them. */
export class BrowserEngine implements Engine {
  readonly kind = 'browser';
  private on: EngineEvents | null = null;
  private worker: Worker | null = null;
  private status: EngineStatus = { phase: 'starting' };
  private ready = false;
  /** Requests without an answer, oldest first: the worker takes them in order. */
  private pending = new Map<number, Pending>();
  /** Messages from before start(), when there is no worker yet. */
  private early: object[] = [];
  private lastId = 0;
  private active: string | null = null;
  /** Runs whose last state arrived, or that a load, reset or pause ended: their states are dropped. */
  private over = new Set<string>();
  private silence: ReturnType<typeof setTimeout> | null = null;

  /** files: null if they were never prepared. base: where the directories are. */
  constructor(private files: EngineFiles | null, private base: string) {}

  start(on: EngineEvents) {
    if (this.on) return;
    this.on = on;
    this.boot();
  }

  restart() {
    this.stop('The simulator was restarted before it answered.');
    this.boot();
  }

  dispose() {
    this.on = null;
    this.stop('The simulator was closed before it answered.');
    this.setStatus({ phase: 'failed', message: 'The simulator was closed.' });
  }

  assemble(source: string) { return this.request<AssembleResult>('assemble', { assembly: source }); }
  disassemble(words: string[]) { return this.request<DisassembleResult>('disassemble', { machine_code: words }); }
  load(r: AssembleResult) {
    return this.ending('load', { machine_code: r.machine_code, data_segment: r.data_segment, entry_point: r.entry_point ?? null });
  }
  step(count = 1) { return this.request<SimState>('step', { count }); }
  stepBack() { return this.request<SimState>('step_back'); }
  pause() { return this.ending('pause'); }
  reset() { return this.ending('reset'); }
  state() { return this.request<SimState>('state'); }
  input(line: string) { return this.request<SimState>('input', { input_data: line }); }
  async setBreakpoints(addresses: number[]) { await this.request('breakpoints', { breakpoints: addresses }); }
  pipeline(cycle: number) { return this.request<PipelineState>('pipeline', { cycle }); }
  memory(addr: number, words: number) { return this.request<MemoryWindow>('memory', { addr: addr >>> 0, words }); }
  setConfig(c: ConfigPatch) { return this.request<SimState & { message?: string }>('config', c); }

  async run() {
    this.active = (await this.request<{ run: string }>('run')).run;
    this.listen();
  }

  private request<T>(op: string, params?: unknown): Promise<T> {
    return new Promise<T>((resolve, reject) => {
      if (!this.worker && this.status.phase !== 'starting') { reject(new EngineError('stopped', 'The simulator is not running.')); return; }
      const id = ++this.lastId;
      this.pending.set(id, { resolve: resolve as Pending['resolve'], reject });
      if (!this.worker) { this.early.push({ id, op, params }); return; }
      this.worker.postMessage({ id, op, params });
      if (!this.silence) this.listen();
    });
  }

  /** A request whose reply is the end of the run in progress. */
  private async ending(op: string, params?: unknown) {
    const s = await this.request<SimState>(op, params);
    if (s.run) this.end(s.run);
    return s;
  }

  private end(run: string) {
    this.over.add(run);
    if (this.active === run) this.active = null;
  }

  // --- The worker ---

  private boot() {
    this.setStatus({ phase: 'starting' });
    if (!this.files) { this.fail('its files are missing; run "npm run engine"'); return; }
    // A worker's own address is what its relative imports start from, but not the page's: make both complete
    const at = (directory: string) => new URL(`${this.base}${directory}/`, window.location.href).href;
    const worker = this.worker = new Worker(`${at(this.files.core)}worker.mjs`, { type: 'module' });
    worker.onmessage = ({ data }: MessageEvent<Message>) => { if (worker === this.worker) this.receive(data); };
    // Only for a worker that cannot be loaded; what goes wrong inside it arrives as a message
    worker.onerror = (e) => { if (worker === this.worker) this.fail(e.message || 'its worker could not be loaded'); };
    worker.postMessage({ pyodide: at(this.files.pyodide) });
    this.early.splice(0).forEach((message) => worker.postMessage(message));
    this.listen();
  }

  private receive(message: Message) {
    if ('failed' in message) { this.fail(message.failed); return; }
    if ('loaded' in message) {
      this.setStatus({ phase: 'starting', loaded: message.loaded, total: this.files?.bytes });
    } else if ('ready' in message) {
      this.ready = true;
      this.setStatus({ phase: 'ready', fresh: true });
    } else {
      if (this.status.phase === 'slow') this.setStatus({ phase: 'ready', fresh: false });
      if ('state' in message) this.deliver(JSON.parse(message.state));
      else this.answer(message.id, JSON.parse(message.answer));
    }
    this.listen();
  }

  private answer(id: number, { status, body }: { status: number; body: { error?: string; errors?: { message: string }[] } }) {
    const request = this.pending.get(id);
    this.pending.delete(id);
    // Many refusals still carry the machine's state; let callers use it.
    if (status < 400 || 'registers' in body) request?.resolve(body);
    else request?.reject(new EngineError('refused', body.error ?? body.errors?.[0]?.message ?? `Request failed (${status})`, status, body));
  }

  private deliver(s: SimState) {
    if (s.run && this.over.has(s.run)) return;
    if (s.run && s.state !== 'running') this.end(s.run);
    this.on?.onState(s);
  }

  /** Waits for the worker's next message, if it owes one, and tells the user if it takes long. */
  private listen() {
    if (this.silence) clearTimeout(this.silence);
    const seconds = !this.ready ? PATIENCE.starting : this.pending.size ? PATIENCE.request : this.active ? PATIENCE.run : 0;
    this.silence = !seconds ? null : setTimeout(() => {
      this.setStatus({ phase: 'slow', message: `The simulator has not answered for ${seconds} seconds. It may still finish. Restarting it keeps your program's text but not how far it ran.` });
    }, seconds * 1000);
  }

  private setStatus(status: EngineStatus) {
    this.status = status;
    this.on?.onStatus(status);
  }

  private fail(reason: string) {
    const what = this.ready ? 'stopped working' : 'could not be loaded';
    this.stop(`The simulator ${what} before it answered.`);
    this.setStatus({ phase: 'failed', message: `The simulator ${what}: ${reason}` });
  }

  /** Ends the worker. Every request without an answer rejects. */
  private stop(message: string) {
    this.worker?.terminate();
    this.worker = null;
    const wasReady = this.ready;
    this.ready = false;
    this.early = [];
    this.active = null;
    if (this.silence) clearTimeout(this.silence);
    this.silence = null;
    const waiting = [...this.pending.values()];
    this.pending.clear();
    waiting.forEach(({ reject }, i) => {
      const error = new EngineError('stopped', message);
      error.begun = wasReady && i === 0;
      reject(error);
    });
  }
}
