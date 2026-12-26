import { vi } from 'vitest';
import type { Engine, EngineEvents, EngineStatus } from '@/lib/engine/types';
import type { AssembleResult, ConfigPatch, PipelineState, SimConfig, SimState } from '@/lib/types';

const TEXT = 0x00400000;

export const machine = (patch: Partial<SimState> = {}): SimState => ({
  pc: TEXT, registers: new Array(32).fill(0), hi: 0, lo: 0, state: 'idle', error: null, exit_code: null,
  output: '', input_needed: false, memory_view: {}, steps: 0, history_depth: 0, ...patch,
});

/**
 * A simulator of a very small language, to test what the app asks for and what it makes of the answers. Every line that
 * is not blank is one instruction, or two if it starts with "la"; a line with "bad" in it is an error. A program ends
 * after its last instruction. Its methods are mocks, so a test can look at the calls or change an answer.
 */
export class FakeEngine implements Engine {
  readonly kind = 'browser';
  private events!: EngineEvents;
  private length = 0;
  current = machine();

  start = vi.fn((on: EngineEvents) => { this.events = on; });
  restart = vi.fn();
  dispose = vi.fn();

  /** Tells the app about the engine, or about a state during a run. */
  status(status: EngineStatus) { this.events.onStatus(status); }
  report(patch: Partial<SimState>) { this.events.onState(this.current = { ...this.current, ...patch }); }

  assemble = vi.fn(async (source: string): Promise<AssembleResult> => {
    const result: AssembleResult = { machine_code: [], errors: [], data_segment: '', address_map: {}, entry_point: null };
    source.split('\n').forEach((text, i) => {
      if (text.includes('bad')) result.errors.push({ line: i + 1, message: `"${text}" is no instruction` });
      for (let words = !text.trim() ? 0 : text.startsWith('la') ? 2 : 1; words > 0; words--) {
        result.address_map[TEXT + 4 * result.machine_code.length] = i + 1;
        result.machine_code.push({ hex: '0x00000000', bin: '', dec: '0' });
      }
    });
    return result;
  });

  load = vi.fn(async (program: AssembleResult) => {
    this.length = program.machine_code.length;
    return this.current = machine({ state: 'loaded' });
  });

  step = vi.fn(async (count = 1) => this.moveTo(Math.min((this.current.steps ?? 0) + count, this.length)));
  stepBack = vi.fn(async () => this.moveTo((this.current.steps ?? 0) - 1));
  run = vi.fn(async () => { this.current = { ...this.current, state: 'running' }; });
  pause = vi.fn(async () => this.current = { ...this.current, state: 'paused' });
  reset = vi.fn(async () => this.current = machine());
  state = vi.fn(async () => this.current);
  input = vi.fn<Engine['input']>(async () => this.moveTo((this.current.steps ?? 0) + 1));
  setBreakpoints = vi.fn<Engine['setBreakpoints']>(async () => {});
  pipeline = vi.fn(async (cycle: number): Promise<PipelineState> => ({ ...this.current.pipeline!, cycle }));
  memory = vi.fn(async (base: number, words: number) => ({ base, words: new Array<number>(words).fill(0) }));
  disassemble = vi.fn(async () => ({ assembly_code: '', errors: [] }));
  setConfig = vi.fn(async (config: ConfigPatch): Promise<SimState & { message?: string }> =>
    this.current = { ...this.current, config: { ...this.current.config, ...config } as SimConfig });

  private moveTo(steps: number): SimState {
    return this.current = { ...this.current, steps, history_depth: steps, pc: TEXT + 4 * steps, state: steps < this.length ? 'paused' : 'finished' };
  }
}
