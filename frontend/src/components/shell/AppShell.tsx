'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useMemo, useRef } from 'react';
import {
  BookOpen, ArrowRightLeft, CodeXml, Cpu, Gauge, MemoryStick, Moon, Pause, Play, RotateCcw,
  StepBack, StepForward, Sun, X, CircleAlert, Info, FilePlus,
} from 'lucide-react';
import { useIsa, useStudio, isLive, lineForAddress } from '@/lib/store';
import { wanted } from '@/lib/format';

const MODES = [
  { href: '/', label: 'Code', icon: CodeXml },
  { href: '/datapath', label: 'Datapath', icon: Cpu },
  { href: '/memory', label: 'Memory', icon: MemoryStick },
  { href: '/profile', label: 'Profile', icon: Gauge },
  { href: '/convert', label: 'Convert', icon: ArrowRightLeft },
  { href: '/learn', label: 'Learn', icon: BookOpen },
];

export function AluMark({ size = 28, className = '' }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" aria-hidden="true" className={className}>
      <path d="M5 3 L23 9 V19 L5 25 V16.5 L9 14 L5 11.5 Z" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinejoin="round" />
    </svg>
  );
}

function useStatus() {
  const sim = useStudio((s) => s.sim);
  const assembled = useStudio((s) => s.assembled);
  const loadedFor = useStudio((s) => s.loadedFor);
  const source = useStudio((s) => s.source);
  const engineStatus = useStudio((s) => s.engineStatus);
  const problems = useStudio((s) => s.problems);
  const applying = useStudio((s) => s.applying);
  return useMemo((): { tone: 'quiet' | 'live' | 'now' | 'error'; text: string; progress?: string } => {
    if (engineStatus.phase === 'offline') return { tone: 'error' as const, text: 'Simulator offline' };
    if (engineStatus.phase === 'failed') return { tone: 'error' as const, text: 'Simulator stopped' };
    if (engineStatus.phase === 'slow') return { tone: 'live' as const, text: 'Waiting for the simulator…' };
    if (engineStatus.phase === 'starting') {
      const { loaded = 0, total = 0 } = engineStatus;
      return { tone: 'quiet' as const, text: 'Starting the simulator…', progress: loaded < total ? `${Math.floor((100 * loaded) / total)}%` : undefined };
    }
    if (applying) return { tone: 'live' as const, text: 'Applying the configuration…' };
    if (problems.length) return { tone: 'error' as const, text: `${problems.length} assembly ${problems.length === 1 ? 'error' : 'errors'}` };
    const words = assembled?.machine_code.length ?? 0;
    if (!sim || !isLive({ sim, loadedFor, source })) return { tone: 'quiet' as const, text: words ? `Ready · ${words} instructions` : 'Ready' };
    const line = lineForAddress(assembled, sim.pc);
    const where = line ? `line ${line}` : `PC ${sim.pc.toString(16)}`;
    const steps = sim.steps !== undefined ? ` · step ${sim.steps}` : '';
    switch (sim.state) {
      case 'loaded': return { tone: 'quiet' as const, text: `Loaded · stopped before ${where}` };
      case 'running': return { tone: 'live' as const, text: 'Running…' };
      case 'paused': return { tone: 'now' as const, text: `Paused at ${where}${steps}` };
      case 'input_wait': return { tone: 'live' as const, text: `Waiting for ${wanted(sim.input_kind)} in the console` };
      case 'finished': return { tone: 'quiet' as const, text: `Finished${sim.exit_code !== null && sim.exit_code !== undefined ? `, exit ${sim.exit_code}` : ''}${steps}` };
      case 'error': return { tone: 'error' as const, text: `Stopped with an error at ${where}` };
      default: return { tone: 'quiet' as const, text: sim.state };
    }
  }, [sim, assembled, loadedFor, source, engineStatus, problems, applying]);
}

/** A button that keeps the keyboard focus while it cannot be used: `disabled` would drop it at each step. */
function Control({ off, onClick, ...props }: { off: boolean } & React.ComponentProps<'button'>) {
  return <button {...props} aria-disabled={off || undefined} tabIndex={off ? -1 : undefined} onClick={off ? undefined : onClick} />;
}

function Transport({ compact = false }: { compact?: boolean }) {
  const sim = useStudio((s) => (isLive(s) ? s.sim : null));
  const busy = useStudio((s) => s.busy || s.applying || s.engineStatus.phase === 'failed');
  const { step, stepBack, run, pause, reset } = useStudio.getState();
  const running = sim?.state === 'running';
  const canBack = (sim?.history_depth ?? (sim && sim.state !== 'loaded' ? 1 : 0)) > 0 && !running;
  const primary = running ? 'Pause' : sim?.state === 'paused' || sim?.state === 'input_wait' ? 'Continue' : sim?.state === 'finished' || sim?.state === 'error' ? 'Run again' : 'Run';
  const btn = 'h-9 min-w-9 px-2.5 inline-flex items-center justify-center gap-1.5 rounded-lg border border-edge bg-sheet text-ink text-[13px] hover:border-ink-3 hover:bg-paper aria-disabled:opacity-40 aria-disabled:hover:border-edge transition-colors';
  return (
    <div className="flex items-center gap-1.5" role="toolbar" aria-label="Run controls">
      <Control className={btn} onClick={() => void stepBack()} off={!canBack || busy} title="Step back (Shift+F10)" aria-label="Step back">
        <StepBack size={17} strokeWidth={1.8} />{!compact && <span className="hidden xl:inline">Back</span>}
      </Control>
      <Control
        className="h-9 px-4 inline-flex items-center gap-2 rounded-lg bg-plate text-plate-ink font-semibold text-[13.5px] hover:bg-plate-2 aria-disabled:opacity-50 transition-colors"
        onClick={() => void (running ? pause() : run())}
        off={busy && !running}
        title={`${primary} (F5)`}
      >
        {running ? <Pause size={16} strokeWidth={2.2} /> : <Play size={16} strokeWidth={2.2} />}
        <span>{primary}</span>
      </Control>
      <Control className={btn} onClick={() => void step()} off={running || busy} title="Step one instruction (F10)" aria-label="Step">
        <StepForward size={17} strokeWidth={1.8} />{!compact && <span className="hidden xl:inline">Step</span>}
      </Control>
      <Control className={btn} onClick={() => void reset()} off={busy} title="Reset to the start (Shift+F5)" aria-label="Reset">
        <RotateCcw size={16} strokeWidth={1.8} />
      </Control>
    </div>
  );
}

const NOTICE_BUTTON = 'h-8 px-3 -my-1 shrink-0 rounded-lg border border-edge bg-sheet text-[12.5px] font-semibold hover:border-ink-3 hover:bg-paper';

function Notice({ kind, text, children }: { kind: 'error' | 'info'; text: string; children: React.ReactNode }) {
  return (
    <div role="alert" className={`flex items-start gap-3 px-5 py-2.5 border-b text-[13.5px] ${kind === 'error' ? 'bg-correction-tint border-correction/30 text-ink' : 'bg-control-tint border-control/25 text-ink'}`}>
      {kind === 'error' ? <CircleAlert size={17} className="text-correction mt-0.5 shrink-0" /> : <Info size={17} className="text-control mt-0.5 shrink-0" />}
      <p className="flex-1">{text}</p>
      {children}
    </div>
  );
}

/** Puts the keyboard focus on the page when the button that has it is about to go. */
const focusContent = () => document.getElementById('content')?.focus({ preventScroll: true });

export default function AppShell({ children }: { children: React.ReactNode }) {
  const { examples } = useIsa();
  const path = usePathname();
  const started = useRef(false);
  const fileName = useStudio((s) => s.fileName);
  const exampleId = useStudio((s) => s.exampleId);
  const notice = useStudio((s) => s.notice);
  const replaced = useStudio((s) => s.replaced);
  const engineStatus = useStudio((s) => s.engineStatus);
  const theme = useStudio((s) => s.theme);
  const waitingFor = useStudio((s) => (isLive(s) && s.sim?.state === 'input_wait' ? wanted(s.sim.input_kind, true) : null));
  const status = useStatus();

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    useStudio.getState().init();
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.altKey || e.metaKey) return; // the browser's or the system's, as Ctrl+F5 is
      const s = useStudio.getState();
      if (e.key === 'F5') { e.preventDefault(); if (e.shiftKey) void s.reset(); else void (s.sim?.state === 'running' ? s.pause() : s.run()); }
      else if (e.key === 'F10') { e.preventDefault(); void (e.shiftKey ? s.stepBack() : s.step()); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const tone = { quiet: 'text-ink-2', live: 'text-control', now: 'text-ink', error: 'text-correction' }[status.tone];
  const showTransport = !path.startsWith('/learn');

  return (
    <div className="h-dvh grid grid-cols-1 grid-rows-[auto_minmax(0,1fr)_auto] md:not-short:grid-cols-[76px_minmax(0,1fr)] md:not-short:grid-rows-[auto_minmax(0,1fr)] short:grid-rows-[minmax(0,1fr)_auto]">
      <a href="#content" className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:top-2 focus:left-2 focus:px-4 focus:py-2.5 focus:rounded-lg focus:border focus:border-edge focus:bg-sheet text-[13.5px] font-semibold">Skip to the content</a>
      <nav aria-label="Modes" className="hidden md:not-short:flex row-span-2 flex-col items-center gap-1 bg-plate text-plate-ink py-3 [--focus:var(--plate-ink)]">
        <Link href="/" className="mb-3 grid place-items-center w-11 h-11 rounded-xl text-plate-ink hover:bg-plate-2" aria-label="Opcodile home">
          <AluMark />
        </Link>
        {MODES.map((m) => {
          const on = m.href === '/' ? path === '/' : path.startsWith(m.href);
          const Icon = m.icon;
          return (
            <Link key={m.href} href={m.href} aria-current={on ? 'page' : undefined}
              className={`w-[62px] py-2 flex flex-col items-center gap-1 rounded-xl text-[11.5px] font-semibold transition-colors ${on ? 'bg-paper text-control' : 'text-plate-ink-2 hover:text-plate-ink hover:bg-plate-2'}`}>
              <Icon size={20} strokeWidth={1.8} />
              {m.label}
            </Link>
          );
        })}
        <span className="flex-1" />
        <button onClick={() => useStudio.getState().setTheme(theme === 'light' ? 'dark' : 'light')}
          className="w-11 h-11 grid place-items-center rounded-xl text-plate-ink-2 hover:text-plate-ink hover:bg-plate-2"
          aria-label={theme === 'light' ? 'Switch to the night plate' : 'Switch to the paper plate'} title={theme === 'light' ? 'Night plate' : 'Paper plate'}>
          {theme === 'light' ? <Moon size={19} strokeWidth={1.8} /> : <Sun size={19} strokeWidth={1.8} />}
        </button>
      </nav>

      {/* Two rows of the grid; in a short window one area that scrolls, so that the header makes room for the content */}
      <div className="contents short:block short:relative short:overflow-y-auto">
        <header className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 md:px-5 py-2.5 border-b border-rule bg-paper min-w-0">
          <div className="flex items-center gap-3 min-w-0">
            <Link href="/" className="md:not-short:hidden text-control" aria-label="Opcodile home"><AluMark size={24} /></Link>
            <span className="font-bold text-[15px] tracking-[-0.01em] hidden sm:inline">Opcodile</span>
            <span className="text-rule-2 hidden sm:inline" aria-hidden="true">/</span>
            <label className="relative flex items-center">
              <span className="sr-only">Open an example program</span>
              <select
                value={exampleId ?? ''}
                onChange={(e) => e.target.value && useStudio.getState().openExample(e.target.value)}
                className="appearance-none h-9 pl-3 pr-8 rounded-lg border border-transparent hover:border-edge bg-transparent mono text-[13px] text-ink cursor-pointer max-w-[46vw]"
              >
                {!exampleId && <option value="">{fileName}</option>}
                {examples.map((x) => <option key={x.id} value={x.id}>{x.file}  ·  {x.title}</option>)}
              </select>
              <span aria-hidden="true" className="sm:hidden pointer-events-none absolute inset-y-0 left-0 right-7 flex items-center pl-3 mono text-[13px] text-ink bg-paper rounded-lg truncate">{fileName}</span>
              <svg className="pointer-events-none absolute right-2.5 text-ink-3" width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" /></svg>
            </label>
            <button onClick={() => useStudio.getState().newFile()} className="h-9 w-9 grid place-items-center rounded-lg text-ink-2 hover:bg-figure hover:text-ink" title="New empty program" aria-label="New empty program">
              <FilePlus size={17} strokeWidth={1.8} />
            </button>
          </div>
          {showTransport && <div className="flex-1 min-w-0 flex justify-center order-3 md:order-none basis-full md:basis-auto"><Transport /></div>}
          {!showTransport && <span className="flex-1" />}
          <p role="status" aria-live="polite" className={`text-[13px] ${tone} flex items-center gap-2 min-w-0 truncate`}>
            {status.tone === 'live' && <span className="w-2 h-2 rounded-full bg-control motion-safe:animate-pulse" aria-hidden="true" />}
            {status.tone === 'now' && <span className="w-2 h-2 rounded-full bg-ink" aria-hidden="true" />}
            {status.text}
            {/* Hidden from screen readers, which would read out every change */}
            {status.progress && <span aria-hidden="true">{status.progress}</span>}
          </p>
          <button onClick={() => useStudio.getState().setTheme(theme === 'light' ? 'dark' : 'light')}
            className="md:not-short:hidden h-9 w-9 grid place-items-center rounded-lg text-ink-2" aria-label="Toggle theme">
            {theme === 'light' ? <Moon size={17} /> : <Sun size={17} />}
          </button>
        </header>

        <main className="min-h-0 min-w-0 flex flex-col bg-paper">
          {(engineStatus.phase === 'slow' || engineStatus.phase === 'failed') && (
            <Notice kind={engineStatus.phase === 'failed' ? 'error' : 'info'} text={engineStatus.message}>
              <button onClick={() => { focusContent(); useStudio.getState().restartEngine(); }} className={NOTICE_BUTTON}>Restart the simulator</button>
            </Notice>
          )}
          {waitingFor && showTransport && path !== '/' && (
            <Notice kind="info" text={`The program is waiting for ${waitingFor}. The console is on Code.`}>
              <Link href="/" className="shrink-0 font-semibold text-control">Open the console</Link>
            </Notice>
          )}
          {notice && (
            <Notice kind={notice.kind} text={notice.text}>
              <button onClick={() => { focusContent(); useStudio.getState().dismissNotice(); }} aria-label="Dismiss" className="text-ink-3 hover:text-ink"><X size={16} /></button>
            </Notice>
          )}
          {replaced && (
            <Notice kind="info" text={`${replaced.exampleId ? 'Your version of' : 'Your program'} ${replaced.fileName} was replaced.`}>
              <button onClick={() => { focusContent(); useStudio.getState().undoReplace(); }} className={NOTICE_BUTTON}>Undo</button>
              <button onClick={() => { focusContent(); useStudio.getState().forgetReplaced(); }} aria-label={`Let go of ${replaced.fileName}`} title="Let go of it" className="mt-0.5 text-ink-3 hover:text-ink"><X size={16} /></button>
            </Notice>
          )}
          <div className="flex-1 min-h-0 min-w-0">{children}</div>
        </main>
      </div>

      <nav aria-label="Modes" className="md:not-short:hidden grid grid-cols-6 border-t border-rule bg-plate text-plate-ink [--focus:var(--plate-ink)]">
        {MODES.map((m) => {
          const on = m.href === '/' ? path === '/' : path.startsWith(m.href);
          const Icon = m.icon;
          return (
            <Link key={m.href} href={m.href} aria-current={on ? 'page' : undefined}
              className={`min-h-14 short:min-h-11 -outline-offset-4 flex flex-col items-center justify-center gap-0.5 text-[10.5px] font-semibold ${on ? 'bg-paper text-control [--focus:var(--control)]' : 'text-plate-ink-2'}`}>
              <Icon size={19} strokeWidth={1.8} />{m.label}
            </Link>
          );
        })}
      </nav>
    </div>
  );
}
