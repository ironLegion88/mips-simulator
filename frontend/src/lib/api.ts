import { io, Socket } from 'socket.io-client';
import type { AssembleResult, SimConfig, SimState } from './types';

export const API_ORIGIN = (process.env.NEXT_PUBLIC_API_URL ?? 'http://127.0.0.1:5001').replace(/\/$/, '');
const API = `${API_ORIGIN}/api`;

export class ApiError extends Error {
  constructor(message: string, public status?: number, public body?: unknown) { super(message); }
}

async function call<T>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API}${path}`, {
      method: init?.json !== undefined ? 'POST' : init?.method ?? 'GET',
      headers: init?.json !== undefined ? { 'Content-Type': 'application/json' } : undefined,
      body: init?.json !== undefined ? JSON.stringify(init.json) : init?.body,
    });
  } catch {
    throw new ApiError(`Can't reach the simulator at ${API_ORIGIN}. Start the backend, then try again.`);
  }
  let body: unknown = null;
  try { body = await res.json(); } catch { /* empty body */ }
  if (!res.ok) {
    const b = body as { error?: string; message?: string; errors?: { message: string }[] } | null;
    // Simulator state is still returned on many 4xx/5xx responses; let callers use it.
    if (b && typeof b === 'object' && 'registers' in b) return body as T;
    throw new ApiError(b?.error ?? b?.errors?.[0]?.message ?? b?.message ?? `Request failed (${res.status})`, res.status, body);
  }
  return body as T;
}

export const api = {
  ping: () => call<{ message: string }>('/ping'),
  assemble: (source: string) => call<AssembleResult>('/assemble', { json: { assembly: source } }),
  disassemble: (words: string[]) => call<{ assembly_code: string; errors: { message: string; line?: number }[] }>('/disassemble', { json: { machine_code: words } }),
  load: (r: AssembleResult) => call<SimState>('/simulate/load', { json: { machine_code: r.machine_code, data_segment: r.data_segment } }),
  step: () => call<SimState>('/simulate/step', { json: {} }),
  stepBack: () => call<SimState>('/simulate/step_backward', { json: {} }),
  run: () => call<{ message: string }>('/simulate/run', { json: {} }),
  pause: () => call<SimState>('/simulate/pause', { json: {} }),
  reset: () => call<SimState>('/simulate/reset', { json: {} }),
  state: () => call<SimState>('/simulate/state'),
  input: (value: string) => call<SimState>('/simulate/provide_input', { json: { input_data: value } }),
  breakpoints: (addresses: number[]) => call<{ breakpoints: number[] }>('/debug/breakpoints', { json: { breakpoints: addresses } }),
  memory: (addr: number, words: number) => call<{ base: number; words: number[] }>(`/simulate/memory?addr=${addr >>> 0}&words=${words}`),
  config: () => call<SimConfig>('/simulate/config'),
  setConfig: (c: Partial<SimConfig>) => call<{ config?: SimConfig; message?: string }>('/simulate/config', { json: c }),
  mmio: (address: number, value: number) => call<SimState>('/simulate/mmio_write', { json: { address, value } }),
};

let socket: Socket | null = null;
export function connectSocket(onState: (s: SimState) => void, onStatus: (connected: boolean) => void) {
  if (socket) return socket;
  socket = io(API_ORIGIN, { transports: ['websocket', 'polling'], reconnectionDelayMax: 4000 });
  socket.on('connect', () => onStatus(true));
  socket.on('disconnect', () => onStatus(false));
  socket.on('connect_error', () => onStatus(false));
  socket.on('state_update', (s: SimState) => onState(s));
  return socket;
}
