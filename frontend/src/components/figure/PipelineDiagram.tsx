'use client';

import { stageUse } from '@/isa/mips32/activate';
import { decode } from '@/isa/mips32/decode';
import type { PipelineState } from '@/lib/types';
import Sideways from '@/components/ui/Sideways';

const COL = 62, ROW = 40, TOP = 34, GW = 42, GH = 24;

function Glyph({ kind, x, y, shade, idle = false }: { kind: 'IM' | 'Reg' | 'ALU' | 'DM' | 'WB'; x: number; y: number; shade: 'none' | 'left' | 'right' | 'full'; idle?: boolean }) {
  const gx = x + (COL - GW) / 2, gy = y + (ROW - GH) / 2;
  if (kind === 'ALU') {
    const p = `M${gx} ${gy} L${gx + GW} ${gy + 6} L${gx + GW} ${gy + GH - 6} L${gx} ${gy + GH} L${gx} ${gy + 15} L${gx + 6} ${gy + 12} L${gx} ${gy + 9} Z`;
    return <g><path d={p} className="unit shade" /><text x={gx + GW / 2 + 3} y={gy + 16} textAnchor="middle" className="ulabel sm">ALU</text></g>;
  }
  const label = kind === 'WB' ? 'Reg' : kind;
  return (
    <g>
      <rect x={gx} y={gy} width={GW} height={GH} rx={2} className={idle ? 'unit idle' : 'unit'} />
      {shade === 'full' && <rect x={gx} y={gy} width={GW} height={GH} rx={2} style={{ fill: 'var(--rule-2)' }} />}
      {shade === 'right' && <rect x={gx + GW / 2} y={gy} width={GW / 2} height={GH} style={{ fill: 'var(--rule-2)' }} />}
      {shade === 'left' && <rect x={gx} y={gy} width={GW / 2} height={GH} style={{ fill: 'var(--rule-2)' }} />}
      <rect x={gx} y={gy} width={GW} height={GH} rx={2} className={idle ? 'unit idle' : 'unit'} style={{ fill: 'none' }} />
      <text x={gx + GW / 2} y={gy + 16} textAnchor="middle" className={idle ? 'ulabel sm idle' : 'ulabel sm'}>{label}</text>
    </g>
  );
}

export default function PipelineDiagram({ p, figureNo }: { p: PipelineState; figureNo: number }) {
  const entries = p.trace;
  if (!entries.length) return <p className="caption">The pipeline fills as soon as the first instruction runs. Step once to see it.</p>;
  const start = Math.min(...entries.map((e) => e.if));
  const last = Math.max(p.cycle, ...entries.map((e) => e.wb ?? e.mem ?? e.ex ?? e.id ?? e.if));
  const cols = last - start + 1;
  const W = cols * COL + 12, H = TOP + entries.length * ROW + 8;
  const cx = (c: number) => (c - start) * COL;

  return (
    <figure className="m-0 flex flex-col gap-2 min-w-0">
      <div className="grid grid-cols-[128px_minmax(0,1fr)] sm:grid-cols-[228px_minmax(0,1fr)]">
        {/* Beside what scrolls, so that every row keeps its name */}
        <div style={{ paddingTop: TOP }} className="relative">
          <span className="absolute left-0 top-1.5 mono text-[11px] text-(--figure-ink)">cycle</span>
          <ol className="m-0 p-0 list-none" aria-label="Instructions in the pipeline diagram">
            {entries.map((e) => {
              const { text } = decode(e.word);
              return <li key={e.seq} style={{ height: ROW }} title={text} className={`flex items-center pr-2 mono text-[11.5px] ${e.flushed ? 'text-ink-3 line-through' : ''}`}><span className="truncate">{text}</span></li>;
            })}
          </ol>
        </div>
        <Sideways label="Pipeline diagram" rest="the pipeline" part={[cx(p.cycle) / W, (cx(p.cycle) + COL) / W]} now={p.cycle}>
          <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} className="fig max-w-none" role="img" aria-label={`Multi-cycle pipeline diagram ending at cycle ${p.cycle}`}>
            {Array.from({ length: cols }, (_, i) => {
              const c = start + i;
              const now = c === p.cycle;
              return (
                <g key={c}>
                  {now && <rect x={cx(c)} y={TOP - 6} width={COL} height={H - TOP + 2} style={{ fill: 'var(--control-tint)' }} />}
                  {now && <line x1={cx(c) + COL} x2={cx(c) + COL} y1={TOP - 6} y2={H} style={{ stroke: 'var(--ink)', strokeWidth: 1.5 }} />}
                  <text x={cx(c) + COL / 2} y={18} textAnchor="middle" className={now ? 'sig on' : 'sig'} style={now ? { fill: 'var(--ink)' } : undefined}>{c}</text>
                  <line x1={cx(c)} x2={cx(c)} y1={TOP - 6} y2={H} style={{ stroke: 'var(--rule)' }} />
                </g>
              );
            })}
            {entries.map((e, row) => {
              const d = decode(e.word);
              const use = stageUse(d);
              const y = TOP + row * ROW;
              return (
                <g key={e.seq}>
                  <Glyph kind="IM" x={cx(e.if)} y={y} shade={e.flushed ? 'none' : 'full'} idle={e.flushed} />
                  {e.flushed && <text x={cx(e.if) + COL + 6} y={y + ROW / 2 + 4} className="sig" style={{ fill: 'var(--correction)' }}>flushed</text>}
                  {!e.flushed && e.id !== null && (e.stall > 0 && e.ex !== null ? (
                    // Length is duration: the decode stage holds the instruction for every stalled cycle,
                    // so its block stretches from its own column to the one before EX.
                    <g>
                      <rect x={cx(e.id) + (COL - GW) / 2} y={y + (ROW - GH) / 2} width={(e.ex - e.id) * COL - (COL - GW)} height={GH} rx={2}
                        style={{ fill: 'var(--correction-tint)', stroke: 'var(--correction)', strokeWidth: 1.5 }} />
                      {use.reads && <rect x={cx(e.id) + COL / 2} y={y + (ROW - GH) / 2} width={GW / 2} height={GH} style={{ fill: 'var(--rule-2)', opacity: 0.8 }} />}
                      <text x={cx(e.id) + COL / 2} y={y + (ROW - GH) / 2 + 16} textAnchor="middle" className="ulabel sm">Reg</text>
                      <text x={cx(e.id) + (COL - GW) / 2 + (e.ex - e.id) * COL - (COL - GW) - 7} y={y + (ROW - GH) / 2 + 16} textAnchor="end" className="sig" style={{ fill: 'var(--correction)', fontWeight: 600 }}>held {e.stall}</text>
                    </g>
                  ) : <Glyph kind="Reg" x={cx(e.id)} y={y} shade={use.reads ? 'right' : 'none'} />)}
                  {!e.flushed && e.ex !== null && <Glyph kind="ALU" x={cx(e.ex)} y={y} shade="none" />}
                  {!e.flushed && e.mem !== null && <Glyph kind="DM" x={cx(e.mem)} y={y} shade={use.mem ? 'full' : 'none'} />}
                  {!e.flushed && e.wb !== null && <Glyph kind="WB" x={cx(e.wb)} y={y} shade={use.writes ? 'left' : 'none'} />}
                </g>
              );
            })}
          </svg>
        </Sideways>
      </div>
      <figcaption className="caption max-w-[80ch]">
        <b>Figure {figureNo}.</b> The last {entries.length} instructions through the five-stage pipeline, one column per clock cycle; the highlighted column is cycle {p.cycle}.
        A shaded half of <span className="mono not-italic">Reg</span> means read (right) or write (left), a shaded <span className="mono not-italic">DM</span> means memory is used, and a stall stretches as long as it lasts.
      </figcaption>
    </figure>
  );
}
