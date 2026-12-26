// Shapes the simulator returns (backend/session.py). Fields added later are optional, so the UI
// degrades gracefully against an older server.

export type RunState = 'idle' | 'loaded' | 'running' | 'paused' | 'finished' | 'error' | 'input_wait';

export interface MemoryChange { addr: number; size: number; old: number; new: number }

export interface LastChange {
  pc_from?: number | null;
  registers?: number[];
  old_registers?: Record<string, number>;
  fpu?: number[];
  hi?: boolean;
  lo?: boolean;
  memory?: MemoryChange[];
}

export interface PipeSlot { pc: number; word: number; bubble: boolean; reason: 'stall' | 'flush' | null }
export type StageName = 'IF' | 'ID' | 'EX' | 'MEM' | 'WB';

export interface TraceEntry {
  seq: number; pc: number; word: number; flushed: boolean;
  if: number; id: number | null; ex: number | null; mem: number | null; wb: number | null; stall: number;
}

export interface PipelineState {
  cycle: number;
  stages: Record<StageName, PipeSlot | null>;
  forwarding: { from: 'EX/MEM' | 'MEM/WB'; to: 'A' | 'B'; reg: number }[];
  hazard: { kind: 'load-use' | 'raw' | 'branch' | 'jump' | 'mispredict' | null; reg: number | null; text: string | null };
  trace: TraceEntry[];
}

export interface RunStats {
  instructions: number; cycles: number; cpi: number | null; stalls: number; flushes: number;
  branches: number; taken: number; mispredicts: number;
  mix: Record<'alu' | 'load' | 'store' | 'branch' | 'jump' | 'muldiv' | 'fp' | 'syscall' | 'other', number>;
  hot: { pc: number; count: number; cycles: number; stall: number }[];
}

export interface CacheState {
  stats: { accesses: number; hits: number; misses: number; evictions: number; read_hits: number; read_misses: number; write_hits: number; write_misses: number };
  sets: { index: number; ways: { valid: boolean; dirty: boolean; tag: number; lru: number }[] }[];
  last: { addr: number; kind: 'read' | 'write' | 'fetch'; hit: boolean; set: number; tag: number; offset: number; evicted: boolean } | null;
  recent: boolean[];
}

export interface SimConfig {
  forwarding: boolean;
  predictor: 'not-taken' | 'taken' | '1bit' | '2bit';
  l1d: { size: number; block: number; assoc: number; write_policy: 'write-back' | 'write-through' };
  l1i: { size: number; block: number; assoc: number };
}

export interface SimState {
  /** The id of the instruction set; one that is missing is "mips32". */
  isa?: string;
  pc: number;
  registers: number[];
  hi: number;
  lo: number;
  state: RunState;
  error: string | null;
  exit_code: number | null;
  termination_reason?: string;
  output: string;
  /** Characters printed before `output` that are no longer kept. */
  output_dropped?: number;
  input_needed: boolean;
  memory_view: Record<string, number>;
  steps?: number;
  history_depth?: number;
  input_kind?: 'int' | 'float' | 'double' | 'string' | 'char' | null;
  last_change?: LastChange;
  cp0?: { status: number; cause: number; epc: number; badvaddr: number; count: number; compare: number };
  fpu?: { registers: number[]; fcc: boolean };
  pipeline?: PipelineState;
  stats?: RunStats;
  cache?: { l1d: CacheState; l1i: CacheState };
  config?: SimConfig;
  /** The latest run: an id to compare for equality, or null before the first one. */
  run?: string | null;
}

export interface MachineWord {
  hex: string; bin: string; dec: string;
  bit_fields?: { opcode: number; rs: number; rt: number; rd: number; shamt: number; funct: number; imm: number; addr: number };
}

/** `file` is there when the program was assembled from several files. */
export interface AsmProblem { line?: number; message: string; text?: string; file?: string }

export interface AssembleResult {
  machine_code: MachineWord[];
  errors: AsmProblem[];
  data_segment: string;
  address_map: Record<string, number>;
  /** The file of each address, when the program was assembled from several. */
  file_map?: Record<string, string>;
  /** Where execution starts: a global `main`, or null for the first instruction. */
  entry_point?: number | null;
}
