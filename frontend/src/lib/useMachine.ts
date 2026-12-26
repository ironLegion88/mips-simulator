'use client';

import { useMemo } from 'react';
import { activate } from '@/isa/mips32/activate';
import { decode } from '@/isa/mips32/decode';
import { STACK_TOP } from './format';
import { changedRegisters, isLive, lineForAddress, useStudio, wordAt } from './store';

/** Everything a view needs about "now": the instruction at the PC, also when it stopped the program, and what the last step changed. */
export function useMachine() {
  const sim = useStudio((s) => s.sim);
  const prev = useStudio((s) => s.prev);
  const assembled = useStudio((s) => s.assembled);
  const source = useStudio((s) => s.source);
  const loadedFor = useStudio((s) => s.loadedFor);
  const changeTick = useStudio((s) => s.changeTick);

  return useMemo(() => {
    const live = isLive({ sim, loadedFor, source });
    const ended = live && (sim!.state === 'finished' || sim!.state === 'error');
    const pc = live ? sim!.pc : 0x00400000;
    const word = wordAt(assembled, pc);
    const decoded = word !== null && !(ended && sim!.state === 'finished') ? decode(word) : null;
    const regs = live ? sim!.registers : new Array(32).fill(0).map((_, i) => (i === 28 ? 0x10008000 : i === 29 ? STACK_TOP : 0));
    const mem = sim?.memory_view ?? {};
    const readMem = (addr: number) => mem[String(addr >>> 0)];
    const act = decoded ? activate(decoded, pc, regs, readMem) : null;
    const pcLine = lineForAddress(assembled, pc);
    const changed = live ? changedRegisters(sim, prev) : new Map<number, number>();
    const sourceLines = source.split('\n');
    return { sim, prev, live, ended, pc, word, decoded, act, pcLine, regs, changed, readMem, changeTick, assembled, sourceLines };
  }, [sim, prev, assembled, source, loadedFor, changeTick]);
}
