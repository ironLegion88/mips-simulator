export const TEXT_BASE = 0x00400000;
export const DATA_SEGMENT = 0x10000000; // $gp points into the part of it below DATA_BASE
export const DATA_BASE = 0x10010000;
export const HEAP_BASE = 0x10040000;
export const STACK_TOP = 0x7fffeffc; // initial $sp in this simulator (backend STACK_START)
export const KERNEL_BASE = 0x80000000;
export const MMIO_BASE = 0xffff0000;

export type NumFormat = 'hex' | 'dec' | 'udec' | 'bin';

export const u32 = (v: number) => v >>> 0;
export const s32 = (v: number) => v | 0;

export function hex(v: number, digits = 8): string {
  return '0x' + u32(v).toString(16).toUpperCase().padStart(digits, '0');
}

export function bin(v: number, group = true): string {
  const s = u32(v).toString(2).padStart(32, '0');
  return group ? s.replace(/(.{4})(?=.)/g, '$1 ') : s;
}

export function fmt(v: number, f: NumFormat): string {
  switch (f) {
    case 'hex': return hex(v);
    case 'dec': return String(s32(v));
    case 'udec': return String(u32(v));
    case 'bin': return bin(v);
  }
}

const buf = new DataView(new ArrayBuffer(8));

export function floatFromBits(bits: number): number {
  buf.setUint32(0, u32(bits));
  return buf.getFloat32(0);
}

export function doubleFromBits(hi: number, lo: number): number {
  buf.setUint32(0, u32(hi));
  buf.setUint32(4, u32(lo));
  return buf.getFloat64(0);
}

export function shortFloat(x: number): string {
  if (Number.isNaN(x)) return 'NaN';
  if (!Number.isFinite(x)) return x > 0 ? '+∞' : '−∞';
  if (x === 0) return Object.is(x, -0) ? '−0.0' : '0.0';
  const a = Math.abs(x);
  if (a >= 1e7 || a < 1e-4) return x.toExponential(4);
  return String(Number(x.toPrecision(7)));
}

/** Bytes of a word in memory order (MIPS here is little-endian, as in MARS). */
export function wordBytes(v: number): number[] {
  const w = u32(v);
  return [w & 0xff, (w >>> 8) & 0xff, (w >>> 16) & 0xff, (w >>> 24) & 0xff];
}

export function asciiOf(v: number): string {
  return wordBytes(v).map((b) => (b >= 32 && b < 127 ? String.fromCharCode(b) : '·')).join('');
}

/** An address typed by hand: hex, as addresses are everywhere in the app, with or without 0x. */
export function parseAddress(text: string): number | null {
  const digits = text.trim().toLowerCase().replace(/_/g, '').replace(/^0x/, '');
  return /^[0-9a-f]{1,8}$/.test(digits) ? parseInt(digits, 16) : null;
}

export function segmentOf(addr: number): string {
  const a = u32(addr);
  if (a >= MMIO_BASE) return 'mmio';
  if (a >= KERNEL_BASE) return 'kernel';
  if (a >= 0x7f000000) return 'stack';
  if (a >= HEAP_BASE) return 'heap';
  if (a >= DATA_SEGMENT) return '.data';
  if (a >= TEXT_BASE) return '.text';
  return 'reserved';
}

/** What each kind of read syscall waits for, with an example where one helps. */
const WANTED: Record<string, [what: string, like?: string]> = {
  int: ['an integer', '5 or -12'], float: ['a decimal number', '3.75'], double: ['a decimal number', '3.75'], string: ['a line of text'], char: ['a single character'],
};
export function wanted(kind: string | null | undefined, example = false): string {
  const [what, like] = WANTED[kind ?? ''] ?? ['input'];
  return example && like ? `${what}, like ${like}` : what;
}
