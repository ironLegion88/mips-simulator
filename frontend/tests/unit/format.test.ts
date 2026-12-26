import { describe, expect, it } from 'vitest';
import {
  asciiOf, bin, DATA_BASE, doubleFromBits, floatFromBits, fmt, HEAP_BASE, hex, KERNEL_BASE, MMIO_BASE, parseAddress, segmentOf,
  shortFloat, STACK_TOP, TEXT_BASE, wordBytes,
} from '@/lib/format';

describe('numbers', () => {
  it('shows one word in each format', () => {
    expect(fmt(0xfffffff8, 'hex')).toBe('0xFFFFFFF8');
    expect(fmt(0xfffffff8, 'dec')).toBe('-8');
    expect(fmt(0xfffffff8, 'udec')).toBe('4294967288');
    expect(fmt(0xfffffff8, 'bin')).toBe('1111 1111 1111 1111 1111 1111 1111 1000');
  });

  it('reads a negative number as the word that holds it', () => {
    expect(hex(-1)).toBe('0xFFFFFFFF');
    expect(fmt(-1, 'udec')).toBe('4294967295');
  });

  it('pads to the digits asked for', () => {
    expect(hex(0x2a, 4)).toBe('0x002A');
    expect(bin(5, false)).toBe('00000000000000000000000000000101');
  });
});

describe('floating point', () => {
  it('reads the bits of floats and doubles', () => {
    expect(floatFromBits(0x40600000)).toBe(3.5);
    expect(doubleFromBits(0xc0080000, 0)).toBe(-3);
    expect(floatFromBits(0x7fc00000)).toBeNaN();
  });

  it.each([
    [0, '0.0'], [-0, '−0.0'], [NaN, 'NaN'], [Infinity, '+∞'], [-Infinity, '−∞'],
    [3.5, '3.5'], [Math.fround(0.1), '0.1'], [12345678, '1.2346e+7'], [0.00001, '1.0000e-5'],
  ])('shortens %d to %s', (x, text) => expect(shortFloat(x)).toBe(text));
});

describe('memory', () => {
  it('reads the bytes of a word in memory order, lowest address first', () => {
    expect(wordBytes(0x6c6c6548)).toEqual([0x48, 0x65, 0x6c, 0x6c]);
    expect(asciiOf(0x6c6c6548)).toBe('Hell');
    expect(asciiOf(0x000a7f21)).toBe('!···');
  });

  it('names the region of an address, up to its last word', () => {
    const regions: [number, string][] = [
      [0, 'reserved'], [TEXT_BASE, '.text'], [DATA_BASE, '.data'], [HEAP_BASE, 'heap'], [STACK_TOP, 'stack'], [KERNEL_BASE, 'kernel'], [MMIO_BASE, 'mmio'],
    ];
    for (const [address, name] of regions) expect(segmentOf(address)).toBe(name);
    expect(segmentOf(HEAP_BASE - 4)).toBe('.data');
    expect(segmentOf(0x10008000)).toBe('.data'); // where $gp points
    expect(segmentOf(0x10000000 - 4)).toBe('.text');
    expect(segmentOf(KERNEL_BASE - 4)).toBe('stack');
    expect(segmentOf(MMIO_BASE - 4)).toBe('kernel');
  });

  it('reads an address typed by hand', () => {
    expect(parseAddress('0x10010000')).toBe(DATA_BASE);
    expect(parseAddress('  0X7FFFEFFC ')).toBe(STACK_TOP);
    expect(parseAddress('0x1001_0000')).toBe(DATA_BASE);
    expect(parseAddress('7fffeffc')).toBe(STACK_TOP);
    expect(parseAddress('10010000')).toBe(DATA_BASE); // hex, although all its digits are decimal ones
    expect(parseAddress('FFFFFFFF')).toBe(0xffffffff);
    for (const text of ['', '0x', 'main', '1001000g', '$sp', '-4', '0x110010000']) expect(parseAddress(text)).toBeNull();
  });
});
