import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import CycleScrubber, { CycleLine, fromNow, type CycleView } from '@/components/figure/CycleScrubber';
import { Newest } from '@/lib/newest';
import type { PipelineState, TraceEntry } from '@/lib/types';

const settled = async () => { for (let i = 0; i < 10; i++) await Promise.resolve(); };

/** A simulator that answers when the test says so. It answers with the question. */
function slow() {
  const asked: { cycle: number; answer: () => Promise<void>; refuse: () => Promise<void> }[] = [], shown: number[] = [], errors: unknown[] = [];
  const asker = new Newest((cycle: number) => new Promise<number>((resolve, reject) => {
    asked.push({ cycle, answer: async () => { resolve(cycle); await settled(); }, refuse: async () => { reject(new Error(`no ${cycle}`)); await settled(); } });
  }), (cycle) => { shown.push(cycle); }, (e) => { errors.push(e); });
  return { asker, asked, shown, errors, questions: () => asked.map((a) => a.cycle) };
}

describe('questions about a cycle', () => {
  it('go out one at a time, and of those that come meanwhile only the newest', async () => {
    const { asker, asked, shown, questions } = slow();
    for (const cycle of [9, 8, 7, 6, 5]) asker.want(cycle);
    expect(questions()).toEqual([9]);
    await asked[0].answer();
    expect(questions()).toEqual([9, 5]);
    asker.want(4);
    asker.want(3);
    await asked[1].answer();
    await asked[2].answer();
    expect(questions()).toEqual([9, 5, 3]);
    expect(shown).toEqual([9, 5, 3]); // never an older one after a newer one
    asker.want(2);
    expect(questions()).toEqual([9, 5, 3, 2]);
  });

  it('are dropped with their answers when the program moves on', async () => {
    const { asker, asked, shown, questions } = slow();
    asker.want(9);
    asker.want(8);
    asker.forget();
    await asked[0].answer();
    expect(questions()).toEqual([9]);
    expect(shown).toEqual([]);
  });

  it('go on after that, behind the one that is still on its way', async () => {
    const { asker, asked, shown, errors, questions } = slow();
    asker.want(9);
    asker.forget();
    asker.want(20);
    expect(questions()).toEqual([9]);
    await asked[0].refuse(); // no longer of interest either
    await asked[1].answer();
    expect(questions()).toEqual([9, 20]);
    expect(shown).toEqual([20]);
    expect(errors).toEqual([]);
  });

  it('report a refusal only if nothing newer waits', async () => {
    const { asker, asked, shown, errors } = slow();
    asker.want(9);
    asker.want(8);
    await asked[0].refuse();
    expect(errors).toEqual([]);
    await asked[1].answer();
    expect(shown).toEqual([8]);
    asker.want(7);
    await asked[2].refuse();
    expect(errors).toEqual([new Error('no 7')]);
    asker.want(6);
    await asked[3].answer();
    expect(shown).toEqual([8, 6]);
  });
});

describe('the slider below the pipeline diagram', () => {
  const row = (seq: number, patch: Partial<TraceEntry> = {}): TraceEntry =>
    ({ seq, pc: 4 * seq, word: 0, flushed: false, if: seq, id: seq + 1, ex: seq + 2, mem: seq + 3, wb: seq + 4, stall: 0, ...patch });
  // The last row was fetched behind a jump and dropped, so it never got to WB
  const trace = [row(20), row(21), row(22), row(23, { flushed: true, id: null, ex: null, mem: null, wb: null })];
  const pipeline = (cycle: number, rows = trace): PipelineState =>
    ({ cycle, stages: { IF: null, ID: null, EX: null, MEM: null, WB: null }, forwarding: [], hazard: { kind: null, reg: null, text: null }, trace: rows });
  const view = (cycle: number, patch: Partial<CycleView> = {}): CycleView =>
    ({ p: pipeline(cycle), cycle, now: 22, chosen: cycle !== 22, goesOn: true, running: false, choose: vi.fn(), ...patch });
  const html = (v: CycleView) => renderToStaticMarkup(createElement(CycleScrubber, { view: v }));
  /** The names of the controls that cannot be used. */
  const off = (v: CycleView) => [...html(v).matchAll(/<(?:button|input)([^>]*)>([^<]*)/g)].filter(([, attributes]) => attributes.includes('aria-disabled="true"'))
    .map(([, attributes, text]) => /aria-label="([^"]*)"/.exec(attributes)?.[1] ?? (text || 'slider'));

  it('has the cycles of the diagram, from the first fetch to the last WB', () => {
    expect(html(view(22))).toMatch(/<input [^>]*type="range"[^>]*min="20"[^>]*max="26"[^>]*aria-valuetext="22, now"[^>]*value="22"/);
    expect(off(view(20))).toEqual(['Previous cycle']);
    expect(off(view(22))).toEqual(['Back to now']);
    expect(off(view(26))).toEqual(['Next cycle']);
  });

  it('cannot be used during a run', () => {
    expect(off(view(22, { running: true }))).toEqual(['Previous cycle', 'slider', 'Next cycle', 'Back to now']);
  });

  it('says what a cycle that is not the present one leaves out', () => {
    expect(html(view(22))).not.toContain('The program has not moved');
    expect(html(view(21))).toContain('those of cycle 21. The program has not moved');
    expect(html(view(21))).not.toContain('not run yet');
    expect(html(view(24))).toContain('Instructions that have not run yet are missing');
    expect(html(view(24, { goesOn: false }))).not.toContain('not run yet');
  });

  it('says beside the stages which cycle they are from, also while a newer answer is on its way', () => {
    const line = (v: CycleView) => renderToStaticMarkup(createElement(CycleLine, { view: v })).replace(/<[^>]*>/g, '');
    expect(line(view(22))).toBe('The stages in cycle 22, now');
    expect(line(view(25, { p: pipeline(21) }))).toBe('The stages in cycle 21, 1 cycle before now');
    expect(html(view(25, { p: pipeline(21) }))).toContain('those of cycle 21.');
  });

  it('is not there before the first instruction', () => {
    const empty = view(0, { p: pipeline(0, []), now: 0 });
    expect(html(empty) + renderToStaticMarkup(createElement(CycleLine, { view: empty }))).toBe('');
  });

  it('counts from the present cycle', () => {
    expect([fromNow(22, 22), fromNow(21, 22), fromNow(20, 22), fromNow(25, 22)]).toEqual(['now', '1 cycle before now', '2 cycles before now', '3 cycles after now']);
  });
});
