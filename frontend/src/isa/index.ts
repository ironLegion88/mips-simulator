import { mips32 } from './mips32';
import type { IsaModule } from './types';

const MODULES = new Map<string, IsaModule>([mips32].map((isa) => [isa.id, isa]));

/** The instruction set with this id; without one, that of a simulator that does not say. */
export function isaOf(id = 'mips32'): IsaModule {
  const isa = MODULES.get(id);
  if (!isa) throw new Error(`This page does not know the instruction set "${id}".`);
  return isa;
}
