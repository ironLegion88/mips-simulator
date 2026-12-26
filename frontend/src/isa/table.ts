// The shape of the data that tools/gen_isa.py writes to isa/<id>/table.generated.ts from the files in isa/<id>/.
// The TOML files say what each key means.

export type FieldPiece = readonly [hi: number, lo: number, at: number];

export interface FormatSpec {
  readonly fields: Readonly<Record<string, readonly FieldPiece[]>>;
  /** Fields that identify the instruction when decoding. */
  readonly key: readonly string[];
  /** Textbook format letter shown to learners: R, I, J, FR or FI. */
  readonly family: string;
  /** Register-read order of the format's source fields. */
  readonly sources: readonly string[];
}

export interface OperandTypeSpec {
  readonly kind: 'register' | 'immediate' | 'pcrel' | 'pseudodirect' | 'condition';
  readonly file?: string;
  readonly even?: boolean;
  readonly bits?: number;
  readonly signed?: boolean | 'either';
  readonly base?: string;
  readonly scale?: number;
  readonly accepts?: readonly string[];
}

/** [operand name, operand type, field it is encoded in] */
export type OperandSpec = readonly [name: string, type: string, field: string];

export interface InstrSpec {
  readonly name: string;
  readonly kind: 'real' | 'pseudo';
  readonly format: string | null;
  readonly syntax: string;
  readonly operands: readonly OperandSpec[];
  readonly defaults: Readonly<Record<string, number>>;
  readonly leading: string | null;
  readonly fixed: Readonly<Record<string, number>>;
  readonly base: number | null;
  readonly mask: number | null;
  readonly match: number | null;
  readonly word: number | null;
  readonly reads: readonly string[];
  readonly writes: readonly string[];
  readonly class: string | null;
  readonly path: string | null;
  /** The unit whose cycles in EX the pipeline model can be told: "multiply" or "divide". */
  readonly unit: string | null;
  readonly traps: readonly string[];
  readonly memory: { readonly size: number; readonly signed?: boolean } | null;
  readonly group: string | null;
  readonly does: string | null;
  readonly note: string | null;
  readonly rtl: string | null;
  readonly origin: string | null;
  readonly expander: string | null;
  readonly size_estimate: number | null;
}

export interface RegisterFileSpec {
  readonly id: string;
  /** How many register numbers there are; only those in `names` are registers. */
  readonly count: number;
  readonly width: number;
  readonly names: Readonly<Record<number, string>>;
  /** What comes before the number where a register is written by number: "$" for $8. */
  readonly numeric: string | null;
  readonly zero: number | null;
  /** The pipeline model's number for register 0, or null where it does not track the file. */
  readonly timing_base: number | null;
  readonly at_reset: Readonly<Record<number, number>>;
  readonly at_load: Readonly<Record<number, number>>;
  readonly pointers: { readonly global?: number; readonly stack?: number; readonly frame?: number };
  readonly captions: Readonly<Record<number, string>>;
  readonly roles: Readonly<Record<number, string>>;
}

export interface SegmentSpec {
  readonly id: string;
  /** Lowest and highest address, both included. */
  readonly first: number;
  readonly last: number;
  readonly access: readonly ('load' | 'store' | 'fetch')[];
}

/** How the pages name the addresses from `first` up to the region above. */
export interface RegionSpec {
  readonly id: string;
  readonly label: string;
  readonly first: number;
  /** The address that the Memory page lists. */
  readonly base: number;
  /** Null for a region that the Memory page does not list. */
  readonly name: string | null;
  readonly note: string | null;
  /** "file.register" or "pc". */
  readonly pointer: string | null;
}

export interface CauseSpec {
  readonly code: number;
  readonly name: string;
  readonly text: string;
  readonly trap: string | null;
  /** False for one that is only described: nothing in the simulator raises it. */
  readonly raised: boolean;
}

export interface SyscallSpec {
  readonly number: number;
  readonly name: string;
  readonly args: string;
  readonly result: string;
  readonly input: 'int' | 'float' | 'double' | 'string' | 'char' | null;
  /** When it waits for its input, or null if it always does. */
  readonly input_when: string | null;
}

export interface Environment {
  /** The register that holds the number of the system call, as "file.register". */
  readonly syscall_number: string;
  /** Where a program's instructions, its data and its heap begin. */
  readonly start: { readonly text: number; readonly data: number; readonly heap: number };
  /** Lowest first. */
  readonly segments: readonly SegmentSpec[];
  /** Highest first. */
  readonly regions: readonly RegionSpec[];
  readonly exception_vector: number;
  readonly exception_causes: readonly CauseSpec[];
  readonly syscalls: readonly SyscallSpec[];
}

export interface IsaTable {
  readonly id: string;
  readonly name: string;
  readonly word_bits: number;
  readonly byte_order: string;
  readonly classes: readonly string[];
  readonly paths: readonly string[];
  readonly field_labels: Readonly<Record<string, string>>;
  readonly opcode_names: Readonly<Record<number, string>>;
  /** The class of a word that has one of these opcodes and matches no instruction. For other opcodes it is "other". */
  readonly unmatched_classes: Readonly<Record<number, string>>;
  readonly formats: Readonly<Record<string, FormatSpec>>;
  readonly operand_types: Readonly<Record<string, OperandTypeSpec>>;
  readonly instructions: readonly InstrSpec[];
  /** [mask, [[match, index into instructions], ...]], exact words first. */
  readonly decode: readonly (readonly [number, readonly (readonly [number, number])[]])[];
  readonly real: Readonly<Record<string, number>>;
  readonly pseudo: Readonly<Record<string, number>>;
}
