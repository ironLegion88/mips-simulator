'use client';

import { useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import Page from '@/components/shell/Page';
import Sideways from '@/components/ui/Sideways';
import { nameOf, referenceOf } from '@/isa/derive';
import type { Example } from '@/isa/types';
import { useIsa, useStudio } from '@/lib/store';

const TOPICS: ('All' | Example['topic'])[] = ['All', 'Procedures & stack', 'Basics', 'Console I/O', 'Memory & cache', 'Pipeline', 'Floating point'];

function Guide({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-h`} className="scroll-mt-6 flex flex-col gap-3">
      <h3 id={`${id}-h`} className="m-0 text-[20px] font-bold tracking-[-0.01em]">{title}</h3>
      <div className="serif text-[16.5px] leading-[1.65] text-ink flex flex-col gap-3 [&_code]:font-mono [&_code]:text-[14.5px] [&_code]:bg-figure [&_code]:px-1 [&_code]:rounded">{children}</div>
    </section>
  );
}

export default function LearnPage() {
  const isa = useIsa();
  const { examples, table, environment, guides, questions, differences, language } = isa;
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
            {[['examples', 'Examples'], ['guides', 'Guides'], ['reference', 'Instruction reference'], ['syscalls', 'Syscalls'], [differences.anchor, `Differences from ${differences.from}`], ['faq', 'Questions']].map(([id, l]) => (
              <li key={id}><a href={`#${id}`} className="text-control underline lg:text-ink-2 lg:no-underline lg:hover:text-ink lg:hover:underline">{l}</a></li>
            ))}
          </ol>
        </nav>

        <div className="flex flex-col gap-16 min-w-0">
          <header className="flex flex-col gap-3 max-w-[68ch]">
            <h1 className="m-0 text-[34px] leading-tight font-bold tracking-[-0.02em]">Learn {language.name} by watching it run</h1>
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
            {guides.map((g) => <Guide key={g.id} id={g.id} title={g.title}>{g.body}</Guide>)}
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
                <thead><tr className="text-[12px] text-ink-2 text-left border-b border-rule"><th className="py-2 pr-4 font-semibold">{nameOf(isa, environment.syscall_number)}</th><th className="py-2 pr-4 font-semibold">Service</th><th className="py-2 pr-4 font-semibold">Arguments</th><th className="py-2 font-semibold">Result</th></tr></thead>
                <tbody>
                  {environment.syscalls.map((s) => (
                    <tr key={s.number} className="border-b border-rule last:border-b-0">
                      <td className="py-2 pr-4 mono">{s.number}</td><td className="py-2 pr-4 mono font-semibold">{s.name}</td><td className="py-2 pr-4 text-ink-2">{s.args || '—'}</td><td className="py-2 text-ink-2">{s.result || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Sideways>
          </section>

          <section id={differences.anchor} aria-labelledby="ms-h" className="scroll-mt-6 flex flex-col gap-4">
            <h2 id="ms-h" className="m-0 text-[24px] font-bold tracking-[-0.01em]">Differences from {differences.from}</h2>
            <p className="m-0 serif text-[16.5px] leading-[1.65] max-w-[70ch]">{differences.intro}</p>
            <Sideways label={`Differences from ${differences.from}`} rest="the table">
              <table className="w-full min-w-[720px] border-collapse border-y-2 border-ink text-[14px]">
                <thead><tr className="text-[12px] text-ink-2 text-left border-b border-rule"><th className="py-2 pr-4 font-semibold w-[19%]">When</th><th className="py-2 pr-4 font-semibold w-[27%]">Opcodile</th><th className="py-2 pr-4 font-semibold w-[24%]">{differences.version}</th><th className="py-2 font-semibold">Why</th></tr></thead>
                <tbody>
                  {differences.rows.map((d) => (
                    <tr key={d.when} className="border-b border-rule last:border-b-0 align-top">
                      <td className="py-2 pr-4 font-semibold">{d.when}</td><td className="py-2 pr-4">{d.here}</td><td className="py-2 pr-4 text-ink-2">{d.there}</td><td className="py-2 text-ink-2">{d.why}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Sideways>
          </section>

          <section id="faq" aria-labelledby="fq-h" className="scroll-mt-6 flex flex-col gap-2 max-w-[70ch]">
            <h2 id="fq-h" className="m-0 mb-2 text-[24px] font-bold tracking-[-0.01em]">Questions</h2>
            {questions.map((f, i) => (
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
