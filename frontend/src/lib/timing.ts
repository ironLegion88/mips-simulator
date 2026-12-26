import type { CacheConfig, CacheState, PipelineState, RunStats, StageName, TraceEntry } from './types';

// What the pages work out from the answers of the timing model

const STAGES: StageName[] = ['IF', 'ID', 'EX', 'MEM', 'WB'];

/** Where nothing moves for more cycles than this, the pipeline diagram shows only the first and the last of them. */
export const LONGEST = 8;

/** A column of the pipeline diagram: a cycle, or a break that takes the place of `cut` cycles, the first of which is `cycle`. */
export interface Column { cycle: number; cut: number }

/** An instruction in one stage, from the column `col` on. */
export interface Block {
  stage: StageName;
  col: number;
  cols: number;
  /** For how many cycles more than one. */
  held: number;
  /** Whether it waits for an operand, a cache or a slow unit. Otherwise it waits for the instruction ahead to leave the next stage. */
  late: boolean;
}

/** Whether an instruction that stays in a stage does so by itself. One that waits for the instruction ahead stays longer than its own work takes. */
function isLate(stage: StageName, held: number, e: TraceEntry): boolean {
  if (!held) return false;
  switch (stage) {
    case 'IF': return held === e.fetch_wait;
    case 'ID': return e.stall > 0;
    case 'EX': return held === e.busy;
    default: return true; // nothing holds up WB
  }
}

/**
 * Where the pipeline diagram draws what. All rows share the columns, so what is above each other happens at the same time,
 * also beside a break. The last stage of a flushed instruction has one column, as the trace does not say when it was flushed.
 * The columns do not depend on `cycle`, so that the diagram stays the same while one looks at its cycles; one that is cut out is in the break.
 */
export function pipelineLayout({ trace, cycle }: Pick<PipelineState, 'trace' | 'cycle'>) {
  const spans = trace.map((e) => {
    const from = [e.if, e.id, e.ex, e.mem, e.wb].filter((c) => c !== null);
    return from.map((c, n) => [c, from[n + 1] ?? c + 1]);
  });

  // Between two of these cycles nothing moves
  const moves = [...new Set(spans.flat(2))].sort((a, b) => a - b);
  const columns: Column[] = [], at = new Map<number, number>();
  moves.forEach((from, i) => {
    at.set(from, columns.length);
    const cycles = (moves[i + 1] ?? from) - from;
    if (cycles > LONGEST) columns.push({ cycle: from, cut: 0 }, { cycle: from + 1, cut: cycles - 2 }, { cycle: from + cycles - 1, cut: 0 });
    else for (let c = from; c < from + cycles; c++) columns.push({ cycle: c, cut: 0 });
  });

  const rows = trace.map((entry, i) => {
    const blocks = spans[i].map(([from, to], n): Block => {
      const stage = STAGES[n], col = at.get(from)!, held = to - from - 1;
      return { stage, col, cols: at.get(to)! - col, held, late: isLate(stage, held, entry) };
    });
    return { entry, blocks };
  });
  return { columns, rows, now: columns.filter((c) => c.cycle <= cycle).length - 1 };
}

/** The cycles of a run in which no instruction finished, by what they were lost to. */
export function lostCycles({ cycles, instructions, stalls, flushes, waits }: RunStats): { to: string; cycles: number }[] {
  const lost = [
    { to: 'Stalls, waiting for a value', cycles: stalls },
    { to: 'Flushes after jumps and mispredicted branches', cycles: flushes },
    ...(waits ? [
      { to: 'Waiting for the instruction cache', cycles: waits.fetch },
      { to: 'Waiting for the data cache', cycles: waits.data },
      { to: 'Waiting for a slow instruction in EX', cycles: waits.execute },
    ] : []),
  ];
  const rest = lost.reduce((left, l) => left - l.cycles, cycles - instructions);
  return [...lost, { to: 'Filling the pipeline', cycles: Math.max(0, rest) }];
}

/** The way whose block the next miss in a set replaces. Null if there is an empty way or only one, or if the choice is random. */
export function nextOut(ways: CacheState['sets'][number]['ways'], replacement: CacheConfig['replacement'] = 'lru'): number | null {
  if (replacement === 'random' || ways.length < 2 || ways.some((w) => !w.valid)) return null;
  return ways.reduce((next, w, i) => (w.lru > ways[next].lru ? i : next), 0);
}
