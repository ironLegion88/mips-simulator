'use client';

import NextInstruction from '@/components/code/NextInstruction';
import DatapathFigure from '@/components/figure/DatapathFigure';
import PipelineDiagram from '@/components/figure/PipelineDiagram';
import { anyRegName, decode } from '@/lib/mips';
import { useStudio } from '@/lib/store';
import { useMachine } from '@/lib/useMachine';
import type { Control } from '@/lib/mips';
import type { SimConfig, StageName } from '@/lib/types';

const SIGNALS: { k: keyof Control; does: string }[] = [
  { k: 'RegDst', does: 'write rd (1) or rt (0)' },
  { k: 'ALUSrc', does: 'ALU input B is the immediate (1) or a register (0)' },
  { k: 'MemtoReg', does: 'write back memory data (1) or the ALU result (0)' },
  { k: 'RegWrite', does: 'the register file is written' },
  { k: 'MemRead', does: 'data memory is read' },
  { k: 'MemWrite', does: 'data memory is written' },
  { k: 'Branch', does: 'a taken branch may replace PC + 4' },
  { k: 'Jump', does: 'the jump target replaces PC + 4' },
  { k: 'ALUOp', does: 'tells ALU control which operation family' },
];

const PREDICTORS: { v: SimConfig['predictor']; label: string }[] = [
  { v: 'not-taken', label: 'Always not taken' },
  { v: 'taken', label: 'Always taken' },
  { v: '1bit', label: '1-bit history' },
  { v: '2bit', label: '2-bit saturating' },
];

function Stages() {
  const p = useStudio((s) => s.sim?.pipeline);
  if (!p) return null;
  const names: StageName[] = ['IF', 'ID', 'EX', 'MEM', 'WB'];
  return (
    <ol className="m-0 p-0 list-none grid grid-cols-2 sm:grid-cols-5 gap-2" aria-label={`Pipeline occupancy at cycle ${p.cycle}`}>
      {names.map((n) => {
        const slot = p.stages[n];
        const text = !slot ? 'empty' : slot.bubble ? `bubble${slot.reason ? ` (${slot.reason})` : ''}` : decode(slot.word).text;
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
  const { decoded, act, changeTick } = useMachine();
  const sim = useStudio((s) => s.sim);
  const p = sim?.pipeline;
  const cfg = sim?.config;
  const c = act?.control;

  return (
    <div className="h-full overflow-auto">
      <div className="max-w-[1280px] mx-auto px-5 md:px-8 py-6 flex flex-col gap-8">
        <section aria-labelledby="sc-h" className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_300px] gap-x-10 gap-y-6">
          <div className="flex flex-col gap-5 min-w-0">
            <h2 id="sc-h" className="sr-only">Single-cycle datapath</h2>
            <NextInstruction />
            <DatapathFigure decoded={decoded} act={act} variant="full" inkKey={changeTick} />
          </div>
          <aside aria-label="Control signals" className="flex flex-col gap-3 xl:pt-1">
            <h3 className="m-0 text-[15px] font-bold">Control signals</h3>
            <p className="m-0 text-[13px] text-ink-2">Set by the Control unit from the opcode{decoded ? <> of <span className="mono">{decoded.mnemonic}</span></> : ''}.</p>
            <table className="w-full border-collapse border-y border-rule">
              <tbody>
                {SIGNALS.map((s) => {
                  const v = c ? String(c[s.k]) : '–';
                  const hot = c && (c[s.k] === 1 || (s.k === 'ALUOp' && v !== 'X'));
                  return (
                    <tr key={s.k} className="border-b border-rule last:border-b-0 align-top">
                      <td className="py-1.5 pr-2 mono text-[13px] font-semibold">{s.k}</td>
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
              <p className="m-0 text-[13.5px] text-ink-2 max-w-[70ch]">The same program, timed as if the five stages overlap. Each step adds the instruction just executed; the column marks the cycle it was fetched.</p>
            </div>
            {cfg && (
              <div className="flex flex-wrap items-center gap-4">
                <label className="inline-flex items-center gap-2 text-[13.5px] cursor-pointer">
                  <input type="checkbox" checked={cfg.forwarding} onChange={(e) => void useStudio.getState().setConfig({ forwarding: e.target.checked })} className="w-4 h-4 accent-[var(--plate)]" />
                  Forwarding
                </label>
                <label className="inline-flex items-center gap-2 text-[13.5px]">
                  Branch predictor
                  <select value={cfg.predictor} onChange={(e) => void useStudio.getState().setConfig({ predictor: e.target.value as SimConfig['predictor'] })}
                    className="h-9 px-2.5 rounded-lg border border-rule-2 bg-sheet text-[13.5px]">
                    {PREDICTORS.map((x) => <option key={x.v} value={x.v}>{x.label}</option>)}
                  </select>
                </label>
              </div>
            )}
          </div>
          {!p ? (
            <p className="caption">The connected simulator does not report pipeline timing yet. Update the backend to see the five-stage view.</p>
          ) : (
            <>
              <Stages />
              {(p.hazard?.kind || p.forwarding.length > 0) && (
                <div className="flex flex-col gap-1.5 text-[14px]">
                  {p.hazard?.kind && (
                    <p className="m-0"><span className="font-semibold text-correction">{p.hazard.kind === 'load-use' ? 'Load-use hazard' : p.hazard.kind === 'mispredict' ? 'Branch mispredicted' : p.hazard.kind === 'raw' ? 'Data hazard' : p.hazard.kind === 'jump' ? 'Jump' : 'Branch'}</span>
                      {p.hazard.text ? `: ${p.hazard.text}` : p.hazard.reg !== null ? ` on ${anyRegName(p.hazard.reg)}` : ''}</p>
                  )}
                  {p.forwarding.map((f, i) => (
                    <p key={i} className="m-0"><span className="font-semibold text-control">Forwarding</span>: {anyRegName(f.reg)} goes from the {f.from} latch straight to ALU input {f.to}, so nothing waits for write-back.</p>
                  ))}
                </div>
              )}
              <PipelineDiagram p={p} figureNo={2} />
            </>
          )}
        </section>
      </div>
    </div>
  );
}
