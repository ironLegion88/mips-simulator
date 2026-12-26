'use client';

import { useId } from 'react';

interface Props<T extends string> {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
  size?: 'sm' | 'md';
}

/**
 * One choice of a few, on a figure-grey track. Each option is a radio button under its label, so the
 * browser handles the keyboard: Tab reaches the choice once, and the arrow keys change it.
 */
export default function Segmented<T extends string>({ label, value, options, onChange, size = 'md' }: Props<T>) {
  const name = useId();
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex p-0.5 rounded-lg bg-figure">
      {options.map((o) => {
        const on = value === o.value;
        return (
          <label key={o.value} className={`relative inline-flex items-center rounded-md has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 outline-(--focus) ${size === 'sm' ? 'h-7 px-2.5 text-[12.5px]' : 'h-8 px-3 text-[13px]'} ${on ? 'bg-sheet text-ink font-semibold ring-1 ring-edge' : 'text-ink-2 hover:text-ink'}`}>
            <input type="radio" name={name} value={o.value} checked={on} onChange={() => onChange(o.value)} className="absolute inset-0 m-0 opacity-0 cursor-pointer" />
            {o.label}
          </label>
        );
      })}
    </div>
  );
}
