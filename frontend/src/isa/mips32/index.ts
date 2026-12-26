import type { IsaModule } from '../types';
import { activate, SIGNALS, stageUse } from './activate';
import { decode, formatName, rtl } from './decode';
import { EXAMPLES, NEW_FILE } from './examples';
import Figure from './Figure';
import { language } from './language';
import { DIFFERENCES, GUIDES, QUESTIONS } from './learn';
import { Cp0, extraRegisters, Fpu } from './panels';
import { ENVIRONMENT, MIPS32, REGISTERS } from './table.generated';

/** What the pages know about MIPS32. */
export const mips32: IsaModule = {
  id: MIPS32.id,
  name: MIPS32.name,
  table: MIPS32,
  registers: REGISTERS,
  environment: ENVIRONMENT,
  decode, rtl, formatName, stageUse,
  figure: { Component: Figure, signals: SIGNALS, activate },
  extraRegisters,
  panels: [{ id: 'fpu', label: 'FPU', Component: Fpu }, { id: 'cp0', label: 'CP0', Component: Cp0 }],
  language,
  examples: EXAMPLES,
  newFile: NEW_FILE,
  sampleWords: '0x23BDFFF8\n0xAFBF0004\n0xAFA40000\n0x28880002\n0x11000003', // the first lines of a recursive function
  nothingPrinted: 'Nothing printed yet. Text from print_int, print_string, print_char and print_float appears here.',
  guides: GUIDES,
  questions: QUESTIONS,
  differences: DIFFERENCES,
};
