'use client';

import { useState } from 'react';
import { fmt, hex, type NumFormat } from '@/lib/format';
import { REG_NAMES, regRole } from '@/lib/mips';
import { useMachine } from '@/lib/useMachine';

export function FormatSwitch({ value, onChange, options = ['hex', 'dec', 'udec'] }: { value: NumFormat; onChange: (f: NumFormat) => void; options?: NumFormat[] }) {
  const names: Record<NumFormat, string> = { hex: 'Hex', dec: 'Signed', udec: 'Unsigned', bin: 'Binary' };
  return (
    <div role="radiogroup" aria-label="Number format" className="inline-flex p-0.5 rounded-lg bg-figure">
      {options.map((o) => (
        <button key={o} role="radio" aria-checked={value === o} onClick={() => onChange(o)}
          className={`h-7 px-2.5 rounded-md text-[12.5px] ${value === o ? 'bg-sheet text-ink font-semibold' : 'text-ink-2 hover:text-ink'}`}>
          {names[o]}
        </button>
      ))}
    </div>
  );
}

export default function Registers() {
  const { regs, changed, sim, pc, changeTick, live } = useMachine();
  const [f, setF] = useState<NumFormat>('hex');
  const hilo = (k: 'hi' | 'lo') => (live && sim ? sim[k] : 0);
  const hiloChanged = (k: 'hi' | 'lo') => !!sim?.last_change?.[k];

  const row = (n: number) => {
    const v = regs[n] ?? 0;
    const was = changed.get(n);
    const isChanged = was !== undefined;
    return (
      <tr key={n + ':' + (isChanged ? changeTick : 0)} className={`border-b border-rule last:border-b-0 ${isChanged ? 'bg-control-tint settle' : ''}`}>
        <td className="py-1 pl-3 pr-2 mono text-[12px] text-ink-3 w-8 text-right">{n}</td>
        <td className="py-1 pr-2 mono text-[13px] font-semibold w-14">{REG_NAMES[n]}</td>
        <td className="py-1 pr-2 text-[12px] text-ink-3 whitespace-nowrap">{regRole(n)}</td>
        <td className={`py-1 pr-3 mono text-[13px] text-right ${v === 0 && !isChanged ? 'text-ink-3' : 'text-ink'} ${isChanged ? 'font-semibold' : ''}`}>
          {fmt(v, f)}
          {isChanged && <span className="was block text-[11px] leading-tight">{fmt(was, f)}</span>}
        </td>
      </tr>
    );
  };

  return (
    <div className="flex flex-col gap-3 min-w-0">
      <div className="flex items-center gap-3 flex-wrap">
        <dl className="flex items-center gap-2 flex-wrap">
          <div className="flex items-baseline gap-2 h-8 px-2.5 rounded-md bg-highlight/80 text-[#1B1F24]">
            <dt className="text-[12px] font-semibold">PC</dt><dd className="mono text-[13px] m-0">{hex(pc)}</dd>
          </div>
          {(['hi', 'lo'] as const).map((k) => (
            <div key={k} className={`flex items-baseline gap-2 h-8 px-2.5 rounded-md border border-rule ${hiloChanged(k) ? 'bg-control-tint' : ''}`}>
              <dt className="text-[12px] font-semibold uppercase">{k}</dt><dd className="mono text-[13px] m-0">{fmt(hilo(k), f)}</dd>
            </div>
          ))}
        </dl>
        <span className="flex-1" />
        <FormatSwitch value={f} onChange={setF} />
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-x-4 border-y border-rule">
        <table className="w-full border-collapse"><caption className="sr-only">Registers 0 to 15</caption><tbody>{Array.from({ length: 16 }, (_, i) => row(i))}</tbody></table>
        <table className="w-full border-collapse lg:border-l lg:border-rule"><caption className="sr-only">Registers 16 to 31</caption><tbody>{Array.from({ length: 16 }, (_, i) => row(i + 16))}</tbody></table>
      </div>
      {changed.size > 0 && (
        <p className="text-[12.5px] text-ink-3">
          Changed by the last step: {[...changed.keys()].map((n) => REG_NAMES[n]).join(', ')}. The old value is struck through.
        </p>
      )}
    </div>
  );
}
