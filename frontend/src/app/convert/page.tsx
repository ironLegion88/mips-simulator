'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { Download } from 'lucide-react';
import { bin, hex, u32 } from '@/lib/format';
import { EngineError } from '@/lib/engine';
import { statement, uncommented } from '@/isa/derive';
import { engine, isStuckOn, setStuckOn, useIsa, useStudio } from '@/lib/store';
import BitDecoder from '@/components/code/BitDecoder';
import Page from '@/components/shell/Page';
import Segmented from '@/components/ui/Segmented';
import type { AssembleResult } from '@/lib/types';

type Fmt = 'hex' | 'bin' | 'dec';

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
  const a = document.createElement('a');
  a.href = url; a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function ConvertPage() {
  const { decode, language, environment: { start: { text: first } } } = useIsa();
  const storeSource = useStudio((s) => s.source);
  const fileName = useStudio((s) => s.fileName);
  const [dir, setDir] = useState<'asm' | 'dis'>('asm');
  // The program of the editor until this text is edited; on a fresh load the draft arrives after the first render
  const [own, setOwn] = useState<string | null>(null);
  const src = own ?? storeSource;
  const [result, setResult] = useState<AssembleResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [format, setFormat] = useState<Fmt>('hex');
  const [sel, setSel] = useState(0);
  const text = useRef<HTMLTextAreaElement>(null);
  const [hexIn, setHexIn] = useState('0x23BDFFF8\n0xAFBF0004\n0xAFA40000\n0x28880002\n0x11000003');
  const [disOut, setDisOut] = useState<{ word: number; text: string }[]>([]);
  // A text the simulator could not answer for is sent again when the simulator is back
  const ready = useStudio((s) => s.engineStatus.phase === 'ready');
  const unanswered = useRef(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (ready && unanswered.current) { unanswered.current = false; setAttempt((n) => n + 1); }
  }, [ready]);

  useEffect(() => {
    if (dir !== 'asm') return;
    if (isStuckOn(src)) {
      setResult(null);
      setError('The simulator was assembling this text when it was stopped, so it has not tried again. Edit the text to try once more.');
      return;
    }
    const t = setTimeout(async () => {
      try {
        const r = await engine.assemble(src);
        setResult(r); setError(null);
        setSel((s) => Math.min(s, Math.max(0, r.machine_code.length - 1)));
      } catch (e) {
        const stopped = e instanceof EngineError && e.kind === 'stopped';
        unanswered.current = e instanceof EngineError && e.kind !== 'refused' && !e.begun;
        if (stopped && e.begun) { setStuckOn(src); setAttempt((n) => n + 1); }
        else setError(stopped ? null : e instanceof Error ? e.message : String(e)); // the shell shows that it stopped
      }
    }, 350);
    return () => clearTimeout(t);
  }, [src, dir, attempt]);

  const parsedHex = useMemo(() => hexIn.split(/[\s,]+/).map((t) => t.trim()).filter(Boolean).map((t) => {
    const clean = t.toLowerCase().replace(/^0x/, '');
    if (!/^[0-9a-f]{1,8}$/.test(clean)) return { ok: false as const, raw: t };
    return { ok: true as const, word: u32(parseInt(clean, 16)) };
  }), [hexIn]);
  const badHex = parsedHex.filter((p) => !p.ok);

  useEffect(() => {
    if (dir !== 'dis') return;
    const words = parsedHex.filter((p): p is { ok: true; word: number } => p.ok).map((p) => p.word);
    setDisOut(words.map((w) => ({ word: w, text: decode(w).text })));
    setSel((s) => Math.min(s, Math.max(0, words.length - 1)));
    if (!words.length) return;
    engine.disassemble(words.map((w) => '0x' + w.toString(16).padStart(8, '0'))).then((r) => {
      // A line for each word, and one more if a branch leads to the end
      const lines = r.assembly_code.split('\n');
      setDisOut(words.map((w, i) => ({ word: w, text: lines[i] })));
    }).catch(() => { /* client decoding already shown */ });
  }, [parsedHex, dir, decode]);

  const words = dir === 'asm' ? (result?.machine_code ?? []).map((m) => u32(parseInt(m.hex, 16))) : disOut.map((d) => d.word);
  const lineOf = (i: number) => (result ? result.address_map[String(first + i * 4)] : undefined);
  const srcLines = src.split('\n');
  const show = (w: number) => (format === 'hex' ? hex(w) : format === 'bin' ? bin(w) : String(w));
  const selected = words[sel] !== undefined ? decode(words[sel]) : null;
  const problems = result?.errors ?? [];
  const selectLine = (line: number) => {
    const el = text.current;
    if (!el) return;
    const lines = el.value.split('\n');
    const start = lines.slice(0, line - 1).reduce((n, l) => n + l.length + 1, 0);
    el.focus({ preventScroll: true });
    el.setSelectionRange(start, start + (lines[line - 1]?.length ?? 0));
    const height = parseFloat(getComputedStyle(el).lineHeight);
    el.scrollTo({ top: (line - 1) * height - el.clientHeight / 3, left: 0 });
    el.scrollIntoView({ block: 'nearest' });
  };

  return (
    <Page>
      <div className="max-w-[1320px] mx-auto px-5 md:px-8 py-6 flex flex-col gap-6">
        <header className="flex flex-wrap items-end gap-4">
          <div className="flex flex-col gap-1 mr-auto">
            <h1 className="m-0 text-[24px] font-bold tracking-[-0.01em]">Convert</h1>
            <p className="m-0 text-[14px] text-ink-2">Assembly to machine code and back. Select any word to read its bits.</p>
          </div>
          <Segmented label="Direction" value={dir} onChange={(v) => { setDir(v); setSel(0); }} options={[{ value: 'asm', label: 'Assemble' }, { value: 'dis', label: 'Disassemble' }]} />
        </header>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 min-h-0">
          <section aria-label={dir === 'asm' ? 'Assembly source' : 'Machine code input'} className="flex flex-col gap-2 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h2 className="m-0 text-[15px] font-bold mr-auto">{dir === 'asm' ? 'Assembly' : 'Machine code'}</h2>
              {dir === 'asm' ? (
                <>
                  <button onClick={() => setOwn(null)} className="h-8 px-3 rounded-lg border border-edge bg-sheet text-[12.5px] hover:border-ink-3">Use {fileName}</button>
                  <button onClick={() => download(fileName.endsWith('.s') ? fileName : `${fileName}.s`, src)} className="h-8 px-3 inline-flex items-center gap-1.5 rounded-lg border border-edge bg-sheet text-[12.5px] hover:border-ink-3"><Download size={14} /> .s</button>
                </>
              ) : <span className="text-[12.5px] text-ink-3">One 32-bit word per line, hex</span>}
            </div>
            <label className="sr-only" htmlFor="conv-in">{dir === 'asm' ? 'Assembly source' : 'Hex words'}</label>
            <textarea id="conv-in" ref={text} wrap="off" spellCheck={false} value={dir === 'asm' ? src : hexIn} onChange={(e) => (dir === 'asm' ? setOwn(e.target.value) : setHexIn(e.target.value))}
              className="min-h-[420px] flex-1 p-4 rounded-lg border border-edge bg-sheet mono text-[13.5px] leading-6 resize-y" />
            {dir === 'asm' && problems.length > 0 && (
              <div className="relative p-3 max-h-60 overflow-auto rounded-lg bg-correction-tint text-[13px]" role="region" aria-label="Assembly errors">
                <p className="m-0 mb-1 text-[12.5px] font-semibold text-correction">{problems.length === 1 ? '1 assembly error' : `${problems.length} assembly errors`}</p>
                <ul className="m-0 p-0 list-none flex flex-col gap-1">
                  {problems.map(({ line, message }, i) => (
                    <li key={i}>{line ? <button onClick={() => selectLine(line)} title="Select this line" className="mono mr-2 text-control underline">line {line}</button> : null}{message}</li>
                  ))}
                </ul>
              </div>
            )}
            {dir === 'dis' && badHex.length > 0 && <p className="m-0 text-[13px] text-correction">Not a 32-bit hex word: {badHex.map((b) => (b as { raw: string }).raw).join(', ')}</p>}
            {error && <p className="m-0 text-[13px] text-correction">{error}</p>}
          </section>

          <section aria-label={dir === 'asm' ? 'Machine code output' : 'Disassembly'} className="flex flex-col gap-2 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h2 className="m-0 text-[15px] font-bold mr-auto">{dir === 'asm' ? 'Machine code' : 'Assembly'}</h2>
              <Segmented label="Number format" value={format} onChange={setFormat} options={[{ value: 'hex', label: 'Hex' }, { value: 'bin', label: 'Binary' }, { value: 'dec', label: 'Decimal' }]} />
              {dir === 'asm' && result && !problems.length && (
                <>
                  <button onClick={() => download(fileName.replace(/\.s$/, '') + '.hex', words.map((w) => hex(w).slice(2)).join('\n') + '\n')} className="h-8 px-3 inline-flex items-center gap-1.5 rounded-lg border border-edge bg-sheet text-[12.5px] hover:border-ink-3"><Download size={14} /> .hex</button>
                  <button onClick={() => download(fileName.replace(/\.s$/, '') + '.bin', words.map((w) => bin(w, false)).join('\n') + '\n')} className="h-8 px-3 inline-flex items-center gap-1.5 rounded-lg border border-edge bg-sheet text-[12.5px] hover:border-ink-3"><Download size={14} /> .bin</button>
                </>
              )}
            </div>
            <div className="relative flex-1 min-h-[420px] max-h-[560px] overflow-auto rounded-lg border border-edge bg-sheet">
              {words.length === 0 ? <p className="caption p-4">{dir === 'asm' ? 'Machine code appears here as you type.' : 'Paste words on the left to read them as instructions.'}</p> : (
                <table className="w-full border-collapse text-[13px]">
                  <thead className="sticky top-0 z-10 bg-sheet"><tr className="text-[11.5px] text-ink-3 text-left border-b border-rule"><th className="py-2 pl-3 pr-4 font-semibold">Address</th><th className="py-2 pr-4 font-semibold">{dir === 'asm' ? 'Word' : 'Assembly'}</th><th className="py-2 pr-3 font-semibold">{dir === 'asm' ? 'From' : 'Word'}</th></tr></thead>
                  <tbody>
                    {words.map((w, i) => {
                      const line = lineOf(i);
                      const from = line ? uncommented(srcLines[line - 1] ?? '', language) : '';
                      const asmText = dir === 'asm' ? decode(w).text : disOut[i]?.text;
                      const pseudo = dir === 'asm' && from && statement(from, language).split(/\s+/)[0] !== decode(w).mnemonic;
                      return (
                        <tr key={i} onClick={() => setSel(i)}
                          className={`border-b border-rule last:border-b-0 cursor-pointer has-[:focus-visible]:outline-2 -outline-offset-2 outline-(--focus) ${sel === i ? 'bg-control-tint' : 'hover:bg-paper'}`}>
                          <td className="relative py-1.5 pl-3 pr-4 mono text-ink-3 whitespace-nowrap align-top">
                            {/* One choice among the words, for the keyboard and screen readers */}
                            <input type="radio" name="word" checked={sel === i} onChange={() => setSel(i)} aria-label={`Read the bits of ${asmText}`} className="sr-only scroll-mt-10 scroll-mb-4" />
                            {hex(first + i * 4)}
                          </td>
                          <td className="py-1.5 pr-4 mono align-top">{dir === 'asm' ? show(w) : asmText}</td>
                          <td className="py-1.5 pr-3 align-top">
                            {dir === 'asm' ? <span className="mono text-ink-2">{from}{pseudo && <span className="ml-2 font-sans text-[11px] px-1.5 rounded border border-rule-2 text-ink-3">pseudo</span>}</span> : <span className="mono text-ink-2">{show(w)}</span>}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              )}
            </div>
          </section>
        </div>

        {selected && (
          <section aria-label="Bit fields of the selected word" className="border-t border-rule pt-6">
            <BitDecoder d={selected} address={first + sel * 4} />
          </section>
        )}
      </div>
    </Page>
  );
}
