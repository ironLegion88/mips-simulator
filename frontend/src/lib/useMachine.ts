'use client';

import { useMemo } from 'react';
import { firstRegisters } from '@/isa/derive';
import { changedRegisters, isLive, lineForAddress, useIsa, useStudio, wordAt } from './store';

/** Everything a view needs about "now": the instruction at the PC, also when it stopped the program, and what the last step changed. */
export function useMachine() {
  const isa = useIsa();
  const sim = useStudio((s) => s.sim);
  const prev = useStudio((s) => s.prev);
  const assembled = useStudio((s) => s.assembled);
  const source = useStudio((s) => s.source);
  const loadedFor = useStudio((s) => s.loadedFor);
  const changeTick = useStudio((s) => s.changeTick);

  return useMemo(() => {
    const live = isLive({ sim, loadedFor, source });
    const ended = live && (sim!.state === 'finished' || sim!.state === 'error');
    const start = isa.environment.start.text;
    const pc = live ? sim!.pc : start;
    const word = wordAt(assembled, pc, start);
    const decoded = word !== null && !(ended && sim!.state === 'finished') ? isa.decode(word) : null;
    const regs = live ? sim!.registers : firstRegisters(isa);
    const mem = sim?.memory_view ?? {};
    const readMem = (addr: number) => mem[String(addr >>> 0)];
    const act = decoded ? isa.figure.activate(decoded, pc, regs, readMem) : null;
    const pcLine = lineForAddress(assembled, pc);
    const changed = live ? changedRegisters(sim, prev) : new Map<number, number>();
    const sourceLines = source.split('\n');
    return { sim, prev, live, ended, pc, word, decoded, act, pcLine, regs, changed, readMem, changeTick, assembled, sourceLines };
  }, [isa, sim, prev, assembled, source, loadedFor, changeTick]);
}
