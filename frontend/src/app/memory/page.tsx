'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import { ArrowDown, ArrowUp } from 'lucide-react';
import { hex, parseAddress } from '@/lib/format';
import { EngineError } from '@/lib/engine';
import { nameOf, regionOf, stackPointers, uncommented } from '@/isa/derive';
import { engine, lineForAddress, useIsa, useStudio } from '@/lib/store';
import { useMachine } from '@/lib/useMachine';
import WordGrid from '@/components/inspector/WordGrid';
import Page from '@/components/shell/Page';
import { NumberField, SelectField } from '@/components/ui/Fields';
import Segmented from '@/components/ui/Segmented';
import Sideways from '@/components/ui/Sideways';
import { nextOut } from '@/lib/timing';
import type { CacheConfig, CacheState, SimConfig } from '@/lib/types';

const WORDS = 64;

const SIZES = [1024, 2048, 4096, 8192, 16384].map((n) => ({ value: n, label: `${n / 1024} KiB` }));
const BLOCKS = [4, 8, 16, 32, 64].map((n) => ({ value: n, label: `${n} B` }));
const WAYS = [1, 2, 4, 8].map((n) => ({ value: n, label: n === 1 ? 'direct-mapped' : `${n}-way` }));
const WRITE_POLICIES = (['write-back', 'write-through'] as const).map((p) => ({ value: p, label: p }));
/** Which block of a full set makes room for a new one, and what the page says about it. */
const REPLACEMENT: Record<NonNullable<CacheConfig['replacement']>, { label: string; says: string }> = {
  lru: { label: 'LRU', says: 'In a full set, a miss replaces the block that was used longest ago (least recently used). It is marked “next”.' },
  fifo: { label: 'FIFO', says: 'In a full set, a miss replaces the block that came in first (first in, first out), even if it was used since. It is marked “next”.' },
  random: { label: 'random', says: 'In a full set, a miss replaces one of the blocks at random, so none is marked as the next.' },
};
const PENDING = 'These sets are those of the settings before: the new ones apply from the next load or reset.';
const NO_CHOICE = 'A direct-mapped cache has one place for each block, so there is nothing to choose: a miss replaces what is there.';
const REPLACEMENTS = (['lru', 'fifo', 'random'] as const).map((r) => ({ value: r, label: REPLACEMENT[r].label }));

function AddressMap({ target, go }: { target: number; go: (a: number) => void }) {
  const isa = useIsa(), { environment } = isa, { stack } = stackPointers(isa);
  const { regs, live } = useMachine();
  const at = regionOf(environment, target);
  return (
    <nav aria-label="Address space" className="flex flex-col gap-3 min-w-0">
      <h2 className="m-0 text-[15px] font-bold">Address space</h2>
      <p className="m-0 text-[12.5px] text-ink-3">High addresses at the top. Choose a region to show it.</p>
      <ol className="m-0 p-0 list-none flex flex-col gap-1.5">
        {environment.regions.filter((r) => r.name).map((r) => {
          const on = r === at;
          return (
            <li key={r.id}>
              <button onClick={() => go(r.id === 'stack' ? Math.max(0, (regs[stack.n] >>> 0) - 32) : r.base)}
                className={`w-full text-left rounded-lg border px-3 py-2.5 flex flex-col gap-0.5 transition-colors ${on ? 'border-ink bg-sheet' : 'border-edge hover:border-ink-3 hover:bg-sheet'}`}>
                <span className="flex items-baseline gap-2">
                  <span className="text-[13.5px] font-semibold">{r.name}</span>
                  <span className="flex-1" />
                  {live && r.pointer && <span className={`mono text-[11px] px-1.5 rounded ${r.pointer === 'pc' ? 'bg-highlight text-[#1B1F24]' : 'bg-ink text-paper'}`}>{nameOf(isa, r.pointer)}</span>}
                </span>
                <span className="mono text-[12px] text-ink-2">{hex(r.base)}</span>
                <span className="text-[12px] text-ink-3">{r.note}</span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

function TextView({ base }: { base: number }) {
  const { decode, language, environment: { start: { text: first } } } = useIsa();
  const { assembled, sourceLines, pc, live } = useMachine();
  const words = assembled?.machine_code ?? [];
  const start = Math.max(0, Math.floor((base - first) / 4));
  const rows = words.slice(start, start + WORDS);
  if (words.length && !rows.length) return <p className="caption">There are no instructions here: the last one of this program is at {hex(first + (words.length - 1) * 4)}.</p>;
  if (!rows.length) return <p className="caption">No program text yet. Assemble a program in Code and its instructions appear here, one word per line.</p>;
  return (
    <table className="w-full border-collapse border-y border-rule text-[13px]">
      <caption className="sr-only">Program text: one instruction per word</caption>
      <thead><tr className="text-[11.5px] text-ink-3 text-left border-b border-rule"><th className="py-1.5 pl-3 font-semibold">Address</th><th className="py-1.5 font-semibold">Word</th><th className="py-1.5 font-semibold">Decodes to</th><th className="py-1.5 pr-3 font-semibold">Source</th></tr></thead>
      <tbody>
        {rows.map((w, i) => {
          const a = (first + (start + i) * 4) >>> 0;
          const word = parseInt(w.hex, 16) >>> 0;
          const line = lineForAddress(assembled, a);
          const now = live && a === pc;
          return (
            <tr key={a} className={`border-b border-rule last:border-b-0 ${now ? 'bg-highlight text-[#1B1F24]' : ''}`}>
              <td className={`py-1 pl-3 mono ${now ? '' : 'text-ink-3'}`}>{hex(a)}</td>
              <td className="py-1 mono">{hex(word).slice(2)}</td>
              <td className="py-1 mono">{decode(word).text}</td>
              <td className={`py-1 pr-3 ${now ? '' : 'text-ink-3'}`}><span className="text-[12px] mr-2">{line ? `line ${line}` : ''}</span><span className="mono text-[12.5px]">{line ? uncommented(sourceLines[line - 1] ?? '', language) : ''}</span></td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function CachePanel() {
  const sim = useStudio((s) => s.sim);
  const [level, setLevel] = useState<'l1d' | 'l1i'>('l1d');
  const cache: CacheState | undefined = sim?.cache?.[level];
  const cfg = sim?.config;
  if (!cache || !cfg) return <p className="caption">The L1 caches appear here once the simulator has started.</p>;
  const conf = level === 'l1d' ? cfg.l1d : cfg.l1i, replacement = conf.replacement ?? 'lru';
  const sets = conf.size / conf.block / conf.assoc;
  const offBits = Math.log2(conf.block), idxBits = Math.log2(sets), tagBits = 32 - offBits - idxBits;
  const s = cache.stats;
  const rate = s.accesses ? Math.round((s.hits / s.accesses) * 1000) / 10 : null;
  const update = (patch: Partial<SimConfig['l1d']>) => useStudio.getState().setConfig({ [level]: patch });

  return (
    <section aria-labelledby="cache-h" className="flex flex-col gap-4 min-w-0">
      <div className="flex items-center gap-3">
        <h2 id="cache-h" className="m-0 text-[15px] font-bold mr-auto">Cache</h2>
        <Segmented label="Cache" size="sm" value={level} options={[{ value: 'l1d', label: 'L1 data' }, { value: 'l1i', label: 'L1 instruction' }]} onChange={setLevel} />
      </div>

      <div className="grid grid-cols-2 gap-2">
        <SelectField label="Size" value={conf.size} options={SIZES} onChange={(size) => void update({ size })} />
        <SelectField label="Block" value={conf.block} options={BLOCKS} onChange={(block) => void update({ block })} />
        <SelectField label="Ways" value={conf.assoc} options={WAYS} onChange={(assoc) => void update({ assoc })} />
        {conf.replacement && <SelectField label="Replacement" value={conf.replacement} options={REPLACEMENTS} onChange={(r) => void update({ replacement: r })} />}
        {level === 'l1d' && <SelectField label="Write policy" value={cfg.l1d.write_policy} options={WRITE_POLICIES} onChange={(p) => void update({ write_policy: p })} />}
        {conf.miss_penalty !== undefined && <NumberField key={level} label="Miss penalty, in cycles" value={conf.miss_penalty} min={0} max={1000} onChange={(n) => update({ miss_penalty: n })} />}
      </div>

      <table className="w-full border-collapse border-y border-rule text-[13px]">
        <caption className="sr-only">Cache statistics</caption>
        <tbody>
          <tr className="border-b border-rule"><th scope="row" className="py-1.5 text-left font-normal text-ink-2">Accesses</th><td className="py-1.5 text-right mono">{s.accesses}</td><th scope="row" className="py-1.5 pl-4 text-left font-normal text-ink-2">Hit rate</th><td className="py-1.5 text-right mono font-semibold">{rate === null ? '—' : `${rate}%`}</td></tr>
          <tr className="border-b border-rule"><th scope="row" className="py-1.5 text-left font-normal text-ink-2">Hits</th><td className="py-1.5 text-right mono">{s.hits}</td><th scope="row" className="py-1.5 pl-4 text-left font-normal text-ink-2">Misses</th><td className="py-1.5 text-right mono text-correction">{s.misses}</td></tr>
          <tr><th scope="row" className="py-1.5 text-left font-normal text-ink-2">Evictions</th><td className="py-1.5 text-right mono">{s.evictions}</td><th scope="row" className="py-1.5 pl-4 text-left font-normal text-ink-2">Sets</th><td className="py-1.5 text-right mono">{sets}</td></tr>
        </tbody>
      </table>

      {cache.recent.length > 0 && (
        <div className="flex flex-col gap-1.5">
          <p className="m-0 text-[12.5px] text-ink-2">Last {cache.recent.length} accesses, oldest first: <span className="mono">●</span> hit, <span className="mono text-correction">×</span> miss</p>
          <div className="flex flex-wrap gap-[3px]" aria-hidden="true">
            {cache.recent.map((h, i) => <span key={i} className={`w-3 h-3 grid place-items-center text-[10px] leading-none rounded-sm ${h ? 'bg-ink' : 'border border-correction text-correction'}`}>{h ? '' : '×'}</span>)}
          </div>
        </div>
      )}

      {cache.last && (
        <div className="flex flex-col gap-1.5">
          <p className="m-0 text-[13px]">Last access: <span className="mono">{cache.last.kind} {hex(cache.last.addr)}</span> · <span className={cache.last.hit ? 'font-semibold' : 'font-semibold text-correction'}>{cache.last.hit ? 'hit' : 'miss'}</span>{cache.last.evicted ? ', evicted a block' : ''}</p>
          <div className="flex gap-[3px] mono text-[12px]" role="img" aria-label={`Address split: tag ${tagBits} bits, set ${idxBits} bits, offset ${offBits} bits`}>
            <div style={{ flex: tagBits }} className="flex flex-col gap-0.5 min-w-0"><span className="px-1.5 py-1 rounded bg-figure truncate">{hex(cache.last.tag, Math.ceil(tagBits / 4))}</span><span className="font-sans text-[11px] text-ink-3">tag · {tagBits} bits</span></div>
            <div style={{ flex: Math.max(idxBits, 6) }} className="flex flex-col gap-0.5 min-w-0"><span className="px-1.5 py-1 rounded bg-control-tint ring-1 ring-control/40">{cache.last.set}</span><span className="font-sans text-[11px] text-ink-3">set · {idxBits}</span></div>
            <div style={{ flex: Math.max(offBits, 5) }} className="flex flex-col gap-0.5 min-w-0"><span className="px-1.5 py-1 rounded bg-figure">{cache.last.offset}</span><span className="font-sans text-[11px] text-ink-3">offset · {offBits}</span></div>
          </div>
        </div>
      )}

      <div className="flex flex-col gap-1.5">
        <p className="m-0 text-[12.5px] text-ink-2">Sets holding data {cache.sets.length === 0 && '(none yet)'}</p>
        {cache.sets.length > 0 && (
          <Sideways label="Cache sets" rest="the ways">
            <table className="w-full border-collapse border-y border-rule mono text-[12.5px]">
              <thead><tr className="text-[11px] text-ink-3 text-left border-b border-rule font-sans"><th className="py-1 font-semibold">Set</th>{Array.from({ length: conf.assoc }, (_, i) => <th key={i} className="py-1 font-semibold">Way {i}</th>)}</tr></thead>
              <tbody>
                {cache.sets.slice(0, 24).map((set) => {
                  const next = sim.config_pending ? null : nextOut(set.ways, replacement);
                  return (
                    <tr key={set.index} className={`border-b border-rule last:border-b-0 ${cache.last?.set === set.index ? 'bg-control-tint' : ''}`}>
                      <td className="py-1 pr-2 text-ink-2">{set.index}</td>
                      {set.ways.map((wy, i) => (
                        <td key={i} className="py-1 pr-2">
                          {wy.valid ? <span>{hex(wy.tag, Math.ceil(tagBits / 4)).slice(2)}{wy.dirty && <span className="font-sans text-[10.5px] text-ink-3 ml-1">dirty</span>}{i === next && <span className="font-sans text-[10.5px] font-semibold text-ink-2 ml-1">next</span>}</span> : <span className="text-ink-3">empty</span>}
                        </td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </Sideways>
        )}
        <p className="m-0 text-[12.5px] text-ink-3">{sim.config_pending ? PENDING : conf.assoc > 1 ? REPLACEMENT[replacement].says : NO_CHOICE}</p>
      </div>
    </section>
  );
}

export default function MemoryPage() {
  const isa = useIsa(), { stack, frame } = stackPointers(isa), sp = stack.n, fp = frame?.n;
  const { data } = isa.environment.start, { names } = isa.registers.gpr;
  const { sim, live, changeTick, regs } = useMachine();
  const [target, setTarget] = useState<number>(data);
  const [goto, setGoto] = useState('');
  const [notAnAddress, setNotAnAddress] = useState<string | null>(null);
  const [view, setView] = useState<'words' | 'bytes'>('words');
  const [follow, setFollow] = useState(false);
  const [words, setWords] = useState<(number | undefined)[]>([]);
  const [fetchErr, setFetchErr] = useState<string | null>(null);
  const base = (target - (target % 16)) >>> 0;
  const region = regionOf(isa.environment, base), isText = region.id === 'text';

  useEffect(() => { if (follow && live) setTarget(Math.max(0, (regs[sp] >>> 0) - 32)); }, [follow, live, regs, sp]);

  const load = useCallback(async () => {
    if (isText) return;
    try {
      const r = await engine.memory(base, WORDS);
      setWords(r.words); setFetchErr(null);
    } catch (e) {
      const mv = sim?.memory_view ?? {};
      setWords(Array.from({ length: WORDS }, (_, i) => mv[String(base + i * 4)]));
      const why = e instanceof EngineError && e.kind === 'refused' ? `The simulator did not read this memory: ${e.message}` : 'The simulator could not be asked.';
      setFetchErr(`${why} Only the words it has already reported are shown.`);
    }
  }, [base, isText, sim]);

  useEffect(() => { void load(); }, [load, changeTick]);

  const changed = useMemo(() => new Map((sim?.last_change?.memory ?? []).map((m) => [m.addr - (m.addr % 4), m.old])), [sim]);
  const marks = useMemo(() => {
    const m = new Map<number, string>();
    if (live) {
      m.set((regs[sp] >>> 0) - ((regs[sp] >>> 0) % 4), names[sp]);
      if (fp !== undefined && regs[fp]) m.set(regs[fp] >>> 0, names[fp]);
    }
    return m;
  }, [live, regs, sp, fp, names]);

  return (
    <Page>
      <h1 className="sr-only">Memory</h1>
      <div className="max-w-[1600px] mx-auto px-5 md:px-8 py-6 grid grid-cols-1 lg:grid-cols-[220px_minmax(0,1fr)] xl:grid-cols-[220px_minmax(0,1fr)_340px] gap-x-8 gap-y-8">
        <AddressMap target={base} go={(a) => { setFollow(false); setTarget(a); }} />

        <section aria-labelledby="view-h" className="flex flex-col gap-3 min-w-0">
          <div className="flex flex-wrap items-end gap-3">
            <div className="flex flex-col mr-auto">
              <h2 id="view-h" className="m-0 text-[20px] font-bold tracking-[-0.01em]">{hex(base)} <span className="text-[14px] font-normal text-ink-2">in {region.label}</span></h2>
            </div>
            <form onSubmit={(e) => { e.preventDefault(); const a = parseAddress(goto); setNotAnAddress(a === null ? goto.trim() : null); if (a !== null) { setFollow(false); setTarget(a); } }} className="flex items-end gap-2">
              <label className="flex flex-col gap-1 text-[12px] text-ink-2">Go to address
                <input value={goto} onChange={(e) => { setGoto(e.target.value); setNotAnAddress(null); }} placeholder={hex(data)} spellCheck={false}
                  aria-invalid={notAnAddress !== null || undefined} aria-describedby={notAnAddress !== null ? 'goto-error' : undefined}
                  className={`h-9 w-40 px-2.5 rounded-lg border bg-sheet mono text-[13px] text-ink ${notAnAddress !== null ? 'border-correction' : 'border-edge'}`} />
              </label>
              <button className="h-9 px-3 rounded-lg border border-edge bg-sheet text-[13px] hover:border-ink-3">Show</button>
            </form>
            {!isText && (
              <Segmented label="Show as" value={view} options={[{ value: 'words', label: 'Words' }, { value: 'bytes', label: 'Bytes' }]} onChange={setView} />
            )}
            <label className="inline-flex items-center gap-2 text-[13px] h-9 cursor-pointer">
              <input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} className="w-4 h-4 accent-[var(--plate)]" /> Follow {stack.name}
            </label>
          </div>
          {notAnAddress !== null && (
            <p id="goto-error" role="alert" className="m-0 text-[13px] text-correction">
              {notAnAddress ? `“${notAnAddress}” is not an address.` : 'Type an address first.'} Addresses are up to 8 hex digits, with or without 0x, such as {hex(data).slice(2)}.
            </p>
          )}
          <div className="flex gap-2">
            <button onClick={() => setTarget(Math.max(0, base - WORDS * 4))} className="h-8 px-3 inline-flex items-center gap-1.5 rounded-lg border border-edge text-[12.5px] hover:border-ink-3 hover:bg-sheet"><ArrowUp size={14} aria-hidden="true" />Lower addresses</button>
            <button onClick={() => setTarget(base + WORDS * 4)} className="h-8 px-3 inline-flex items-center gap-1.5 rounded-lg border border-edge text-[12.5px] hover:border-ink-3 hover:bg-sheet"><ArrowDown size={14} aria-hidden="true" />Higher addresses</button>
          </div>
          {isText ? <TextView base={base} /> : <WordGrid base={base} words={words} changed={changed} marks={marks} view={view} tick={changeTick} />}
          {fetchErr && !isText && <p className="text-[12.5px] text-ink-3">{fetchErr}</p>}
          {!live && <p className="caption">Load a program to fill memory: its <span className="mono">.data</span> words start at {hex(data)}.</p>}
        </section>

        <div className="lg:col-span-2 xl:col-span-1 xl:border-l xl:border-rule xl:pl-8 max-w-[640px] xl:max-w-none"><CachePanel /></div>
      </div>
    </Page>
  );
}
