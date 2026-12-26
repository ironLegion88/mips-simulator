import type { languages } from 'monaco-editor';
import type { ComponentType, ReactNode } from 'react';
import type { SimState } from '@/lib/types';
import type { Environment, IsaTable, RegisterFileSpec } from './table';

export type FieldKind = 'ctl' | 'reg' | 'imm';
/** Neighbouring bits of an instruction word that mean one thing. */
export interface Field { name: string; bits: number; value: number; kind: FieldKind; note: string }

/** An instruction word, read. The modules add what their own figure and pipeline glyphs need. */
export interface Decoded {
  word: number;
  /** "?" if the word is no instruction. */
  mnemonic: string;
  /** The instruction as the pages print it. */
  text: string;
  /** From the highest bit to the lowest; together all bits of the word. */
  fields: Field[];
}

/** 1 for a control signal that is asserted, 0 for one that is not, 'X' where it makes no difference. */
export type Signal = 0 | 1 | 'X';

/** What the single-cycle datapath does with one instruction. */
export interface Activation {
  /** The units and wires of the figure that carry the instruction. */
  units: Set<string>;
  wires: Set<string>;
  /** Each signal of the figure by name; one of several bits is written out, as in "10". */
  control: Readonly<Record<string, Signal | string>>;
  nextPc: number;
  /** Null for an instruction that is not a branch. */
  taken: boolean | null;
  /** The values that the figure prints on its wires. */
  values: Readonly<Partial<Record<string, string>>>;
  caption: string;
}

export interface FigureProps {
  decoded: Decoded | null;
  act: Activation | null;
  ended: boolean;
  variant: 'compact' | 'full';
  /** Changes with every step, so that the wires are drawn anew. */
  inkKey: number;
  figureNo?: number;
}

/** The stages of the pipeline diagram in which an instruction does something. */
export interface StageUse { reads: boolean; alu: boolean; mem: boolean; writes: boolean }

/** The assembly language, as the editor colours it and the pages quote it. */
export interface Language {
  /** What its programmers call it. */
  name: string;
  /** Monaco's name for it. */
  id: string;
  /** What a comment starts with. */
  comment: string;
  /** The label that a line, without the spaces before it, may start with. */
  label: RegExp;
  /** Its tokens are called comment, type.identifier (labels), directive, keyword (mnemonics), variable (registers), number, string, delimiter and identifier. */
  tokens: languages.IMonarchLanguage;
}

export interface Example {
  id: string;
  title: string;
  file: string;
  topic: 'Procedures & stack' | 'Basics' | 'Memory & cache' | 'Pipeline' | 'Floating point' | 'Console I/O';
  level: 'Start here' | 'Core' | 'Deeper';
  summary: string;
  watch: string;
  mode: 'Code' | 'Datapath' | 'Memory' | 'Profile';
  source: string;
  breakpoints: number[];
}

/** A tab of the inspector. */
export interface Panel {
  /** In links to it: ?tab=fpu. */
  id: string;
  label: string;
  /** It gets the state instead of asking the store, which imports the modules and so cannot be imported by them. */
  Component: ComponentType<{ sim: SimState | null }>;
}

/** Where a program runs differently here than in the simulator that learners may know. */
export interface Differences {
  /** The other simulator, its version, and what the link to this list on Learn ends with. */
  from: string;
  version: string;
  anchor: string;
  intro: string;
  /** What the other one does with input that Opcodile refuses and asks for again. */
  refusedInput: string;
  rows: readonly { when: string; here: string; there: string; why: string }[];
}

/** Everything the pages know about one instruction set. docs/spec/isa-module-v1.md explains how its parts fit together. */
export interface IsaModule {
  /** As the simulator's state gives it. */
  id: string;
  name: string;

  // Generated from the files in isa/<id>/; derive.ts reads them for the pages
  table: IsaTable;
  /** By id. The general registers are "gpr". */
  registers: Readonly<Record<string, RegisterFileSpec>>;
  environment: Environment;

  decode(word: number): Decoded;
  /** What the instruction does, as a register-transfer line. */
  rtl(d: Decoded): string;
  /** What a reader calls the format of the instruction. */
  formatName(d: Decoded): string;
  stageUse(d: Decoded): StageUse;

  /** The single-cycle datapath. */
  figure: {
    Component: ComponentType<FigureProps>;
    /** The control signals, in the order in which the Datapath page lists them. */
    signals: readonly { name: string; does: string }[];
    activate(d: Decoded, pc: number, regs: number[], readMem?: (addr: number) => number | undefined): Activation;
  };

  /** Registers that the Registers tab shows beside the PC; without a state they are 0. */
  extraRegisters(sim: SimState | null): { name: string; value: number; changed: boolean }[];
  /** The inspector's tabs for what only this machine has. */
  panels: readonly Panel[];

  language: Language;
  /** The first one is the program of a first visit. */
  examples: readonly Example[];
  /** The text of a new program. */
  newFile: string;
  /** What Convert has for disassembling at first: a word in hex on each line. */
  sampleWords: string;
  /** What the console shows before a program has printed something. */
  nothingPrinted: string;

  // Learn
  guides: readonly { id: string; title: string; body: ReactNode }[];
  questions: readonly { q: string; a: string }[];
  differences: Differences;
}
