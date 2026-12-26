'use client';

import { useEffect, useId, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { EngineError } from '@/lib/engine';
import { Newest } from '@/lib/newest';
import { engine, useStudio } from '@/lib/store';
import type { PipelineState } from '@/lib/types';

/** A cycle of the pipeline diagram that is looked at. */
export interface CycleView {
  /** The pipeline to show. It is that of `cycle` as soon as the simulator has answered. */
  p: PipelineState | undefined;
  cycle: number;
  /** The present cycle, in which the last instruction was fetched. */
  now: number;
  /** Whether the user has chosen a cycle since the program last moved. */
  chosen: boolean;
  /** Whether the program goes on from here, so that more will be fetched. */
  goesOn: boolean;
  /** During a run nothing can be chosen. */
  running: boolean;
  choose: (cycle: number) => void;
}

/** What the user looks at. `of` is the state that the cycle belongs to, so it is over as soon as the program moves on. */
interface Look { of: PipelineState; cycle: number; shown: PipelineState }

export function useCycle(): CycleView {
  const present = useStudio((s) => s.sim?.pipeline), state = useStudio((s) => s.sim?.state);
  const running = state === 'running', now = present?.cycle ?? 0;
  const [look, setLook] = useState<Look | null>(null);
  const [asker] = useState(() => new Newest((cycle: number) => engine.pipeline(cycle),
    (shown) => setLook((l) => l && { ...l, shown }),
    (e) => {
      setLook(null);
      // Of anything else the engine's status says it
      if (e instanceof EngineError && e.kind === 'refused') useStudio.setState({ notice: { kind: 'error', text: e.message } });
    }));
  useEffect(() => () => asker.forget(), [asker, present, running]);
  // A run that is refused leaves the state as it was, and nobody would ask for the cycle again
  useEffect(() => { if (running) setLook(null); }, [running]);

  const current = !running && look?.of === present ? look : null;
  const choose = (cycle: number) => {
    if (!present || running) return;
    setLook({ of: present, cycle, shown: cycle === now ? present : current?.shown ?? present });
    if (cycle === now) asker.forget(); else asker.want(cycle);
  };
  return { p: current?.shown ?? present, cycle: current?.cycle ?? now, now, chosen: !!current, goesOn: state !== 'finished' && state !== 'error', running, choose };
}

/** Where a cycle is, seen from the present one. */
export function fromNow(cycle: number, now: number): string {
  const n = Math.abs(cycle - now);
  return !n ? 'now' : `${n} ${n === 1 ? 'cycle' : 'cycles'} ${cycle < now ? 'before' : 'after'} now`;
}

/** The heading of the five stages: which cycle they are from. */
export function CycleLine({ view: { p, now } }: { view: CycleView }) {
  if (!p?.trace.length) return null;
  return (
    <p className="m-0 text-[13px] text-ink-2">
      The stages in <span className={p.cycle === now ? 'font-semibold' : 'font-semibold text-control'}>cycle {p.cycle}</span>, {fromNow(p.cycle, now)}
    </p>
  );
}

/** How long a cycle must stay chosen before a screen reader hears about it, in ms. */
const REST = 600;

/** The text once it has stayed the same for a while, for a live region: a drag through many cycles is announced once. */
function useSettled(text: string): string {
  const [settled, setSettled] = useState('');
  useEffect(() => {
    const timer = setTimeout(() => setSettled(text), text ? REST : 0);
    return () => clearTimeout(timer);
  }, [text]);
  return settled;
}

const BUTTON = 'h-9 min-w-9 inline-flex items-center justify-center rounded-lg border border-edge bg-sheet text-ink text-[13px] hover:border-ink-3 hover:bg-paper aria-disabled:opacity-40 aria-disabled:hover:border-edge transition-colors';

/** A button that keeps the keyboard focus while it cannot be used, at the first or the last cycle. */
function Move({ off, onClick, ...props }: { off: boolean } & React.ComponentProps<'button'>) {
  return <button type="button" {...props} aria-disabled={off || undefined} tabIndex={off ? -1 : undefined} onClick={off ? undefined : onClick} />;
}

/** Below the pipeline diagram: moves its highlighted column, and with it the stages and the notes, to any of its cycles. */
export default function CycleScrubber({ view: { p, cycle, now, chosen, goesOn, running, choose } }: { view: CycleView }) {
  const id = useId();
  const said = useSettled(chosen && p?.cycle === cycle ? `The pipeline shows cycle ${cycle}, ${fromNow(cycle, now)}.` : '');
  if (!p?.trace.length) return null;
  const first = p.trace[0].if, last = Math.max(...p.trace.map((e) => e.wb ?? e.if));
  const go = (to: number) => () => choose(to);
  return (
    <div role="group" aria-label="Cycle of the pipeline diagram" className="relative flex flex-col gap-2 text-[13px] text-ink-2">
      {/* The text is not beside the slider, because its length changes and the slider would move under the pointer */}
      <p className="m-0"><label htmlFor={id} className="font-semibold text-ink">Cycle shown</label>: {cycle}, {fromNow(cycle, now)}</p>
      <div className="flex flex-wrap items-center gap-2">
        <Move className={BUTTON} off={running || cycle <= first} onClick={go(cycle - 1)} title="Previous cycle" aria-label="Previous cycle"><ChevronLeft size={17} strokeWidth={1.8} /></Move>
        <input id={id} type="range" min={first} max={last} step={1} value={cycle} onChange={(e) => choose(e.target.valueAsNumber)}
          aria-valuetext={`${cycle}, ${fromNow(cycle, now)}`} aria-disabled={running || undefined} tabIndex={running ? -1 : undefined}
          className="h-9 flex-1 basis-40 max-w-[640px] accent-[var(--control)] cursor-pointer aria-disabled:opacity-40" />
        <Move className={BUTTON} off={running || cycle >= last} onClick={go(cycle + 1)} title="Next cycle" aria-label="Next cycle"><ChevronRight size={17} strokeWidth={1.8} /></Move>
        <Move className={`${BUTTON} px-3`} off={running || cycle === now} onClick={go(now)}>Back to now</Move>
      </div>
      {p.cycle !== now && (
        <p className="m-0 max-w-[80ch]">
          The stages, the forwarding and the note about hazards are those of cycle {p.cycle}. The program has not moved: the single-cycle datapath and the registers still show it as it is now.
          {goesOn && p.cycle > now && ' Instructions that have not run yet are missing from the stages.'}
        </p>
      )}
      <p role="status" className="sr-only">{said}</p>
    </div>
  );
}
