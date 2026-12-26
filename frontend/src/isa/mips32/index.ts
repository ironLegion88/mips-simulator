import type { IsaModule } from '../types';
import { activate, SIGNALS, stageUse } from './activate';
import { decode, formatName, rtl } from './decode';
import { EXAMPLES, NEW_FILE } from './examples';
import Figure from './Figure';
import { language } from './language';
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
  language,
  examples: EXAMPLES,
  newFile: NEW_FILE,
};
