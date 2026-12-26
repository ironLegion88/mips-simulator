import { describe, expect, it } from 'vitest';
import { LONGEST, lostCycles, nextOut, pipelineLayout } from '@/lib/timing';
import type { RunStats, TraceEntry } from '@/lib/types';

/** Rows of a trace: the cycles in which an instruction entered IF, ID and so on. One that was flushed has fewer than five. */
const rows = (...all: ({ at: number[] } & Partial<Pick<TraceEntry, 'stall' | 'fetch_wait' | 'busy'>>)[]): TraceEntry[] => all.map(({ at, stall = 0, ...own }, seq) => ({
  seq, pc: 4 * seq, word: 0, flushed: at.length < 5, if: at[0], id: at[1] ?? null, ex: at[2] ?? null, mem: at[3] ?? null, wb: at[4] ?? null, stall, ...own,
}));
/** What the layout says about one row: stage, first column, columns, and how long it is held, with a "!" if by itself. */
const drawn = ({ rows }: ReturnType<typeof pipelineLayout>, row: number) =>
  rows[row].blocks.map((b) => `${b.stage} ${b.col}+${b.cols}${b.held ? ` held ${b.held}${b.late ? '!' : ''}` : ''}`);
const header = ({ columns }: ReturnType<typeof pipelineLayout>) => columns.map((c) => (c.cut ? `(${c.cut})` : c.cycle)).join(' ');

describe('the layout of the pipeline diagram', () => {
  it('gives each cycle a column from the first fetch to the last write-back', () => {
    const layout = pipelineLayout({ trace: rows({ at: [17, 18, 19, 20, 21] }, { at: [18, 19, 20, 21, 22] }), cycle: 18 });
    expect(header(layout)).toBe('17 18 19 20 21 22');
    expect(layout.now).toBe(1);
    expect(drawn(layout, 1)).toEqual(['IF 1+1', 'ID 2+1', 'EX 3+1', 'MEM 4+1', 'WB 5+1']);
  });

  it('draws a stall in ID as long as it lasts, and the fetch behind it as waiting for the instruction ahead', () => {
    const layout = pipelineLayout({ trace: rows({ at: [1, 2, 3, 4, 5] }, { at: [2, 3, 5, 6, 7], stall: 1 }, { at: [3, 5, 6, 7, 8] }), cycle: 3 });
    expect(drawn(layout, 1)).toEqual(['IF 1+1', 'ID 2+2 held 1!', 'EX 4+1', 'MEM 5+1', 'WB 6+1']);
    expect(drawn(layout, 2)[0]).toBe('IF 2+2 held 1');
  });

  it('tells a slow instruction from those that wait behind it', () => {
    const layout = pipelineLayout({ trace: rows({ at: [1, 2, 3, 4, 5] }, { at: [2, 3, 4, 8, 9], busy: 3 }, { at: [3, 4, 8, 9, 10] }, { at: [4, 8, 9, 10, 11] }), cycle: 4 });
    expect(drawn(layout, 1)[2]).toBe('EX 3+4 held 3!');
    expect(drawn(layout, 2)[1]).toBe('ID 3+4 held 3');
    expect(drawn(layout, 3)[0]).toBe('IF 3+4 held 3');
  });

  it('tells a cache miss from those that wait behind it', () => {
    const layout = pipelineLayout({ trace: rows({ at: [1, 4, 5, 6, 10], fetch_wait: 2 }, { at: [4, 5, 6, 10, 11] }, { at: [5, 9, 10, 11, 12], fetch_wait: 3 }), cycle: 5 });
    expect(drawn(layout, 0)).toEqual(['IF 0+3 held 2!', 'ID 3+1', 'EX 4+1', 'MEM 5+4 held 3!', 'WB 9+1']);
    expect(drawn(layout, 1)[2]).toBe('EX 5+4 held 3');
    expect(drawn(layout, 2)[0]).toBe('IF 4+4 held 3!');
  });

  it('goes by the wait of the row itself, also for the first row and for one with a shorter wait of its own', () => {
    const late = (...trace: Parameters<typeof rows>) => pipelineLayout({ trace: rows(...trace), cycle: trace[0].at[0] }).rows[0].blocks.filter((b) => b.late).map((b) => b.stage);
    expect(late({ at: [4, 25, 26, 27, 28] })).toEqual([]); // a load ahead of it, which is not shown, missed
    expect(late({ at: [4, 25, 26, 27, 28], fetch_wait: 3 })).toEqual([]);
    expect(late({ at: [4, 25, 26, 27, 28], fetch_wait: 20 })).toEqual(['IF']);
    expect(late({ at: [1, 2, 3, 9, 10], busy: 3 })).toEqual([]);
    expect(late({ at: [1, 2, 3, 7, 8], busy: 3 })).toEqual(['EX']);
  });

  it('shows the stages that a flushed instruction reached, the last one in one column', () => {
    const layout = pipelineLayout({ trace: rows({ at: [1, 2, 4, 5, 6], stall: 1 }, { at: [2, 4] }, { at: [4] }, { at: [5, 6, 7, 8, 9] }), cycle: 5 });
    expect(drawn(layout, 1)).toEqual(['IF 1+2 held 1', 'ID 3+1']);
    expect(drawn(layout, 2)).toEqual(['IF 3+1']);
  });

  it('cuts out the middle of a long wait, for all rows at the same place', () => {
    const wait = (n: number) => pipelineLayout({ trace: rows({ at: [1, 2, 3, 4, 4 + n] }, { at: [2, 3, 4, 4 + n, 5 + n] }), cycle: 2 });
    expect(header(wait(LONGEST))).toBe('1 2 3 4 5 6 7 8 9 10 11 12 13');
    expect(header(wait(LONGEST + 1))).toBe('1 2 3 4 (7) 12 13 14');
    const long = wait(1001);
    expect(header(long)).toBe('1 2 3 4 (999) 1004 1005 1006');
    expect(drawn(long, 0)[3]).toBe('MEM 3+3 held 1000!');
    expect(drawn(long, 1)[2]).toBe('EX 3+3 held 1000');
  });

  it('keeps what moves during a long wait', () => {
    const layout = pipelineLayout({ trace: rows({ at: [1, 2, 3, 4, 105] }, { at: [2, 3, 4, 105, 106] }, { at: [3, 4, 105, 106, 107] }, { at: [4, 105, 106, 107, 108] }), cycle: 4 });
    expect(header(layout)).toBe('1 2 3 4 (99) 104 105 106 107 108');
    expect(layout.columns[layout.now]).toEqual({ cycle: 4, cut: 0 });
  });

  it('has the same columns whichever cycle one looks at', () => {
    const trace = rows({ at: [1, 2, 3, 4, 16] }, { at: [2, 3, 4, 16, 17] }), at = (cycle: number) => pipelineLayout({ trace, cycle });
    const shown = Array.from({ length: 17 }, (_, i) => at(i + 1));
    for (const layout of shown) expect(layout.columns).toEqual(shown[0].columns);
    expect(header(shown[0])).toBe('1 2 3 4 (10) 15 16 17');
    expect(shown.map((l) => l.now)).toEqual([0, 1, 2, 3, ...new Array(10).fill(4), 5, 6, 7]);
  });

  it('stays narrow when every fetch and every load misses for 1000 cycles', () => {
    const at = [[1, 1002, 1003, 1004, 2005]];
    for (let i = 1; i < 12; i++) {
      const [, id, ex, mem, wb] = at[i - 1], next = [id, Math.max(id + 1001, ex)];
      next.push(Math.max(next[1] + 1, mem));
      next.push(Math.max(next[2] + 1, wb));
      at.push([...next, next[3] + 1001]);
    }
    const { columns } = pipelineLayout({ trace: rows(...at.map((a) => ({ at: a }))), cycle: at[11][0] });
    expect(columns.reduce((n, c) => n + (c.cut || 1), 0)).toBe(at[11][4]);
    expect(columns.length).toBeLessThan(120);
  });
});

describe('where the cycles went', () => {
  const stats = (patch: Partial<RunStats>): RunStats => ({
    instructions: 10, cycles: 20, cpi: 2, stalls: 2, flushes: 3, branches: 0, taken: 0, mispredicts: 0, hot: [],
    mix: { alu: 10, load: 0, store: 0, branch: 0, jump: 0, muldiv: 0, fp: 0, syscall: 0, other: 0 }, ...patch,
  });

  it('counts what is neither useful nor lost to something else as filling the pipeline', () => {
    expect(lostCycles(stats({})).map((l) => l.cycles)).toEqual([2, 3, 5]);
    expect(lostCycles(stats({ cycles: 0, instructions: 0, stalls: 0, flushes: 0 })).map((l) => l.cycles)).toEqual([0, 0, 0]);
  });

  it('has rows for the waits only when the simulator counts them', () => {
    const waits = lostCycles(stats({ cycles: 80, waits: { fetch: 40, data: 20, execute: 1 } }));
    expect(waits.map((l) => l.cycles)).toEqual([2, 3, 40, 20, 1, 4]);
    expect(waits[2].to).toMatch(/instruction cache/);
    expect(waits[3].to).toMatch(/data cache/);
  });
});

describe('the block that is replaced next', () => {
  const ways = (...lru: (number | null)[]) => lru.map((n, i) => ({ valid: n !== null, dirty: false, tag: i, lru: n ?? 9 }));

  it('is the one with the highest rank, by last use or by age', () => {
    expect(nextOut(ways(1, 3, 0, 2), 'lru')).toBe(1);
    expect(nextOut(ways(1, 0), 'fifo')).toBe(0);
    expect(nextOut(ways(0, 1))).toBe(1); // an older simulator, which has LRU only
  });

  it('is not known for a random choice, while there is room, and where there is no choice', () => {
    expect(nextOut(ways(1, 0), 'random')).toBeNull();
    expect(nextOut(ways(0, null), 'lru')).toBeNull();
    expect(nextOut(ways(0), 'lru')).toBeNull();
  });
});
