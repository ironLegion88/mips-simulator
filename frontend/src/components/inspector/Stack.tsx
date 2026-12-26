'use client';

import { stackPointers, uncommented } from '@/isa/derive';
import { hex } from '@/lib/format';
import { lineForAddress, useIsa } from '@/lib/store';
import { useMachine } from '@/lib/useMachine';

export default function Stack() {
  const isa = useIsa(), { language } = isa, text = isa.environment.start.text;
  const { stack, frame } = stackPointers(isa);
  const { sim, regs, live, assembled, sourceLines, changeTick } = useMachine();
  const sp = regs[stack.n] >>> 0, fp = frame ? regs[frame.n] >>> 0 : 0;
  const mem = sim?.memory_view ?? {};
  const written = new Map((sim?.last_change?.memory ?? []).map((m) => [m.addr >>> 0, m.old]));
  const textEnd = text + (assembled?.machine_code.length ?? 0) * 4;

  const top = stack.start + 4;
  const bottom = Math.max(sp - 16, top - 4 * 48);
  const rows: number[] = [];
  for (let a = top - 4; a >= bottom; a -= 4) rows.push(a >>> 0);
  const used = Math.max(0, stack.start - sp); // a push moves the pointer first, so nothing is in the word it starts at

  if (!live) {
    return <p className="caption py-6">The stack appears once the program is running. <b>{stack.name}</b> starts at {hex(stack.start)} and the stack grows toward lower addresses as procedures push frames.</p>;
  }

  return (
    <div className="flex flex-col gap-3">
      <p className="text-[13px] text-ink-2">
        <span className="mono font-semibold text-ink">{stack.name}</span> = <span className="mono">{hex(sp)}</span> · {used} bytes in use · the stack grows downward.
      </p>
      <table className="w-full border-collapse border-y border-rule">
        <caption className="sr-only">Stack words from the top of the stack down to just below {stack.name}</caption>
        <thead>
          <tr className="text-[11.5px] text-ink-3 text-left border-b border-rule">
            <th className="py-1.5 pl-3 font-semibold">Address</th><th className="py-1.5 font-semibold">Value</th><th className="py-1.5 font-semibold">Reads as</th><th className="py-1.5 pr-3 text-right font-semibold">Pointer</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((a) => {
            const v = mem[String(a)];
            const inUse = a >= sp;
            const was = written.get(a);
            const isRet = v !== undefined && v >= text && v < textEnd && v % 4 === 0;
            const retLine = isRet ? lineForAddress(assembled, v) : null;
            return (
              <tr key={a + ':' + (was !== undefined ? changeTick : 0)} className={`border-b border-rule last:border-b-0 ${!inUse ? 'text-ink-3' : ''} ${was !== undefined ? 'bg-control-tint settle' : ''}`}>
                <td className="py-1 pl-3 mono text-[12.5px] text-ink-3">{hex(a)}</td>
                <td className={`py-1 mono text-[13px] ${was !== undefined ? 'font-semibold' : ''}`}>
                  {v === undefined ? <span className="text-ink-3">—</span> : hex(v)}
                  {was !== undefined && <span className="was ml-2 text-[11.5px]">{hex(was)}</span>}
                </td>
                <td className={`py-1 text-[12.5px] ${inUse ? 'text-ink-2' : ''}`}>
                  {retLine ? <>return address → line {retLine} <span className="mono text-ink-3">{uncommented(sourceLines[retLine - 1] ?? '', language)}</span></> : inUse && v !== undefined && v !== 0 ? <span className="mono">{v | 0}</span> : ''}
                </td>
                <td className="py-1 pr-3 text-right">
                  <span className="inline-flex gap-1">
                    {a === sp && <span className="mono text-[11.5px] px-1.5 rounded bg-ink text-paper">{stack.name}</span>}
                    {frame && a === fp && fp !== 0 && <span className="mono text-[11.5px] px-1.5 rounded border border-ink-3">{frame.name}</span>}
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
