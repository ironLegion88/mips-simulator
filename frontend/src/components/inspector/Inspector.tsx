'use client';

import { useMemo } from 'react';
import Link from 'next/link';
import { isLive, useStudio, type InspectorTab } from '@/lib/store';
import { useMachine } from '@/lib/useMachine';
import { DATA_BASE } from '@/lib/format';
import Registers from './Registers';
import Stack from './Stack';
import Console from './Console';
import { Cp0, Fpu } from './Coprocessors';
import WordGrid from './WordGrid';

const TABS: { id: InspectorTab; label: string }[] = [
  { id: 'registers', label: 'Registers' },
  { id: 'stack', label: 'Stack' },
  { id: 'memory', label: 'Data' },
  { id: 'console', label: 'Console' },
  { id: 'fpu', label: 'FPU' },
  { id: 'cp0', label: 'CP0' },
];

function DataSegment() {
  const { sim, changeTick, live } = useMachine();
  const mem = sim?.memory_view ?? {};
  const changed = useMemo(() => new Map((sim?.last_change?.memory ?? []).map((m) => [m.addr - (m.addr % 4), m.old])), [sim]);
  const addrs = Object.keys(mem).map(Number).filter((a) => a >= DATA_BASE && a < 0x10040000).sort((a, b) => a - b);
  if (!live || !addrs.length) return <p className="caption py-6">Words in <span className="mono">.data</span> appear here once the program is loaded. The full address space, the heap and the caches are in <Link href="/memory">Memory</Link>.</p>;
  const count = Math.min(64, Math.ceil((addrs[addrs.length - 1] - DATA_BASE + 4) / 4 / 4) * 4);
  const words = Array.from({ length: count }, (_, i) => mem[String(DATA_BASE + i * 4)]);
  return (
    <div className="flex flex-col gap-2">
      <WordGrid base={DATA_BASE} words={words} changed={changed} tick={changeTick} />
      <p className="text-[12.5px] text-ink-3">Words are shown as hex; ASCII reads the bytes in memory order (little-endian). <Link href="/memory">Open Memory</Link> to go to any address.</p>
    </div>
  );
}

/** The arrow keys, Home and End go from tab to tab; Tab goes on to the panel. */
function onTabKey(e: React.KeyboardEvent) {
  if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return; // Alt+Left is the browser's Back
  const at = TABS.findIndex((t) => t.id === useStudio.getState().inspector);
  const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: TABS.length - 1 }[e.key];
  if (to === undefined) return;
  e.preventDefault();
  const { id } = TABS[(to + TABS.length) % TABS.length];
  useStudio.getState().setInspector(id);
  document.getElementById(`tab-${id}`)?.focus();
}

export default function Inspector() {
  const tab = useStudio((s) => s.inspector);
  const unread = useStudio((s) => s.consoleUnread);
  const waiting = useStudio((s) => isLive(s) && s.sim?.state === 'input_wait');
  return (
    <section aria-label="Machine state" className="flex flex-col min-h-0 min-w-0">
      <div className="relative">
        {/* Not the tab list's own border: outside it, half of the selected tab's line would be cut off */}
        <div className="absolute inset-x-0 bottom-0 border-b border-rule" />
        <div role="tablist" aria-label="Machine state" onKeyDown={onTabKey} className="relative flex items-end gap-1 px-5 overflow-x-auto">
          {TABS.map((t) => {
            const on = tab === t.id;
            const alert = t.id === 'console' && (waiting || unread);
            return (
              <button key={t.id} role="tab" aria-selected={on} id={`tab-${t.id}`} aria-controls={on ? `panel-${t.id}` : undefined} tabIndex={on ? 0 : -1}
                onClick={() => useStudio.getState().setInspector(t.id)}
                className={`relative h-10 px-3 text-[13.5px] whitespace-nowrap border-b-2 ${on ? 'border-control text-ink font-semibold' : 'border-transparent text-ink-2 hover:text-ink'}`}>
                {t.label}
                {alert && <span className={`ml-1.5 inline-block w-2 h-2 rounded-full align-middle ${waiting ? 'bg-control motion-safe:animate-pulse' : 'bg-control'}`} role="img" aria-label={waiting ? 'waiting for input' : 'new output'} />}
              </button>
            );
          })}
        </div>
      </div>
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} tabIndex={0} className="relative flex-1 min-h-0 overflow-auto px-5 py-4">
        {tab === 'registers' && <Registers />}
        {tab === 'stack' && <Stack />}
        {tab === 'memory' && <DataSegment />}
        {tab === 'console' && <Console />}
        {tab === 'fpu' && <Fpu />}
        {tab === 'cp0' && <Cp0 />}
      </div>
    </section>
  );
}
