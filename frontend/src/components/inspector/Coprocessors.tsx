'use client';

import { useState } from 'react';
import { doubleFromBits, floatFromBits, hex, shortFloat } from '@/lib/format';
import { useStudio } from '@/lib/store';

const EXC: Record<number, string> = {
  0: 'interrupt', 4: 'address error on load or fetch', 5: 'address error on store', 8: 'syscall', 9: 'breakpoint',
  10: 'reserved instruction', 12: 'arithmetic overflow', 13: 'trap', 15: 'floating-point exception',
};

function Unavailable({ what }: { what: string }) {
  return <p className="caption py-6">The connected simulator does not report {what} yet. Update the backend to see it here.</p>;
}

export function Fpu() {
  const sim = useStudio((s) => s.sim);
  const [mode, setMode] = useState<'single' | 'double'>('single');
  const fpu = sim?.fpu;
  if (!fpu) return <Unavailable what="Coprocessor 1 (FPU) registers" />;
  const changed = new Set(sim?.last_change?.fpu ?? []);
  const regs = fpu.registers;
  const rows = mode === 'single'
    ? regs.map((bits, i) => ({ name: `$f${i}`, value: shortFloat(floatFromBits(bits)), raw: hex(bits), ch: changed.has(i), zero: bits === 0 }))
    : Array.from({ length: 16 }, (_, k) => { const i = k * 2; return { name: `$f${i}`, value: shortFloat(doubleFromBits(regs[i + 1], regs[i])), raw: `${hex(regs[i + 1])} ${hex(regs[i]).slice(2)}`, ch: changed.has(i) || changed.has(i + 1), zero: regs[i] === 0 && regs[i + 1] === 0 }; });
  const half = Math.ceil(rows.length / 2);
  const table = (part: typeof rows) => (
    <table className="w-full border-collapse"><tbody>
      {part.map((r) => (
        <tr key={r.name} className={`border-b border-rule last:border-b-0 ${r.ch ? 'bg-control-tint' : ''}`}>
          <td className="py-1 pl-3 mono text-[13px] font-semibold w-14">{r.name}</td>
          <td className={`py-1 mono text-[13px] text-right ${r.zero ? 'text-ink-3' : ''} ${r.ch ? 'font-semibold' : ''}`}>{r.value}</td>
          <td className="py-1 pr-3 pl-3 mono text-[11.5px] text-ink-3 text-right hidden sm:table-cell">{r.raw}</td>
        </tr>
      ))}
    </tbody></table>
  );
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-3 flex-wrap">
        <span className="text-[13px] text-ink-2">Condition flag <span className="mono font-semibold text-ink">FCC = {fpu.fcc ? 1 : 0}</span></span>
        <span className="flex-1" />
        <div role="radiogroup" aria-label="Precision" className="inline-flex p-0.5 rounded-lg bg-figure">
          {(['single', 'double'] as const).map((m) => (
            <button key={m} role="radio" aria-checked={mode === m} onClick={() => setMode(m)}
              className={`h-7 px-2.5 rounded-md text-[12.5px] capitalize ${mode === m ? 'bg-sheet text-ink font-semibold' : 'text-ink-2'}`}>{m}</button>
          ))}
        </div>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-x-4 border-y border-rule">
        {table(rows.slice(0, half))}
        <div className="lg:border-l lg:border-rule">{table(rows.slice(half))}</div>
      </div>
      {mode === 'double' && <p className="text-[12.5px] text-ink-3">A double occupies an even–odd pair: $f0 and $f1 hold one value.</p>}
    </div>
  );
}

export function Cp0() {
  const sim = useStudio((s) => s.sim);
  const c = sim?.cp0;
  if (!c) return <Unavailable what="Coprocessor 0 registers" />;
  const code = (c.cause >>> 2) & 0x1f;
  const rows = [
    { n: 12, name: 'Status', v: c.status, note: `interrupts ${c.status & 1 ? 'enabled' : 'disabled'} · ${c.status & 2 ? 'exception level' : 'user level'}` },
    { n: 13, name: 'Cause', v: c.cause, note: c.cause ? `exception code ${code}: ${EXC[code] ?? 'other'}` : 'no exception pending' },
    { n: 14, name: 'EPC', v: c.epc, note: 'where execution resumes after eret' },
    { n: 8, name: 'BadVAddr', v: c.badvaddr, note: 'the address that caused the last address error' },
    { n: 9, name: 'Count', v: c.count, note: 'counts up once per instruction; MARS has no Count and reads 0' },
    { n: 11, name: 'Compare', v: c.compare, note: 'holds what mtc0 writes; no timer interrupt is raised' },
  ];
  return (
    <table className="w-full border-collapse border-y border-rule">
      <caption className="sr-only">Coprocessor 0 registers</caption>
      <tbody>
        {rows.map((r) => (
          <tr key={r.n} className="border-b border-rule last:border-b-0">
            <td className="py-2 pl-3 mono text-[12px] text-ink-3 w-10">${r.n}</td>
            <td className="py-2 font-semibold text-[13.5px] w-24">{r.name}</td>
            <td className={`py-2 mono text-[13px] w-28 ${r.v === 0 ? 'text-ink-3' : ''}`}>{r.name === 'Count' ? r.v : hex(r.v)}</td>
            <td className="py-2 pr-3 text-[13px] text-ink-2">{r.note}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
