'use client';

import { useIsa } from '@/lib/store';
import { pipelineLayout, type Block } from '@/lib/timing';
import type { PipelineState, StageName } from '@/lib/types';
import Sideways from '@/components/ui/Sideways';

const COL = 62, ROW = 40, TOP = 34, GW = 42, GH = 24;

const UNIT: Record<StageName, string> = { IF: 'IM', ID: 'Reg', EX: 'ALU', MEM: 'DM', WB: 'Reg' };

/** An instruction in a stage. Length is duration: its block runs from its first cycle to its last. */
function Glyph({ block: { stage, col, cols, held, late }, y, shade, idle, breaks }: { block: Block; y: number; shade?: 'left' | 'right' | 'full'; idle: boolean; breaks: number[] }) {
  const gx = col * COL + (COL - GW) / 2, gy = y + (ROW - GH) / 2, w = cols * COL - (COL - GW), base = gy + 16;
  const red = late && !idle, inset = red && shade === 'full' ? 0.75 : 0; // the shade leaves the red outline free
  const unit = red ? { style: { fill: 'var(--correction-tint)', stroke: 'var(--correction)', strokeWidth: 1.5 } } : { className: idle ? 'unit idle' : 'unit' };
  const line = red ? 'var(--correction)' : idle ? 'var(--wire-idle)' : 'var(--ink)';
  return (
    <g>
      {stage === 'EX'
        ? <path d={`M${gx} ${gy} L${gx + w} ${gy + 6} L${gx + w} ${gy + GH - 6} L${gx} ${gy + GH} L${gx} ${gy + 15} L${gx + 6} ${gy + 12} L${gx} ${gy + 9} Z`} {...unit} />
        : <rect x={gx} y={gy} width={w} height={GH} rx={2} {...unit} />}
      {shade && <rect x={gx + (shade === 'right' ? GW / 2 : inset)} y={gy + inset} width={(shade === 'full' ? GW : GW / 2) - inset} height={GH - 2 * inset} rx={shade === 'full' ? 2 : undefined}
        style={{ fill: 'var(--rule-2)', opacity: red ? 0.8 : undefined }} />}
      {stage !== 'EX' && !red && <rect x={gx} y={gy} width={w} height={GH} rx={2} {...unit} style={{ fill: 'none' }} />}
      <text x={gx + GW / 2 + (stage === 'EX' ? 3 : 0)} y={base} textAnchor="middle" className={idle ? 'ulabel sm idle' : 'ulabel sm'}>{UNIT[stage]}</text>
      {held > 0 && !idle && <text x={gx + w - 7} y={base} textAnchor="end" className="sig" style={red ? { fill: 'var(--correction)', fontWeight: 600 } : { fill: 'var(--ink-2)' }}>held {held}</text>}
      {breaks.map((c) => {
        const x = (c + 0.5) * COL, top = gy - 3, foot = gy + GH + 3;
        return (
          <g key={c} strokeWidth={1.5}>
            <path d={`M${x - 6} ${foot} L${x} ${top} L${x + 6} ${top} L${x} ${foot} Z`} fill="var(--paper)" />
            <path d={`M${x - 6} ${foot} L${x} ${top} M${x} ${foot} L${x + 6} ${top}`} fill="none" stroke={line} />
          </g>
        );
      })}
    </g>
  );
}

export default function PipelineDiagram({ p, figureNo }: { p: PipelineState; figureNo: number }) {
  const { decode, stageUse } = useIsa();
  const entries = p.trace;
  if (!entries.length) return <p className="caption">The pipeline fills as soon as the first instruction runs. Step once to see it.</p>;
  const { columns, rows, now } = pipelineLayout(p);
  const breaks = columns.flatMap((c, i) => (c.cut ? [i] : []));
  const behind = rows.some(({ entry, blocks }) => !entry.flushed && blocks.some((b) => b.held && !b.late));
  const W = columns.length * COL + 12, H = TOP + entries.length * ROW + 8;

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
        <Sideways label="Pipeline diagram" rest="the pipeline" part={[now * COL / W, (now + 1) * COL / W]} now={p.cycle}>
          <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} className="fig max-w-none" role="img" aria-label={`Multi-cycle pipeline diagram, with cycle ${p.cycle} highlighted`}>
            {columns.map(({ cycle, cut }, i) => {
              const x = i * COL, on = i === now;
              return (
                <g key={cycle}>
                  {on && <rect x={x} y={TOP - 6} width={COL} height={H - TOP + 2} style={{ fill: 'var(--control-tint)' }} />}
                  {on && <line x1={x + COL} x2={x + COL} y1={TOP - 6} y2={H} style={{ stroke: 'var(--ink)', strokeWidth: 1.5 }} />}
                  <text x={x + COL / 2} y={18} textAnchor="middle" className={on ? 'sig on' : 'sig'} style={on ? { fill: 'var(--ink)' } : undefined}>{!cut ? cycle : on ? `…${p.cycle}…` : '…'}</text>
                  <line x1={x} x2={x} y1={TOP - 6} y2={H} style={{ stroke: 'var(--rule)' }} />
                </g>
              );
            })}
            {rows.map(({ entry: e, blocks }, row) => {
              const use = stageUse(decode(e.word));
              const shade: Partial<Record<StageName, 'left' | 'right' | 'full'>> = e.flushed ? {} : {
                IF: 'full', ID: use.reads ? 'right' : undefined, MEM: use.mem ? 'full' : undefined, WB: use.writes ? 'left' : undefined,
              };
              const y = TOP + row * ROW, end = blocks[blocks.length - 1];
              return (
                <g key={e.seq}>
                  {blocks.map((b) => <Glyph key={b.stage} block={b} y={y} shade={shade[b.stage]} idle={e.flushed} breaks={breaks.filter((c) => c >= b.col && c < b.col + b.cols)} />)}
                  {e.flushed && <text x={(end.col + end.cols) * COL + 6} y={y + ROW / 2 + 4} className="sig" style={{ fill: 'var(--correction)' }}>flushed</text>}
                </g>
              );
            })}
          </svg>
        </Sideways>
      </div>
      <figcaption className="caption max-w-[80ch]">
        <b>Figure {figureNo}.</b> The last {entries.length} instructions through the five-stage pipeline, one column per clock cycle; the highlighted column is cycle {p.cycle}.
        A shaded half of <span className="mono not-italic">Reg</span> means read (right) or write (left), a shaded <span className="mono not-italic">DM</span> means memory is used, and a stage that takes several cycles is as long as it lasts.
        {behind && ' It is red where the instruction waits for a value, a cache or a slow unit, and grey where the instruction ahead is in its way.'}
        {breaks.length > 0 && ' Under “…” the diagram leaves out cycles in which nothing moves.'}
      </figcaption>
    </figure>
  );
}
