'use client';

import Link from 'next/link';
import Page from '@/components/shell/Page';
import Sideways from '@/components/ui/Sideways';
import { lineForAddress, useStudio } from '@/lib/store';
import { useMachine } from '@/lib/useMachine';
import { hex } from '@/lib/format';
import type { SimConfig } from '@/lib/types';

const MIX_LABEL: Record<string, string> = {
  alu: 'ALU and immediate', load: 'Loads', store: 'Stores', branch: 'Branches', jump: 'Jumps and calls',
  muldiv: 'Multiply and divide', fp: 'Floating point', syscall: 'System calls', other: 'Other',
};

function Bar({ value, max, tone = 'data' }: { value: number; max: number; tone?: 'data' | 'lost' }) {
  const pct = max ? Math.max(value ? 2 : 0, (value / max) * 100) : 0;
  return (
    <div className="h-2.5 w-full" aria-hidden="true">
      <div className="h-full rounded-r" style={{ width: `${pct}%`, background: tone === 'data' ? 'var(--control)' : 'repeating-linear-gradient(135deg, var(--ink-3) 0 2px, var(--rule-2) 2px 5px)' }} />
    </div>
  );
}

export default function ProfilePage() {
  const sim = useStudio((s) => s.sim);
  const { assembled, sourceLines } = useMachine();
  const st = sim?.stats;
  const cfg = sim?.config;

  if (!st) {
    return (
      <Page><div className="max-w-[860px] mx-auto px-6 py-10 flex flex-col gap-3">
        <h1 className="m-0 text-[24px] font-bold">Run profile</h1>
        <p className="caption">{sim ? 'The connected simulator does not report run statistics yet. Update the backend, then run a program to see where its cycles go.' : 'Run a program from Code, then come back: this page shows where its cycles went, what kind of instructions it ran and how well the caches did.'}</p>
      </div></Page>
    );
  }

  const fill = Math.max(0, st.cycles - st.instructions - st.stalls - st.flushes);
  const lost = st.cycles - st.instructions;
  const mixEntries = Object.entries(st.mix).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1]);
  const mixMax = Math.max(1, ...mixEntries.map(([, n]) => n));
  const accuracy = st.branches ? Math.round(((st.branches - st.mispredicts) / st.branches) * 1000) / 10 : null;
  const cache = (k: 'l1d' | 'l1i') => { const c = sim?.cache?.[k]; return c ? { ...c.stats, rate: c.stats.accesses ? Math.round((c.stats.hits / c.stats.accesses) * 1000) / 10 : null } : null; };
  const pct = (n: number) => (st.cycles ? `${Math.round((n / st.cycles) * 1000) / 10}%` : '—');

  return (
    <Page>
      <div className="max-w-[1180px] mx-auto px-5 md:px-8 py-6 flex flex-col gap-10">
        <header className="flex flex-wrap items-end gap-x-8 gap-y-3">
          <div className="flex flex-col gap-1 mr-auto">
            <h1 className="m-0 text-[24px] font-bold tracking-[-0.01em]">Run profile</h1>
            <p className="m-0 text-[14px] text-ink-2 max-w-[68ch]">{st.instructions} instructions in {st.cycles} cycles on the five-stage pipeline{sim?.state === 'running' ? ', still running' : ''}. Change a setting, run again and compare.</p>
          </div>
          {cfg && (
            <div className="flex flex-wrap items-center gap-4">
              <label className="inline-flex items-center gap-2 text-[13.5px] cursor-pointer">
                <input type="checkbox" checked={cfg.forwarding} onChange={(e) => void useStudio.getState().setConfig({ forwarding: e.target.checked })} className="w-4 h-4 accent-[var(--plate)]" /> Forwarding
              </label>
              <label className="inline-flex items-center gap-2 text-[13.5px]">Predictor
                <select value={cfg.predictor} onChange={(e) => void useStudio.getState().setConfig({ predictor: e.target.value as SimConfig['predictor'] })} className="h-9 px-2.5 rounded-lg border border-edge bg-sheet text-[13.5px]">
                  <option value="not-taken">Always not taken</option><option value="taken">Always taken</option><option value="1bit">1-bit history</option><option value="2bit">2-bit saturating</option>
                </select>
              </label>
            </div>
          )}
        </header>

        <section aria-labelledby="t1" className="grid grid-cols-1 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] gap-x-12 gap-y-8">
          <div className="flex flex-col gap-3">
            <p id="t1" className="caption m-0"><b>Table 1.</b> Where the cycles went. One instruction finishes per cycle when nothing gets in the way; every other cycle is lost to a stall, a flush or filling the pipeline.</p>
            <div className="flex h-5 gap-[2px]" role="img" aria-label={`${st.instructions} useful cycles and ${lost} lost cycles`}>
              <div className="rounded-l" style={{ flex: Math.max(st.instructions, 0.0001), background: 'var(--control)' }} />
              {lost > 0 && <div className="rounded-r" style={{ flex: lost, background: 'repeating-linear-gradient(135deg, var(--ink-3) 0 2px, var(--rule-2) 2px 5px)' }} />}
            </div>
            <table className="w-full border-collapse border-y-2 border-ink text-[14px]">
              <thead><tr className="text-[12px] text-ink-2 text-left border-b border-rule"><th className="py-2 font-semibold">Cycles spent on</th><th className="py-2 font-semibold text-right">Cycles</th><th className="py-2 font-semibold text-right">Share</th></tr></thead>
              <tbody>
                <tr className="border-b border-rule"><td className="py-2 flex items-center gap-2"><span className="w-3 h-3 rounded-sm" style={{ background: 'var(--control)' }} />Finishing an instruction</td><td className="py-2 text-right mono">{st.instructions}</td><td className="py-2 text-right mono">{pct(st.instructions)}</td></tr>
                <tr className="border-b border-rule"><td className="py-2 pl-5">Stalls, waiting for a value</td><td className="py-2 text-right mono">{st.stalls}</td><td className="py-2 text-right mono">{pct(st.stalls)}</td></tr>
                <tr className="border-b border-rule"><td className="py-2 pl-5">Flushes after jumps and mispredicted branches</td><td className="py-2 text-right mono">{st.flushes}</td><td className="py-2 text-right mono">{pct(st.flushes)}</td></tr>
                <tr className="border-b border-rule"><td className="py-2 pl-5">Filling the pipeline</td><td className="py-2 text-right mono">{fill}</td><td className="py-2 text-right mono">{pct(fill)}</td></tr>
                <tr><td className="py-2 font-semibold">Total · cycles per instruction</td><td className="py-2 text-right mono font-semibold">{st.cycles}</td><td className="py-2 pl-4 text-right mono font-semibold whitespace-nowrap">CPI {st.cpi?.toFixed(2) ?? '—'}</td></tr>
              </tbody>
            </table>
          </div>

          <div className="flex flex-col gap-3">
            <p className="caption m-0"><b>Table 2.</b> Instruction mix.</p>
            <table className="w-full border-collapse border-y-2 border-ink text-[14px]">
              <tbody>
                {mixEntries.map(([k, n]) => (
                  <tr key={k} className="border-b border-rule last:border-b-0">
                    <td className="py-2 pr-3 whitespace-nowrap">{MIX_LABEL[k] ?? k}</td>
                    <td className="py-2 w-[45%]"><Bar value={n} max={mixMax} /></td>
                    <td className="py-2 pl-3 text-right mono w-14">{n}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section aria-labelledby="t3" className="grid grid-cols-1 md:grid-cols-3 gap-x-12 gap-y-8">
          <div className="flex flex-col gap-3">
            <p id="t3" className="caption m-0"><b>Table 3.</b> Branches.</p>
            <dl className="m-0 grid grid-cols-[1fr_auto] border-y-2 border-ink text-[14px]">
              <dt className="py-2 border-b border-rule">Branches executed</dt><dd className="py-2 border-b border-rule mono text-right m-0">{st.branches}</dd>
              <dt className="py-2 border-b border-rule">Taken</dt><dd className="py-2 border-b border-rule mono text-right m-0">{st.taken}</dd>
              <dt className="py-2 border-b border-rule">Mispredicted</dt><dd className="py-2 border-b border-rule mono text-right m-0 text-correction">{st.mispredicts}</dd>
              <dt className="py-2 font-semibold">Prediction accuracy</dt><dd className="py-2 mono text-right m-0 font-semibold">{accuracy === null ? '—' : `${accuracy}%`}</dd>
            </dl>
          </div>
          {(['l1d', 'l1i'] as const).map((k, i) => {
            const c = cache(k);
            return (
              <div key={k} className="flex flex-col gap-3">
                <p className="caption m-0"><b>Table {4 + i}.</b> {k === 'l1d' ? 'L1 data cache' : 'L1 instruction cache'}.</p>
                {c ? (
                  <dl className="m-0 grid grid-cols-[1fr_auto] border-y-2 border-ink text-[14px]">
                    <dt className="py-2 border-b border-rule">Accesses</dt><dd className="py-2 border-b border-rule mono text-right m-0">{c.accesses}</dd>
                    <dt className="py-2 border-b border-rule">Misses</dt><dd className="py-2 border-b border-rule mono text-right m-0 text-correction">{c.misses}</dd>
                    <dt className="py-2 border-b border-rule">Evictions</dt><dd className="py-2 border-b border-rule mono text-right m-0">{c.evictions}</dd>
                    <dt className="py-2 font-semibold">Hit rate</dt><dd className="py-2 mono text-right m-0 font-semibold">{c.rate === null ? '—' : `${c.rate}%`}</dd>
                  </dl>
                ) : <p className="text-[13px] text-ink-3">Not reported by this backend.</p>}
              </div>
            );
          })}
        </section>

        <section aria-labelledby="t6" className="flex flex-col gap-3">
          <p id="t6" className="caption m-0"><b>Table 6.</b> Hot spots: the lines that cost the most cycles, and how many of these went to stalls and flushes. <Link href="/">Open Code</Link> to step through them.</p>
          {st.hot.length === 0 ? <p className="text-[13px] text-ink-3">Nothing has run yet.</p> : (
            <Sideways label="Hot spots" rest="the table">
              <table className="w-full sm:min-w-[640px] border-collapse border-y-2 border-ink text-[14px]">
                <thead><tr className="text-[12px] text-ink-2 text-left border-b border-rule"><th className="py-2 font-semibold">Line</th><th className="py-2 font-semibold">Source</th><th className="hidden sm:table-cell py-2 font-semibold text-right">Runs</th><th className="py-2 pl-3 font-semibold text-right">Cycles</th><th className="py-2 pl-3 font-semibold text-right">Lost</th><th className="hidden sm:table-cell py-2 pl-4 font-semibold w-[32%]">Share of all cycles</th></tr></thead>
                <tbody>
                  {st.hot.map((h) => {
                    const line = lineForAddress(assembled, h.pc);
                    return (
                      <tr key={h.pc} className="border-b border-rule last:border-b-0">
                        <td className="py-2 pr-3 mono text-ink-2">{line ?? hex(h.pc)}</td>
                        <td className="py-2 mono">{line ? sourceLines[line - 1]?.split('#')[0].trim() : ''}</td>
                        <td className="hidden sm:table-cell py-2 mono text-right">{h.count}</td>
                        <td className="py-2 pl-3 mono text-right">{h.cycles}</td>
                        <td className={`py-2 pl-3 mono text-right ${h.stall ? 'text-correction' : 'text-ink-3'}`}>{h.stall}</td>
                        <td className="hidden sm:table-cell py-2 pl-4"><span className="flex items-center gap-3"><Bar value={h.cycles} max={st.cycles} /><span className="mono w-14 shrink-0 text-right">{pct(h.cycles)}</span></span></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </Sideways>
          )}
        </section>
      </div>
    </Page>
  );
}
