import { describe, expect, it } from 'vitest';
import {
  asciiOf, bin, doubleFromBits, floatFromBits, fmt, hex, parseAddress, parseWhole, shortFloat, wordBytes,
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

describe('settings', () => {
  it('takes a whole number within its limits', () => {
    expect(parseWhole('0', 0, 1000)).toBe(0);
    expect(parseWhole(' 020 ', 0, 1000)).toBe(20);
    expect(parseWhole('1000', 0, 1000)).toBe(1000);
    for (const text of ['', ' ', '1001', '-1', '2.5', '1e2', '0x10', 'ten']) expect(parseWhole(text, 0, 1000), text).toBeNull();
    expect(parseWhole('0', 1, 100)).toBeNull();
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

  it('reads an address typed by hand', () => {
    expect(parseAddress('0x10010000')).toBe(0x10010000);
    expect(parseAddress('  0X7FFFEFFC ')).toBe(0x7fffeffc);
    expect(parseAddress('0x1001_0000')).toBe(0x10010000);
    expect(parseAddress('7fffeffc')).toBe(0x7fffeffc);
    expect(parseAddress('10010000')).toBe(0x10010000); // hex, although all its digits are decimal ones
    expect(parseAddress('FFFFFFFF')).toBe(0xffffffff);
    for (const text of ['', '0x', 'main', '1001000g', '$sp', '-4', '0x110010000']) expect(parseAddress(text)).toBeNull();
  });
});
