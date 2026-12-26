'use client';

import { useEffect, useRef, useState } from 'react';
import { parseWhole } from '@/lib/format';
import { useStudio } from '@/lib/store';

// Settings with their name above them, as they stand in a row or a grid

const LABEL = 'flex flex-col gap-1 text-[12px] text-ink-2', BOX = 'h-9 w-full rounded-lg border border-edge bg-sheet text-[13px] text-ink';

interface SelectProps<T extends string | number> { label: string; value: T; options: readonly { value: T; label: string }[]; onChange: (value: T) => void }

export function SelectField<T extends string | number>({ label, value, options, onChange }: SelectProps<T>) {
  return (
    <label className={LABEL}>
      {label}
      <select value={value} onChange={(e) => onChange(options[e.target.selectedIndex].value)} className={`${BOX} px-2`}>
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </label>
  );
}

interface NumberProps { label: string; value: number; min: number; max: number; onChange: (value: number) => Promise<void> }

/**
 * A whole number. It is taken when Enter is pressed, when the field is left and at each step of the arrows, not while it
 * is typed. The field shows `value` again after that, so one that is refused goes back to what it was.
 */
export function NumberField({ label, value, min, max, onChange }: NumberProps) {
  const box = useRef<HTMLInputElement>(null);
  const [typed, setTyped] = useState<string | null>(null);
  const next = useRef<string | null>(null), busy = useRef(false);

  // Without dependencies, because it calls the newest onChange
  useEffect(() => {
    const el = box.current!;
    const take = async () => {
      next.current = el.value;
      if (busy.current) return; // the loop goes on with the newest number, as a key held down gives many
      busy.current = true;
      while (next.current !== null) {
        const text = next.current, n = parseWhole(text, min, max);
        next.current = null;
        if (n !== null) await onChange(n);
        else useStudio.setState({ notice: { kind: 'error', text: `“${label}” takes a whole number from ${min} to ${max}, so it was left as it was.` } });
        setTyped((now) => (now === text ? null : now));
      }
      busy.current = false;
    };
    // The browser's own event: React's onChange comes with every key
    el.addEventListener('change', take);
    return () => el.removeEventListener('change', take);
  });

  return (
    <label className={LABEL}>
      {label}
      <input ref={box} type="number" inputMode="numeric" min={min} max={max} step={1} value={typed ?? value} onChange={(e) => setTyped(e.target.value)}
        onBlur={() => { if (!busy.current) setTyped(null); }} onWheel={(e) => e.currentTarget.blur()} className={`${BOX} px-2.5 mono`} />
    </label>
  );
}
