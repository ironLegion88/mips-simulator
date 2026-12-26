import type { Socket } from 'socket.io-client';
import type { AssembleResult, ConfigPatch, PipelineState, SimState } from '../types';
import { EngineError, type DisassembleResult, type Engine, type EngineEvents, type EngineStatus, type MemoryWindow } from './types';

/** How long a run may push nothing before the server is asked for its state; it pushes about every 50 ms. */
const PUSH_SILENCE_MS = 1500;
/** How often an unreachable server is tried again. */
const RETRY_MS = 3000;
const STATE = '/simulate/state';
const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/** The simulator in the Python server: REST requests, and a socket for the states of a run. */
export class HttpEngine implements Engine {
  readonly kind = 'http';
  private on: EngineEvents | null = null;
  private socket: Socket | null = null;
  private socketLost = false;
  private lastPush = 0;
  private phase: EngineStatus['phase'] = 'starting';
  private retry: ReturnType<typeof setTimeout> | null = null;
  /** Requests go out one at a time, each after the reply to the one before. */
  private queue: Promise<unknown> = Promise.resolve();
  private stop = new AbortController();
  /** The run in progress, as far as this client knows, whoever started it. */
  private active: string | null = null;
  /**
   * Runs that are over for this client: their last state arrived, or a load, reset or pause ended them.
   * Replies and pushed states travel separately, so states of these runs can still turn up; they are dropped.
   */
  private over = new Set<string>();
  /** How many loads, resets and pauses are without a reply, and the last states of runs that came meanwhile. */
  private endings = 0;
  private held: SimState[] = [];

  constructor(private origin: string) {}

  start(on: EngineEvents) {
    if (this.on) return;
    this.on = on;
    this.setStatus({ phase: 'starting' });
    void this.probe();
    void this.connect();
  }

  /** Until the socket is there, a run is polled. */
  private async connect() {
    // Loaded here so that a build for the browser engine does not contain it
    const { io } = await import('socket.io-client');
    if (!this.on) return;
    this.socket = io(this.origin, { transports: ['websocket', 'polling'], reconnectionDelayMax: 4000 });
    this.socket.on('state_update', (s: SimState) => { this.lastPush = Date.now(); this.deliver(s); });
    this.socket.on('disconnect', (reason) => {
      if (reason === 'io client disconnect') return;
      this.socketLost = true;
      void this.probe();
    });
    this.socket.on('connect', () => {
      if (!this.socketLost) return;
      this.socketLost = false;
      void this.probe(true); // the server may have restarted, and then it holds nothing
    });
  }

  /** Connects again. A run in progress belongs to the server and goes on. */
  restart() {
    this.abandon();
    this.stop = new AbortController();
    this.queue = Promise.resolve();
    this.setStatus({ phase: 'starting' });
    this.socket?.disconnect().connect();
    void this.probe();
  }

  dispose() {
    this.on = null;
    this.active = null;
    this.abandon();
    this.socket?.disconnect();
    this.socket = null;
  }

  assemble(source: string) { return this.request<AssembleResult>('/assemble', { assembly: source }); }
  disassemble(words: string[]) { return this.request<DisassembleResult>('/disassemble', { machine_code: words }); }
  load(r: AssembleResult) {
    return this.ending('/simulate/load', { machine_code: r.machine_code, data_segment: r.data_segment, entry_point: r.entry_point ?? null });
  }
  step(count = 1) { return this.request<SimState>('/simulate/step', { count }); }
  stepBack() { return this.request<SimState>('/simulate/step_backward', {}); }
  pause() { return this.ending('/simulate/pause', {}); }
  reset() { return this.ending('/simulate/reset', {}); }
  input(line: string) { return this.request<SimState>('/simulate/provide_input', { input_data: line }); }
  async setBreakpoints(addresses: number[]) { await this.request('/debug/breakpoints', { breakpoints: addresses }); }
  pipeline(cycle: number) { return this.request<PipelineState>(`/simulate/pipeline?cycle=${cycle}`); }
  memory(addr: number, words: number) { return this.request<MemoryWindow>(`/simulate/memory?addr=${addr >>> 0}&words=${words}`); }
  setConfig(c: ConfigPatch) { return this.request<SimState & { message?: string }>('/simulate/config', c); }

  async run() {
    const { run } = await this.request<{ run: string }>('/simulate/run', {});
    this.follow(run);
  }

  async state(): Promise<SimState> {
    let s = await this.request<SimState>(STATE);
    // The run's last state overtook this reply; the next one is newer
    if (s.state === 'running' && s.run && this.over.has(s.run)) s = await this.request<SimState>(STATE);
    if (s.state === 'running' && s.run) this.follow(s.run);
    return s;
  }

  // --- States ---

  private deliver(s: SimState) {
    const run = s.run ?? null;
    if (run && this.over.has(run)) return;
    // Probably the end that a load, reset or pause gave the run, pushed before the reply that says so
    if (run && s.state !== 'running' && this.endings) { this.held.push(s); return; }
    if (run && s.state === 'running') this.follow(run);
    else if (run) this.end(run);
    this.on?.onState(s);
  }

  /** Makes sure that the last state of a run in progress arrives. */
  private follow(run: string) {
    if (!this.on || this.active === run || this.over.has(run)) return;
    this.active = run;
    this.lastPush = Date.now();
    void this.watch(run);
  }

  private end(run: string) {
    this.over.add(run);
    if (this.active === run) this.active = null;
  }

  /** A request whose reply is the end of the run in progress. */
  private async ending(path: string, json: unknown) {
    const before = this.active;
    this.endings++;
    try {
      const s = await this.request<SimState>(path, json);
      // Not this.active: by now that may be a run which another client started after this reply was written
      if (before) this.end(before);
      if (s.run) this.end(s.run);
      return s;
    } finally {
      // A state of another run, or of this one if the request was refused, is still news
      if (--this.endings === 0) this.held.splice(0).forEach((s) => this.deliver(s));
    }
  }

  /** Sees a run to its end when pushed states stop, because the socket is blocked, dropped or the server went away. */
  private async watch(run: string) {
    let delay = 400;
    while (this.active === run) {
      await sleep(delay);
      if (this.active !== run) return;
      if (this.socket?.connected && Date.now() - this.lastPush < PUSH_SILENCE_MS) continue;
      try {
        const s = await this.request<SimState>(STATE);
        if (this.active !== run) return;
        if (s.run !== run) this.end(run); // the server restarted, or someone else runs a program
        this.deliver(s);
      } catch { /* the status says so; keep trying */ }
      delay = Math.min(Math.round(delay * 1.5), 2000);
    }
  }

  // --- Requests ---

  private async request<T>(path: string, json?: unknown): Promise<T> {
    const body = await this.send<T>(path, json);
    if (this.phase === 'offline') void this.probe();
    return body;
  }

  private send<T>(path: string, json?: unknown): Promise<T> {
    const { signal } = this.stop;
    const reply = this.queue.then(() => this.exchange<T>(path, json, signal));
    this.queue = reply.catch(() => undefined);
    return reply;
  }

  private async exchange<T>(path: string, json: unknown, signal: AbortSignal): Promise<T> {
    const unreachable = `Can't reach the simulator at ${this.origin}. Start the backend, then try again.`;
    let res: Response, body: unknown = null;
    try {
      signal.throwIfAborted();
      res = await fetch(`${this.origin}/api${path}`, json === undefined ? { signal }
        : { signal, method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(json) });
      const text = await res.text();
      try { body = JSON.parse(text); } catch { /* an error page, or nothing */ }
    } catch {
      if (signal.aborted) throw new EngineError('stopped', 'The simulator was restarted before it answered.');
      this.lost(unreachable);
      throw new EngineError('unreachable', unreachable);
    }
    if (res.status >= 502 && res.status <= 504) { // a proxy, answering for a server that does not
      this.lost(unreachable);
      throw new EngineError('unreachable', unreachable);
    }
    const b = body as { error?: string; message?: string; errors?: { message: string }[] } | null;
    // Many refusals still carry the machine's state; let callers use it.
    if (b && typeof b === 'object' && (res.ok || 'registers' in b)) return body as T;
    const message = b?.error ?? b?.errors?.[0]?.message ?? b?.message ?? `Request failed (${res.status})`;
    if (path === STATE) this.lost(message); // a server that cannot even say what it holds is of no use
    throw new EngineError('refused', message, res.status, body);
  }

  // --- Connection ---

  private setStatus(status: EngineStatus) {
    this.phase = status.phase;
    if (status.phase === 'ready') this.stopRetrying();
    this.on?.onStatus(status);
  }

  /** Asks whether the server answers and what it holds. announce: report it even if it was ready already. */
  private async probe(announce = false) {
    try {
      const s = await this.send<SimState>(STATE);
      if (announce || this.phase !== 'ready') this.setStatus({ phase: 'ready', fresh: s.state === 'idle' });
    } catch { /* lost() has reported it */ }
  }

  private lost(message: string) {
    if (this.phase !== 'offline') this.setStatus({ phase: 'offline', message });
    this.retry ??= setTimeout(() => { this.retry = null; void this.probe(); }, RETRY_MS);
  }

  private stopRetrying() {
    if (this.retry) clearTimeout(this.retry);
    this.retry = null;
  }

  /** Rejects every request without an answer. */
  private abandon() {
    this.stop.abort();
    this.stopRetrying();
  }
}
