'use client';

import { hex } from '@/lib/format';
import Sideways from '@/components/ui/Sideways';
import { rtl, type Decoded, type FieldKind } from '@/lib/mips';

const KIND: Record<FieldKind, { cell: string; line: string; label: string }> = {
  ctl: { cell: 'bg-control-tint text-control', line: 'border-control', label: 'selects the operation' },
  reg: { cell: 'bg-sheet text-ink border border-rule-2', line: 'border-ink', label: 'names a register' },
  imm: { cell: 'bg-figure text-ink-2', line: 'border-ink-3', label: 'a constant' },
};

/** All 32 bits of one word, grouped into the fields the hardware reads. */
export default function BitDecoder({ d, address }: { d: Decoded; address?: number }) {
  const bits: { v: number; kind: FieldKind; pos: number }[] = [];
  let pos = 31;
  for (const f of d.fields) for (let i = 0; i < f.bits; i++, pos--) bits.push({ v: (d.word >>> pos) & 1, kind: f.kind, pos });
  const nibbles = hex(d.word).slice(2).split('');
  return (
    <figure className="m-0 flex flex-col gap-3 min-w-0">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <span className="mono text-[22px] font-semibold">{d.text}</span>
        <span className="text-[13px] text-ink-2">{d.format === 'R' ? 'R-format' : d.format === 'I' ? 'I-format' : d.format === 'J' ? 'J-format' : 'Coprocessor 1 format'}</span>
        <span className="mono text-[13px] text-ink-2">{hex(d.word)}{address !== undefined ? ` at ${hex(address)}` : ''}</span>
      </div>
      <Sideways label="Bits of the word" rest="the word">
        <div className="grid gap-[2px] min-w-[700px]" style={{ gridTemplateColumns: 'repeat(32, minmax(0, 1fr))' }}>
          {bits.map((b) => <span key={'i' + b.pos} className="text-center mono text-[10px] text-ink-3">{b.pos}</span>)}
          {bits.map((b) => <span key={'b' + b.pos} className={`h-9 grid place-items-center rounded mono text-[15px] ${KIND[b.kind].cell} ${b.v ? 'font-bold' : 'opacity-80'}`}>{b.v}</span>)}
          {d.fields.map((f) => (
            <span key={f.name} style={{ gridColumn: `span ${f.bits}` }} className={`flex flex-col gap-0.5 pt-1.5 px-1 border-t-2 ${KIND[f.kind].line} min-w-0`}>
              <span className="text-[12.5px] font-semibold truncate">{f.name}</span>
              <span className="mono text-[12px] text-ink-2 truncate" title={f.note}>{f.note}</span>
            </span>
          ))}
          {nibbles.map((n, i) => <span key={'n' + i} style={{ gridColumn: 'span 4' }} className="mt-1 h-7 grid place-items-center rounded border border-dashed border-rule-2 mono text-[13px]">{n}</span>)}
        </div>
      </Sideways>
      <figcaption className="caption">
        <b>Meaning.</b> <span className="mono not-italic text-ink">{rtl(d)}</span>
        <span className="block mt-1 text-[13px] text-ink-3">Blue fields select the operation, outlined fields name registers, grey fields hold constants. The dashed row reads the same 32 bits four at a time, as hex.</span>
      </figcaption>
    </figure>
  );
}
