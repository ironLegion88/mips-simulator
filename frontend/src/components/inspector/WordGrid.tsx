'use client';

import { asciiOf, hex, wordBytes } from '@/lib/format';
import Sideways from '@/components/ui/Sideways';

export interface WordGridProps {
  base: number;
  words: (number | undefined)[];
  changed?: Map<number, number>;
  marks?: Map<number, string>;
  view?: 'words' | 'bytes';
  tick?: number;
  perRow?: number;
}

/** Address | four words (or sixteen bytes) | ASCII, in the textbook's ruled-table style. */
export default function WordGrid({ base, words, changed, marks, view = 'words', tick = 0, perRow = 4 }: WordGridProps) {
  const rows: { addr: number; cells: (number | undefined)[] }[] = [];
  for (let i = 0; i < words.length; i += perRow) rows.push({ addr: (base + i * 4) >>> 0, cells: words.slice(i, i + perRow) });
  return (
    <Sideways label="Memory words" rest="the row">
      <table className="w-full border-collapse border-y border-rule mono text-[13px]">
        <thead>
          <tr className="text-[11.5px] text-ink-3 text-left border-b border-rule font-sans">
            <th className="py-1.5 pl-3 pr-4 font-semibold">Address</th>
            {Array.from({ length: perRow }, (_, i) => <th key={i} className="py-1.5 pr-4 font-semibold">+{(i * 4).toString(16).toUpperCase()}</th>)}
            <th className="py-1.5 pr-3 font-semibold">ASCII, in memory order</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.addr} className="border-b border-rule last:border-b-0">
              <td className="py-1 pl-3 pr-4 text-ink-3 whitespace-nowrap">{hex(r.addr)}</td>
              {r.cells.map((v, i) => {
                const a = (r.addr + i * 4) >>> 0;
                const was = changed?.get(a);
                const mark = marks?.get(a);
                return (
                  <td key={a + ':' + (was !== undefined ? tick : 0)} className={`py-1 pr-4 whitespace-nowrap ${was !== undefined ? 'bg-control-tint settle font-semibold' : ''}`} title={mark}>
                    <span className={`inline-flex items-center gap-1.5 ${mark ? 'rounded px-1 -mx-1 ring-1 ring-ink/50' : ''}`}>
                      {v === undefined ? <span className="text-ink-3">········</span> : view === 'words'
                        ? <span className={v === 0 && was === undefined ? 'text-ink-3' : ''}>{hex(v).slice(2)}</span>
                        : <span>{wordBytes(v).map((b) => b.toString(16).toUpperCase().padStart(2, '0')).join(' ')}</span>}
                      {mark && <span className="font-sans text-[10.5px] font-semibold text-ink-2">{mark}</span>}
                    </span>
                    {was !== undefined && <span className="was block text-[11px]">{hex(was).slice(2)}</span>}
                  </td>
                );
              })}
              <td className="py-1 pr-3 text-ink-2 whitespace-pre">{r.cells.map((v) => (v === undefined ? '····' : asciiOf(v))).join('')}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Sideways>
  );
}
