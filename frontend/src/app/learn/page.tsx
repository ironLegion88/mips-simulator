'use client';

import { useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import Page from '@/components/shell/Page';
import Sideways from '@/components/ui/Sideways';
import { referenceOf } from '@/isa/derive';
import type { Example } from '@/isa/types';
import { MARS_DIFFERENCES, SYSCALLS } from '@/lib/reference';
import { useIsa, useStudio } from '@/lib/store';

const TOPICS: ('All' | Example['topic'])[] = ['All', 'Procedures & stack', 'Basics', 'Console I/O', 'Memory & cache', 'Pipeline', 'Floating point'];

const FAQ: { q: string; a: string }[] = [
  { q: 'Why does li show up as addiu in the machine code?', a: 'li is a pseudo-instruction: the assembler rewrites it into real ones. A constant that fits in 16 bits becomes one addiu; a larger one becomes lui followed by ori. Convert marks every rewritten line as pseudo so you can see the expansion.' },
  { q: 'What is the difference between Step and Run?', a: 'Step executes exactly one instruction and stops, so you can read what changed. Run keeps executing until the program ends, asks for input, or reaches a breakpoint. Press Run again to continue from where it stopped.' },
  { q: 'How far back can I step?', a: 'Up to the last 1,000 instructions. Each step back undoes the registers, memory, pipeline timing and cache state of one instruction exactly. Older history is dropped so long loops stay fast.' },
  { q: 'My program stopped with an address error. Why?', a: 'lw and sw need an address that is a multiple of 4, and lh and sh a multiple of 2, and nothing below 0x00400000 can be read or written, so a null pointer fails. The processor raises an exception instead of guessing: Coprocessor 0 records the cause, BadVAddr holds the address that failed, and with no exception handler loaded the program stops there. Check the base register and the offset.' },
  { q: 'Why does the console say it is waiting?', a: 'A read syscall (read_int, read_float, read_string, read_char) is paused until you type a value and press Send. The prompt says which kind of value the program expects.' },
  { q: 'Which syscalls can my program use?', a: 'The SPIM and MARS set, numbers 1 to 17, listed in the reference below. File syscalls 13 to 16 work on files in memory, never on your real disk; the files are gone when the program is loaded or reset.' },
  { q: 'Is the five-stage pipeline the same machine that runs my program?', a: 'The program runs instruction by instruction; the pipeline view replays the same instructions through a timing model of the classic five stages, with forwarding, stalls and branch prediction you can switch on and off. The results are identical; only the cycle count changes.' },
  { q: 'Why is memory shown backwards in the ASCII column?', a: 'It is not: MIPS here stores words little-endian, as MARS does, so the lowest-addressed byte is the least significant one. The ASCII column reads bytes in memory order, which is the order a string is stored in.' },
];

function Guide({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-h`} className="scroll-mt-6 flex flex-col gap-3">
      <h3 id={`${id}-h`} className="m-0 text-[20px] font-bold tracking-[-0.01em]">{title}</h3>
      <div className="serif text-[16.5px] leading-[1.65] text-ink flex flex-col gap-3 [&_code]:font-mono [&_code]:text-[14.5px] [&_code]:bg-figure [&_code]:px-1 [&_code]:rounded">{children}</div>
    </section>
  );
}

export default function LearnPage() {
  const { examples, table } = useIsa();
  const router = useRouter();
  const [topic, setTopic] = useState<(typeof TOPICS)[number]>('All');
  const [q, setQ] = useState('');
  const shown = topic === 'All' ? examples : examples.filter((e) => e.topic === topic);
  const refs = useMemo(() => {
    const t = q.trim().toLowerCase(), all = referenceOf(table);
    return t ? all.filter((r) => r.mn.includes(t) || r.does.toLowerCase().includes(t) || r.group.toLowerCase().includes(t)) : all;
  }, [q, table]);
  const open = (id: string) => { useStudio.getState().openExample(id); router.push('/'); };

  return (
    <Page>
      <div className="max-w-[1200px] mx-auto px-5 md:px-8 py-8 grid grid-cols-1 lg:grid-cols-[200px_minmax(0,1fr)] gap-x-12 gap-y-6">
        <nav aria-label="On this page">
          <ol className="lg:sticky lg:top-6 m-0 p-0 list-none flex flex-wrap lg:flex-col gap-x-5 gap-y-2 text-[14px]">
            {[['examples', 'Examples'], ['guides', 'Guides'], ['reference', 'Instruction reference'], ['syscalls', 'Syscalls'], ['mars', 'Differences from MARS'], ['faq', 'Questions']].map(([id, l]) => (
              <li key={id}><a href={`#${id}`} className="text-control underline lg:text-ink-2 lg:no-underline lg:hover:text-ink lg:hover:underline">{l}</a></li>
            ))}
          </ol>
        </nav>

        <div className="flex flex-col gap-16 min-w-0">
          <header className="flex flex-col gap-3 max-w-[68ch]">
            <h1 className="m-0 text-[34px] leading-tight font-bold tracking-[-0.02em]">Learn MIPS by watching it run</h1>
            <p className="m-0 serif text-[18px] leading-[1.6] text-ink-2">Every example opens in Code with breakpoints set where the interesting thing happens. Step through it, rewind when you lose the thread, and check the guides when something surprises you.</p>
          </header>

          <section id="examples" aria-labelledby="ex-h" className="scroll-mt-6 flex flex-col gap-5">
            <div className="flex flex-wrap items-end gap-3">
              <h2 id="ex-h" className="m-0 text-[24px] font-bold tracking-[-0.01em] mr-auto">Examples</h2>
              <div role="group" aria-label="Filter examples by topic" className="flex flex-wrap gap-1.5">
                {TOPICS.map((t) => (
                  <button key={t} aria-pressed={topic === t} onClick={() => setTopic(t)}
                    className={`h-8 px-3 rounded-full border text-[13px] ${topic === t ? 'bg-ink text-paper border-ink' : 'border-edge text-ink-2 hover:border-ink-3 hover:text-ink'}`}>{t}</button>
                ))}
              </div>
            </div>
            <ol className="m-0 p-0 list-none border-y-2 border-ink">
              {shown.map((e) => (
                <li key={e.id} className="grid grid-cols-1 md:grid-cols-[minmax(0,1fr)_auto] gap-x-8 gap-y-3 py-5 border-b border-rule last:border-b-0">
                  <div className="flex flex-col gap-1.5 min-w-0">
                    <h3 className="m-0 text-[18px] font-bold">{e.title}</h3>
                    <p className="m-0 text-[12.5px] text-ink-3 flex flex-wrap gap-x-3"><span>{e.topic}</span><span>{e.level}</span><span className="mono">{e.file}</span></p>
                    <p className="m-0 serif text-[16px] leading-[1.55] text-ink max-w-[68ch]">{e.summary}</p>
                    <p className="m-0 text-[13.5px] text-ink-2 max-w-[68ch]"><span className="font-semibold text-ink">Watch:</span> {e.watch}</p>
                  </div>
                  <div className="flex md:flex-col items-start md:items-end gap-2">
                    <button onClick={() => open(e.id)} className="h-10 px-4 rounded-lg bg-plate text-plate-ink font-semibold text-[13.5px] hover:bg-plate-2 whitespace-nowrap">Open in Code</button>
                    <span className="text-[12.5px] text-ink-3">then look in {e.mode}</span>
                  </div>
                </li>
              ))}
            </ol>
          </section>

          <section id="guides" aria-labelledby="gd-h" className="scroll-mt-6 flex flex-col gap-10 max-w-[70ch]">
            <h2 id="gd-h" className="m-0 text-[24px] font-bold tracking-[-0.01em]">Guides</h2>
            <Guide id="calls" title="Procedure calls and the stack">
              <p className="m-0"><code>jal fact</code> does two things at once: it saves the address of the next instruction in <code>$ra</code> and jumps. The called procedure returns with <code>jr $ra</code>. If it calls anything itself, that second <code>jal</code> would overwrite <code>$ra</code>, so it first saves <code>$ra</code> on the stack.</p>
              <p className="m-0">The stack grows toward lower addresses. Pushing a frame is <code>addi $sp, $sp, -8</code> followed by stores into the space just made; popping is the loads followed by <code>addi $sp, $sp, 8</code>. Every push needs exactly one matching pop on every path out of the procedure, or the caller comes back to the wrong <code>$sp</code>.</p>
              <p className="m-0">Open the recursive factorial, keep the Stack tab visible, and press Run: it stops at the push on every call. Each stop adds two words, and the Stack tab labels the saved <code>$ra</code> with the line it will return to.</p>
            </Guide>
            <Guide id="stepping" title="Step, run, and step back">
              <p className="m-0"><strong>Step</strong> (F10) runs one instruction and stops. The editor highlights the next line, the figure redraws the path that instruction will take, and every register or memory word it changed shows its old value struck through beside the new one.</p>
              <p className="m-0"><strong>Run</strong> (F5) keeps going until the program ends, waits for input, or reaches a breakpoint. Click a line number to set one.</p>
              <p className="m-0"><strong>Step back</strong> (Shift+F10) undoes one instruction exactly, up to a thousand of them. When you are lost, step back until things make sense again, then step forward slowly.</p>
            </Guide>
            <Guide id="console" title="Console input and output">
              <p className="m-0">Programs talk to the console through <code>syscall</code>: put a service number in <code>$v0</code>, arguments in <code>$a0</code> (or <code>$f12</code> for floating point), and execute <code>syscall</code>. Integers print with service 1, floats with 2, doubles with 3, strings with 4 and single characters with 11.</p>
              <p className="m-0">Reading works the same way: services 5, 6, 7, 8 and 12 read an integer, float, double, string or character. The program pauses, the Console tab opens and says what kind of value it expects; type it and press Send. Integers come back in <code>$v0</code>, floats and doubles in <code>$f0</code>, strings land in the buffer at <code>$a0</code>.</p>
            </Guide>
            <Guide id="figure" title="Reading the datapath figure">
              <p className="m-0">The figure is the single-cycle datapath from the textbook, redrawn for the instruction at the PC. Heavy wires and outlined units carry that instruction; thin grey ones sit idle. Blue lines are control signals, drawn solid when asserted.</p>
              <p className="m-0">Follow a load: the PC addresses instruction memory, the register file reads the base register, the sign-extended offset joins it in the ALU, the sum addresses data memory, and the word read comes back along the bottom into the register file. A store takes the same road to memory and stops there; a branch sends the ALU’s comparison to the adder that picks the next PC.</p>
            </Guide>
          </section>

          <section id="reference" aria-labelledby="rf-h" className="scroll-mt-6 flex flex-col gap-4">
            <div className="flex flex-wrap items-end gap-3">
              <h2 id="rf-h" className="m-0 text-[24px] font-bold tracking-[-0.01em] mr-auto">Instruction reference</h2>
              <label className="flex flex-col gap-1 text-[12.5px] text-ink-2">Search
                <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="mnemonic or what it does" className="h-10 w-64 px-3 rounded-lg border border-edge bg-sheet text-[14px] text-ink" />
              </label>
            </div>
            <Sideways label="Instruction reference" rest="the table">
              <table className="w-full min-w-[640px] border-collapse border-y-2 border-ink text-[14px]">
                <thead><tr className="text-[12px] text-ink-2 text-left border-b border-rule"><th className="py-2 font-semibold">Syntax</th><th className="py-2 font-semibold">Does</th><th className="py-2 font-semibold">Format</th></tr></thead>
                <tbody>
                  {refs.map((r) => (
                    <tr key={r.mn} className="border-b border-rule last:border-b-0 align-top">
                      <td className="py-2 pr-4 mono whitespace-nowrap"><span className="font-semibold">{r.mn}</span>{r.syntax.slice(r.mn.length)}</td>
                      <td className="py-2 pr-4">{r.does}{r.note && <span className="block text-[13px] text-ink-3">{r.note}</span>}</td>
                      <td className="py-2 text-ink-2 whitespace-nowrap">{r.format === 'pseudo' ? 'pseudo' : r.format}</td>
                    </tr>
                  ))}
                  {refs.length === 0 && <tr><td colSpan={3} className="py-4 text-ink-3">No instruction matches “{q}”.</td></tr>}
                </tbody>
              </table>
            </Sideways>
          </section>

          <section id="syscalls" aria-labelledby="sc-h" className="scroll-mt-6 flex flex-col gap-4">
            <h2 id="sc-h" className="m-0 text-[24px] font-bold tracking-[-0.01em]">Syscalls</h2>
            <Sideways label="Syscalls" rest="the table">
              <table className="w-full min-w-[560px] border-collapse border-y-2 border-ink text-[14px]">
                <thead><tr className="text-[12px] text-ink-2 text-left border-b border-rule"><th className="py-2 pr-4 font-semibold">$v0</th><th className="py-2 pr-4 font-semibold">Service</th><th className="py-2 pr-4 font-semibold">Arguments</th><th className="py-2 font-semibold">Result</th></tr></thead>
                <tbody>
                  {SYSCALLS.map((s) => (
                    <tr key={s.code} className="border-b border-rule last:border-b-0">
                      <td className="py-2 pr-4 mono">{s.code}</td><td className="py-2 pr-4 mono font-semibold">{s.name}</td><td className="py-2 pr-4 text-ink-2">{s.args || '—'}</td><td className="py-2 text-ink-2">{s.result || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Sideways>
          </section>

          <section id="mars" aria-labelledby="ms-h" className="scroll-mt-6 flex flex-col gap-4">
            <h2 id="ms-h" className="m-0 text-[24px] font-bold tracking-[-0.01em]">Differences from MARS</h2>
            <p className="m-0 serif text-[16.5px] leading-[1.65] max-w-[70ch]">Opcodile aims to run a program the way MARS 4.5 does, down to the addresses and the error messages. In three places it does something else on purpose. If the two disagree about your program, look here first.</p>
            <Sideways label="Differences from MARS" rest="the table">
              <table className="w-full min-w-[720px] border-collapse border-y-2 border-ink text-[14px]">
                <thead><tr className="text-[12px] text-ink-2 text-left border-b border-rule"><th className="py-2 pr-4 font-semibold w-[19%]">When</th><th className="py-2 pr-4 font-semibold w-[27%]">Opcodile</th><th className="py-2 pr-4 font-semibold w-[24%]">MARS 4.5</th><th className="py-2 font-semibold">Why</th></tr></thead>
                <tbody>
                  {MARS_DIFFERENCES.map((d) => (
                    <tr key={d.when} className="border-b border-rule last:border-b-0 align-top">
                      <td className="py-2 pr-4 font-semibold">{d.when}</td><td className="py-2 pr-4">{d.here}</td><td className="py-2 pr-4 text-ink-2">{d.mars}</td><td className="py-2 text-ink-2">{d.why}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Sideways>
          </section>

          <section id="faq" aria-labelledby="fq-h" className="scroll-mt-6 flex flex-col gap-2 max-w-[70ch]">
            <h2 id="fq-h" className="m-0 mb-2 text-[24px] font-bold tracking-[-0.01em]">Questions</h2>
            {FAQ.map((f, i) => (
              <details key={i} open={i === 0} className="group border-b border-rule py-3">
                <summary className="cursor-pointer list-none flex items-start gap-3 text-[16px] font-semibold [&::-webkit-details-marker]:hidden">
                  <span className="flex-1">{f.q}</span>
                  <svg className="mt-1 text-ink-3 transition-transform group-open:rotate-180" width="14" height="14" viewBox="0 0 12 12" aria-hidden="true"><path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" /></svg>
                </summary>
                <p className="mt-2 mb-0 serif text-[16px] leading-[1.6] text-ink-2">{f.a}</p>
              </details>
            ))}
          </section>

          <footer className="border-t border-rule pt-4 pb-10 text-[13.5px] text-ink-2 max-w-[70ch] [&_a]:text-control [&_a]:underline">
            Opcodile is <a href="https://github.com/ironLegion88/opcodile">open source</a> under the MIT licence. The guides, examples and reference text are under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>: use and change them freely, with credit. The app includes <a href={`${process.env.NEXT_PUBLIC_BASE_PATH}/THIRD-PARTY-NOTICES.txt`}>software and fonts by others</a>, each under its own licence.
          </footer>
        </div>
      </div>
    </Page>
  );
}
