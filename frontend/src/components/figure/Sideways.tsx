'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { MoveHorizontal } from 'lucide-react';

interface Props {
  /** What the reader scrolls, as in "Datapath figure". */
  label: string;
  /** What there is more of off the screen, as in "the datapath". */
  rest: string;
  /** The part that matters now, as fractions of the figure's width. It is brought into view whenever `now` changes. */
  part: readonly [left: number, right: number] | null;
  now: unknown;
  /** Put that part in the middle even if it is in view already. */
  centre?: boolean;
  children: React.ReactNode;
}

/** A figure that may be wider than its column: it scrolls sideways, with the arrow keys too, and fades at an edge where it goes on. */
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
    if (!centre && left >= el.scrollLeft && right <= el.scrollLeft + el.clientWidth) return;
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    el.scrollTo({ left: Math.max(0, (left + right) / 2 - el.clientWidth / 2), behavior: reduce ? 'auto' : 'smooth' });
  }, [from, to, now, centre]);

  const wide = edges.left || edges.right;
  const fade = edges.left && edges.right ? 'linear-gradient(to right, transparent, black 7%, black 93%, transparent)'
    : edges.right ? 'linear-gradient(to right, black 90%, transparent)' : edges.left ? 'linear-gradient(to right, transparent, black 10%)' : undefined;
  return (
    <>
      <div ref={scroller} onScroll={measure} className="overflow-x-auto -mx-1 px-1" style={fade ? { maskImage: fade, WebkitMaskImage: fade } : undefined}
        role={wide ? 'region' : undefined} aria-label={wide ? `${label}, scrolls sideways` : undefined} tabIndex={wide ? 0 : undefined}>
        {children}
      </div>
      {wide && (
        <p className="m-0 flex items-center gap-1.5 text-[12.5px] text-ink-3"><MoveHorizontal size={14} aria-hidden="true" />Swipe the figure sideways for the rest of {rest}.</p>
      )}
    </>
  );
}
