'use client';

import NextInstruction from '@/components/code/NextInstruction';
import CycleScrubber, { CycleLine, useCycle, type CycleView } from '@/components/figure/CycleScrubber';
import PipelineDiagram from '@/components/figure/PipelineDiagram';
import PipelineSettings from '@/components/figure/PipelineSettings';
import Page from '@/components/shell/Page';
import { registerName } from '@/isa/derive';
import { useIsa } from '@/lib/store';
import { useMachine } from '@/lib/useMachine';
import type { PipelineState, PipeSlot, StageName } from '@/lib/types';

const HAZARDS: Record<NonNullable<PipelineState['hazard']['kind']>, string> = {
  'load-use': 'Load-use hazard', raw: 'Data hazard', branch: 'Branch', jump: 'Jump', mispredict: 'Branch mispredicted', miss: 'Cache miss', busy: 'Slow instruction',
};
const BUBBLES: Record<NonNullable<PipeSlot['reason']>, string> = { stall: 'stall', flush: 'flush', miss: 'cache miss', busy: 'slow EX' };

function Stages({ p }: Pick<CycleView, 'p'>) {
  const { decode } = useIsa();
  if (!p) return null;
  const names: StageName[] = ['IF', 'ID', 'EX', 'MEM', 'WB'];
  return (
    <ol className="m-0 p-0 list-none grid grid-cols-2 sm:grid-cols-5 gap-2" aria-label={`Pipeline occupancy at cycle ${p.cycle}`}>
      {names.map((n) => {
        const slot = p.stages[n];
        const text = !slot ? 'empty' : slot.bubble ? `bubble${slot.reason ? ` (${BUBBLES[slot.reason]})` : ''}` : decode(slot.word).text;
        return (
          <li key={n} className={`rounded-lg border px-3 py-2 min-w-0 ${slot && !slot.bubble ? 'border-rule-2 bg-sheet' : 'border-dashed border-rule-2'}`}>
            <span className="block text-[12px] font-semibold text-ink-2">{n}</span>
            <span className={`block mono text-[13px] truncate ${!slot || slot.bubble ? 'text-ink-3 italic' : ''}`} title={text}>{text}</span>
          </li>
        );
      })}
    </ol>
  );
}

export default function DatapathPage() {
  const isa = useIsa();
  const DatapathFigure = isa.figure.Component;
  const { decoded, act, ended, changeTick } = useMachine();
  const view = useCycle(), { p } = view;
  const c = act?.control;

  return (
    <Page>
      <div className="max-w-[1280px] mx-auto px-5 md:px-8 py-6 flex flex-col gap-8">
        <section aria-labelledby="sc-h" className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_300px] gap-x-10 gap-y-6">
          <div className="flex flex-col gap-5 min-w-0">
            <h2 id="sc-h" className="sr-only">Single-cycle datapath</h2>
            <NextInstruction />
            <DatapathFigure decoded={decoded} act={act} ended={ended} variant="full" inkKey={changeTick} />
          </div>
          <aside aria-label="Control signals" className="flex flex-col gap-3 xl:pt-1">
            <h3 className="m-0 text-[15px] font-bold">Control signals</h3>
            <p className="m-0 text-[13px] text-ink-2">Set by the Control unit from the opcode{decoded ? <> of <span className="mono">{decoded.mnemonic}</span></> : ''}.</p>
            <table className="w-full border-collapse border-y border-rule">
              <tbody>
                {isa.figure.signals.map((s) => {
                  const v = c ? String(c[s.name]) : '–';
                  const hot = c && c[s.name] !== 0 && v !== 'X'; // asserted, or a code of several bits
                  return (
                    <tr key={s.name} className="border-b border-rule last:border-b-0 align-top">
                      <td className="py-1.5 pr-2 mono text-[13px] font-semibold">{s.name}</td>
                      <td className={`py-1.5 pr-2 mono text-[13px] text-right ${hot ? 'text-control font-bold' : 'text-ink-3'}`}>{v}</td>
                      <td className="py-1.5 text-[12px] text-ink-3 leading-snug">{s.does}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {act?.taken !== null && act?.taken !== undefined && (
              <p className="m-0 text-[13px]"><span className="font-semibold">Branch {act.taken ? 'taken' : 'not taken'}</span>: next PC <span className="mono">{act.values.next}</span>.</p>
            )}
          </aside>
        </section>

        <section aria-labelledby="pl-h" className="flex flex-col gap-4 border-t border-rule pt-6">
          <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
            <div className="flex flex-col gap-1 mr-auto">
              <h2 id="pl-h" className="m-0 text-[20px] font-bold tracking-[-0.01em]">Five-stage pipeline</h2>
              <p className="m-0 text-[13.5px] text-ink-2 max-w-[70ch]">The same program, timed as if the five stages overlap. Each step adds the instruction just executed; the column marks the cycle it was fetched, or the one you choose below.</p>
            </div>
            <PipelineSettings />
          </div>
          {!p ? (
            <p className="caption">The five-stage view appears here once the simulator has started.</p>
          ) : (
            <>
              <div className="flex flex-col gap-1.5"><CycleLine view={view} /><Stages p={p} /></div>
              <PipelineDiagram p={p} figureNo={2} />
              <CycleScrubber view={view} />
              {(p.hazard?.kind || p.forwarding.length > 0) && (
                <div className="flex flex-col gap-1.5 text-[14px]">
                  {p.hazard?.kind && (
                    <p className="m-0"><span className="font-semibold text-correction">{HAZARDS[p.hazard.kind]}</span>
                      {p.hazard.text ? `: ${p.hazard.text}` : p.hazard.reg !== null ? ` on ${registerName(isa, p.hazard.reg)}` : ''}</p>
                  )}
                  {p.forwarding.map((f, i) => (
                    <p key={i} className="m-0"><span className="font-semibold text-control">Forwarding</span>: {registerName(isa, f.reg)} goes from the {f.from} latch straight to ALU input {f.to}, so nothing waits for write-back.</p>
                  ))}
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </Page>
  );
}
