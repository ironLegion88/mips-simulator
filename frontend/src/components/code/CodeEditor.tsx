'use client';

import Editor, { loader, type Monaco, type OnMount } from '@monaco-editor/react';

// Served from /public/monaco (copied from node_modules by scripts/copy-monaco.mjs), never a CDN.
loader.config({ paths: { vs: `${process.env.NEXT_PUBLIC_BASE_PATH}/monaco/vs` } });
import { useEffect, useRef, useState } from 'react';
import { referenceOf, statement } from '@/isa/derive';
import type { IsaModule } from '@/isa/types';
import { useIsa, useStudio, isLive, lineForAddress } from '@/lib/store';

type Ed = Parameters<OnMount>[0];
const languagesReady = new Set<string>();

function cssVar(name: string) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function defineThemes(monaco: Monaco) {
  const mk = (base: 'vs' | 'vs-dark') => {
    const c = (n: string) => cssVar(n).replace('#', '');
    return {
      base, inherit: true,
      rules: [
        { token: 'comment', foreground: c('--ink-3'), fontStyle: 'italic' },
        { token: 'keyword', foreground: c('--ink'), fontStyle: 'bold' },
        { token: 'type.identifier', foreground: c('--ink'), fontStyle: 'bold' },
        { token: 'variable', foreground: c('--control') },
        { token: 'number', foreground: c('--ink-2') },
        { token: 'string', foreground: c('--ink-2'), fontStyle: 'italic' },
        { token: 'directive', foreground: c('--ink-2'), fontStyle: 'bold' },
        { token: 'identifier', foreground: c('--ink') },
        { token: 'delimiter', foreground: c('--ink-3') },
      ],
      colors: {
        'editor.background': cssVar('--sheet'),
        'editor.foreground': cssVar('--ink'),
        'editorLineNumber.foreground': cssVar('--ink-3'),
        'editorLineNumber.activeForeground': cssVar('--ink'),
        'editor.lineHighlightBackground': '#00000000',
        'editor.lineHighlightBorder': cssVar('--rule'),
        'editorCursor.foreground': cssVar('--control'),
        'editor.selectionBackground': cssVar('--control') + '33',
        'editor.inactiveSelectionBackground': cssVar('--control') + '1f',
        // A match in the text: the other colours are too faint on it
        'editor.findMatchForeground': cssVar('--ink'),
        'editor.findMatchHighlightForeground': cssVar('--ink'),
        'editorGutter.background': cssVar('--sheet'),
        'editorIndentGuide.background1': cssVar('--rule'),
        'editorWidget.background': cssVar('--paper'),
        'editorWidget.border': cssVar('--rule-2'),
        'editorHoverWidget.background': cssVar('--paper'),
        'editorHoverWidget.border': cssVar('--rule-2'),
        'editorError.foreground': cssVar('--correction'),
        'scrollbarSlider.background': cssVar('--rule-2') + '99',
        'scrollbarSlider.hoverBackground': cssVar('--ink-3') + '99',
      },
    };
  };
  const dark = document.documentElement.dataset.theme === 'dark';
  monaco.editor.defineTheme('plate', mk(dark ? 'vs-dark' : 'vs'));
}

/** Teaches the editor a language: its colours, its comments, and what registers and instructions are when the pointer rests on them. */
function setupLanguage(monaco: Monaco, { language, table, registers: { gpr } }: IsaModule) {
  const { id, comment, tokens } = language;
  if (languagesReady.has(id)) return;
  languagesReady.add(id);
  const reference = new Map(referenceOf(table).map((r) => [r.mn, r]));
  monaco.languages.register({ id });
  monaco.languages.setMonarchTokensProvider(id, tokens);
  monaco.languages.setLanguageConfiguration(id, { comments: { lineComment: comment } });
  monaco.languages.registerHoverProvider(id, {
    provideHover(model, position) {
      const word = model.getWordAtPosition(position);
      const line = model.getLineContent(position.lineNumber);
      if (word) {
        // A sign in front of a register's name is no part of the word for the editor
        const upTo = line.slice(0, word.endColumn - 1);
        const register = Object.entries(gpr.names).find(([, name]) => name.endsWith(word.word) && upTo.endsWith(name));
        if (register) return { contents: [{ value: `**${register[1]}** · register ${register[0]}` }, { value: gpr.roles[Number(register[0])] }] };
      }
      const mn = statement(line, language).match(/^[a-z][a-z0-9.]*/)?.[0];
      if (!mn) return null;
      const startCol = line.indexOf(mn) + 1;
      if (position.column < startCol || position.column > startCol + mn.length) return null;
      const ref = reference.get(mn);
      if (!ref) return null;
      return {
        range: new monaco.Range(position.lineNumber, startCol, position.lineNumber, startCol + mn.length),
        contents: [
          { value: `\`${ref.syntax}\` · ${ref.format === 'pseudo' ? 'pseudo-instruction' : ref.format + '-format'}` },
          { value: ref.does + (ref.note ? `\n\n${ref.note}` : '') },
        ],
      };
    },
  });
}

export default function CodeEditor() {
  const isa = useIsa();
  const source = useStudio((s) => s.source);
  const problems = useStudio((s) => s.problems);
  const breakpoints = useStudio((s) => s.breakpoints);
  const sim = useStudio((s) => s.sim);
  const assembled = useStudio((s) => s.assembled);
  const loadedFor = useStudio((s) => s.loadedFor);
  const theme = useStudio((s) => s.theme);
  const edRef = useRef<Ed | null>(null);
  const monacoRef = useRef<Monaco | null>(null);
  const decoRef = useRef<string[]>([]);
  const marksRef = useRef<string[]>([]); // those of the breakpoints
  // The editor loads after the first render; what is drawn in it has to wait, and then be drawn once
  const [mounted, setMounted] = useState(false);

  const pcLine = sim && isLive({ sim, loadedFor, source }) && sim.state !== 'finished' ? lineForAddress(assembled, sim.pc) : null;

  const onMount: OnMount = (editor, monaco) => {
    edRef.current = editor;
    monacoRef.current = monaco;
    editor.onMouseDown((e) => {
      const t = e.target.type;
      if ((t === monaco.editor.MouseTargetType.GUTTER_GLYPH_MARGIN || t === monaco.editor.MouseTargetType.GUTTER_LINE_NUMBERS) && e.target.position) {
        useStudio.getState().toggleBreakpoint(e.target.position.lineNumber);
      }
    });
    editor.addCommand(monaco.KeyCode.F9, () => {
      const p = editor.getPosition();
      if (p) useStudio.getState().toggleBreakpoint(p.lineNumber);
    });
    // Let F5 / F10 reach the app's run controls instead of Monaco.
    editor.addCommand(monaco.KeyCode.F5, () => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'F5' })));
    editor.addCommand(monaco.KeyCode.F10, () => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'F10' })));
    editor.addCommand(monaco.KeyMod.Shift | monaco.KeyCode.F10, () => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'F10', shiftKey: true })));
    document.fonts?.ready.then(() => monaco.editor.remeasureFonts());
    setMounted(true);
  };

  // theme follows the page
  useEffect(() => {
    const m = monacoRef.current;
    if (!m) return;
    defineThemes(m);
    m.editor.setTheme('plate');
  }, [theme]);

  // An edit moves the breakpoints with their lines, as it moves their marks
  const onChange = (text = '') => {
    const lines = marksRef.current.flatMap((id) => edRef.current?.getModel()?.getDecorationRange(id)?.startLineNumber ?? []);
    useStudio.getState().setSource(text, [...new Set(lines)].sort((a, b) => a - b));
  };

  // breakpoints + PC decorations
  useEffect(() => {
    const ed = edRef.current, m = monacoRef.current;
    if (!ed || !m) return;
    const decos = breakpoints.map((l) => ({
      range: new m.Range(l, 1, l, 1),
      options: { glyphMarginClassName: l === pcLine ? 'bp-glyph pc-glyph' : 'bp-glyph', glyphMarginHoverMessage: { value: 'Breakpoint · click to remove' }, stickiness: 1 },
    }));
    if (pcLine) {
      decos.push({ range: new m.Range(pcLine, 1, pcLine, 1), options: { isWholeLine: true, className: 'pc-line', glyphMarginClassName: breakpoints.includes(pcLine) ? 'bp-glyph pc-glyph' : 'pc-glyph', glyphMarginHoverMessage: { value: 'Next instruction (PC)' }, stickiness: 1 } as never });
      decos.push({ range: new m.Range(pcLine, 1, pcLine, 1000), options: { inlineClassName: 'pc-text', stickiness: 1 } as never });
      ed.revealLineInCenterIfOutsideViewport(pcLine);
    }
    decoRef.current = ed.deltaDecorations(decoRef.current, decos);
    marksRef.current = decoRef.current.slice(0, breakpoints.length);
  }, [breakpoints, pcLine, mounted]);

  // assembler errors as squiggles
  useEffect(() => {
    const ed = edRef.current, m = monacoRef.current;
    const model = ed?.getModel();
    if (!m || !model) return;
    m.editor.setModelMarkers(model, 'asm', problems.filter((p) => p.line && p.line > 0).map((p) => ({
      startLineNumber: p.line!, endLineNumber: p.line!, startColumn: 1, endColumn: model.getLineMaxColumn(Math.min(p.line!, model.getLineCount())),
      message: p.message, severity: m.MarkerSeverity.Error,
    })));
  }, [problems, mounted]);

  return (
    <Editor
      language={isa.language.id}
      theme="plate"
      value={source}
      onChange={onChange}
      beforeMount={(m) => { setupLanguage(m, isa); defineThemes(m); }}
      onMount={onMount}
      loading={<div className="h-full grid place-items-center text-ink-3 text-[13px]">Opening the editor…</div>}
      options={{
        fontFamily: '"Atkinson Hyperlegible Mono", ui-monospace, Consolas, monospace',
        fontSize: 14,
        lineHeight: 24,
        glyphMargin: true,
        lineNumbersMinChars: 3,
        minimap: { enabled: false },
        scrollBeyondLastLine: false,
        renderFinalNewline: 'on', // on Linux the editor would dim the number of an empty last line
        renderLineHighlight: 'line',
        overviewRulerLanes: 0,
        hideCursorInOverviewRuler: true,
        padding: { top: 12, bottom: 12 },
        smoothScrolling: true,
        automaticLayout: true,
        tabSize: 4,
        fontLigatures: false,
        guides: { indentation: false },
        scrollbar: { verticalScrollbarSize: 10, horizontalScrollbarSize: 10 },
      }}
    />
  );
}
