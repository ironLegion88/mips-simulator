'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { MoveHorizontal } from 'lucide-react';

interface Props {
  /** What scrolls, as in "Datapath figure". */
  label: string;
  /** What there is more of off the screen, as in "the datapath". */
  rest: string;
  /** The part that matters now, as fractions of the whole width. It is brought into view whenever `now` changes. */
  part?: readonly [left: number, right: number] | null;
  now?: unknown;
  /** Put that part in the middle even if it is in view already. */
  centre?: boolean;
  children: React.ReactNode;
}

/** How much of the width fades at an edge where there is more. */
const FADE = 0.1;

/** A figure or table that may be wider than its column: it scrolls sideways, with the arrow keys too, and fades at an edge where it goes on. */
export default function Sideways({ label, rest, part, now, centre = false, children }: Props) {
  const scroller = useRef<HTMLDivElement>(null);
  const [edges, setEdges] = useState({ left: false, right: false });
  const measure = useCallback(() => {
    const el = scroller.current;
    if (!el) return;
    setEdges({ left: el.scrollLeft > 4, right: el.scrollLeft + el.clientWidth < el.scrollWidth - 4 });
  }, []);
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    if (el.firstElementChild) ro.observe(el.firstElementChild);
    return () => ro.disconnect();
  }, [measure]);

  const [from, to] = part ?? [null, null];
  useEffect(() => {
    const el = scroller.current;
    if (!el || from === null || to === null || el.scrollWidth <= el.clientWidth + 4) return;
    const left = from * el.scrollWidth, right = to * el.scrollWidth;
    const fade = FADE * el.clientWidth;
    if (!centre && left >= el.scrollLeft + fade && right <= el.scrollLeft + el.clientWidth - fade) return;
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    el.scrollTo({ left: Math.max(0, (left + right) / 2 - el.clientWidth / 2), behavior: reduce ? 'auto' : 'smooth' });
  }, [from, to, now, centre]);

  const wide = edges.left || edges.right;
  const mask = wide ? `linear-gradient(to right, ${edges.left ? 'transparent' : 'black'}, black ${FADE * 100}%, black ${100 - FADE * 100}%, ${edges.right ? 'transparent' : 'black'})` : undefined;
  return (
    <div className="flex flex-col gap-2 min-w-0">
      {/* The mask would hide an outline of the element it is on */}
      <div className="-mx-1 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 outline-(--focus)">
        <div ref={scroller} onScroll={measure} className="relative overflow-x-auto px-1 outline-none" style={{ maskImage: mask, WebkitMaskImage: mask }}
          role={wide ? 'region' : undefined} aria-label={wide ? `${label}, scrolls sideways` : undefined} tabIndex={wide ? 0 : undefined}>
          {children}
        </div>
      </div>
      {wide && (
        <p className="m-0 flex items-center gap-1.5 text-[12.5px] text-ink-3"><MoveHorizontal size={14} aria-hidden="true" />Scroll sideways for the rest of {rest}.</p>
      )}
    </div>
  );
}
