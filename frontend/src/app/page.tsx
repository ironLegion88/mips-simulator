'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import NextInstruction from '@/components/code/NextInstruction';
import Inspector from '@/components/inspector/Inspector';
import Page from '@/components/shell/Page';
import { useIsa, useStudio } from '@/lib/store';
import { useMachine } from '@/lib/useMachine';

const CodeEditor = dynamic(() => import('@/components/code/CodeEditor'), { ssr: false, loading: () => <div className="h-full bg-sheet" /> });

function Problems() {
  const problems = useStudio((s) => s.problems);
  if (!problems.length) return null;
  return (
    <div className="border-t border-correction/30 bg-correction-tint px-4 py-2.5 max-h-40 overflow-auto" role="region" aria-label="Assembly errors" tabIndex={0}>
      <p className="text-[12.5px] font-semibold text-correction mb-1">{problems.length === 1 ? '1 assembly error' : `${problems.length} assembly errors`}: fix {problems.length === 1 ? 'it' : 'them'} to run</p>
      <ul className="m-0 p-0 list-none flex flex-col gap-0.5">
        {problems.map((p, i) => (
          <li key={i} className="text-[13px] text-ink"><span className="mono text-ink-2 mr-2">{p.line ? `line ${p.line}` : 'file'}</span>{p.message}</li>
        ))}
      </ul>
    </div>
  );
}

export default function CodePage() {
  const DatapathFigure = useIsa().figure.Component;
  const { decoded, act, ended, changeTick } = useMachine();
  return (
    // Phones read top to bottom: what happens next, the code, then the machine state.
    // From lg up the editor holds the left column and the other two stack on the right.
    <Page className="lg:overflow-hidden grid grid-cols-1 lg:grid-cols-[minmax(0,46fr)_minmax(0,54fr)] lg:grid-rows-[auto_minmax(0,1fr)] min-h-0">
      <div className="px-5 pt-5 pb-3 flex flex-col gap-4 border-b border-rule min-w-0 lg:col-start-2 lg:row-start-1">
        <NextInstruction />
        <div className="relative flex flex-col gap-1">
          <DatapathFigure decoded={decoded} act={act} ended={ended} variant="compact" inkKey={changeTick} />
          <Link href="/datapath" className="self-start lg:absolute lg:top-0 lg:right-0 text-[12.5px] no-underline hover:underline">Open the full datapath →</Link>
        </div>
      </div>
      <section aria-label="Editor" className="flex flex-col min-w-0 min-h-[60vh] lg:min-h-0 border-b lg:border-b-0 lg:border-r border-rule bg-sheet lg:col-start-1 lg:row-start-1 lg:row-span-2">
        {/* Not the whole of a short window: over the editor, the wheel and a finger scroll the program, not the page */}
        <div className="flex-1 min-h-0 short:flex-none short:h-[50vh]"><CodeEditor /></div>
        <Problems />
        <p className="px-4 py-2 border-t border-rule text-[12px] text-ink-3 bg-paper">
          Click a line number to set a breakpoint (F9). F5 runs or continues, F10 steps, Shift+F10 steps back. Ctrl+M (Mac: Ctrl+Shift+M) lets Tab leave the editor.
        </p>
      </section>
      <div className="min-h-[360px] lg:min-h-0 min-w-0 flex flex-col lg:col-start-2 lg:row-start-2"><Inspector /></div>
    </Page>
  );
}
