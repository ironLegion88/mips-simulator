'use client';

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { CornerDownLeft } from 'lucide-react';
import { wanted } from '@/lib/format';
import { isLive, useIsa, useStudio } from '@/lib/store';

export default function Console() {
  const { nothingPrinted, differences } = useIsa();
  const sim = useStudio((s) => s.sim);
  const [value, setValue] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);
  const logRef = useRef<HTMLPreElement>(null);
  const waiting = useStudio((s) => isLive(s) && s.sim?.state === 'input_wait');
  // The backend keeps waiting after input it cannot parse and says why in `error`.
  const rejected = waiting && !!sim?.error;
  const kind = sim?.input_kind ?? null;
  const output = sim?.output ?? '';

  // Not while the arrow keys go along the tabs: they would end here
  useEffect(() => { if (waiting && !document.activeElement?.matches('#tab-console:focus-visible')) inputRef.current?.focus(); }, [waiting]);
  useEffect(() => { logRef.current?.scrollTo({ top: logRef.current.scrollHeight }); }, [output]);

  // Not `disabled`, which would drop the keyboard focus as soon as the program goes on
  const closed = { 'aria-disabled': !waiting || undefined, tabIndex: waiting ? undefined : -1 };

  const send = () => {
    if (!waiting) return;
    void useStudio.getState().provideInput(value);
    setValue('');
  };

  return (
    <div className="flex flex-col gap-3 h-full min-h-[220px]">
      <pre ref={logRef} role="log" aria-label="Program output" tabIndex={0}
        className="flex-1 min-h-[140px] m-0 p-3 rounded-lg border border-rule bg-sheet mono text-[13.5px] leading-6 whitespace-pre-wrap break-words overflow-auto">
        {!!sim?.output_dropped && <span className="block mb-2 text-ink-3 font-sans text-[12.5px]">The first {sim.output_dropped.toLocaleString('en-US')} characters are no longer kept.</span>}
        {output ? output : <span className="text-ink-3 font-sans text-[13px]">{nothingPrinted}</span>}
        {sim?.state === 'finished' && <span className="block mt-2 text-ink-3 font-sans text-[12.5px]">{sim.termination_reason ?? `Program finished${sim.exit_code !== null && sim.exit_code !== undefined ? ` with exit code ${sim.exit_code}` : ''}.`}</span>}
        {sim?.state === 'error' && sim.error && <span className="block mt-2 text-correction font-sans text-[13px]">{sim.error}</span>}
      </pre>
      <form onSubmit={(e) => { e.preventDefault(); send(); }} className="flex items-end gap-2">
        <label className="flex-1 flex flex-col gap-1">
          <span className={`text-[12.5px] ${waiting ? 'text-control font-semibold' : 'text-ink-3'}`}>
            {waiting ? `The program is waiting for ${wanted(kind, true)}` : 'Input opens when the program calls a read syscall'}
          </span>
          <input ref={inputRef} value={value} onChange={(e) => setValue(e.target.value)} readOnly={!waiting} {...closed}
            inputMode={kind === 'int' ? 'numeric' : kind === 'float' || kind === 'double' ? 'decimal' : 'text'}
            maxLength={kind === 'char' ? 1 : undefined}
            aria-invalid={rejected ? true : undefined} aria-describedby={rejected ? 'console-input-error' : undefined}
            className={`h-10 px-3 rounded-lg border bg-sheet mono text-[14px] aria-disabled:opacity-60 ${rejected ? 'border-correction ring-2 ring-correction/20' : waiting ? 'border-control ring-2 ring-control/20' : 'border-edge'}`} />
          {rejected && <span id="console-input-error" role="alert" className="text-[12.5px] text-correction">{sim?.error}</span>}
        </label>
        <button type="submit" {...closed} className="h-10 px-4 inline-flex items-center gap-2 rounded-lg bg-plate text-plate-ink font-semibold text-[13px] aria-disabled:opacity-40">
          Send <CornerDownLeft size={15} />
        </button>
      </form>
      {rejected && (
        <p className="m-0 text-[12.5px] text-ink-2">
          {differences.refusedInput}; Opcodile lets you try again. <Link href={`/learn#${differences.anchor}`} className="text-control underline">Differences from {differences.from}</Link>
        </p>
      )}
    </div>
  );
}
