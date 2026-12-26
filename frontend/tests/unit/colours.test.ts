import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const read = (path: string) => readFileSync(new URL(`../../${path}`, import.meta.url), 'utf8');
const css = read('src/app/globals.css'), design = read('../DESIGN.md');

type Colour = [r: number, g: number, b: number, a: number];
const parse = (text: string): Colour => {
  const hex = /^#(..)(..)(..)$/.exec(text);
  if (hex) return [...hex.slice(1).map((h) => parseInt(h, 16)), 1] as Colour;
  return text.match(/[\d.]+/g)!.map(Number) as Colour;
};
const over = ([r, g, b, a]: Colour, under: Colour): Colour => [...[r, g, b].map((v, i) => v * a + under[i] * (1 - a)), 1] as Colour;

/** The contrast ratio of WCAG 2. */
function contrast(one: Colour, two: Colour): number {
  const [light, dark] = [one, two].map((c) => {
    const [r, g, b] = c.slice(0, 3).map((v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }).sort((a, b) => b - a);
  return (light + 0.05) / (dark + 0.05);
}

const tokens = (block: string) => Object.fromEntries([...block.matchAll(/--([\w-]+): (#\w{6}|rgba\([^)]*\));/g)].map(([, name, value]) => [name, value]));
const paper = tokens(css.slice(css.indexOf(':root {'), css.indexOf(':root[data-theme="dark"]')));
const night = tokens(css.slice(css.indexOf(':root[data-theme="dark"]'), css.indexOf('@theme')));

// What is drawn on what. "a/b" is the see-through colour a on b, and "#1B1F24" a colour that is the same in both themes.
const TEXT: Record<string, string[]> = {
  '#1B1F24': ['highlight'],
  ink: ['paper', 'sheet', 'figure', 'control-tint/paper', 'correction-tint/paper', 'highlight-line/sheet'],
  'ink-2': ['paper', 'sheet', 'figure', 'control-tint/paper', 'correction-tint/paper'],
  'ink-3': ['paper', 'sheet', 'figure', 'control-tint/paper', 'control-tint/sheet', 'correction-tint/paper'],
  'figure-ink': ['paper'],
  control: ['paper', 'sheet', 'control-tint/paper', 'correction-tint/paper'],
  correction: ['paper', 'sheet', 'control-tint/paper', 'correction-tint/paper'],
  'plate-ink': ['plate', 'plate-2'],
  'plate-ink-2': ['plate', 'plate-2'],
};
const SHAPES: Record<string, string[]> = {
  edge: ['paper', 'sheet', 'figure'],   // the outline of a control
  focus: ['paper', 'sheet', 'figure'],  // the focus ring
  control: ['paper'],                   // the underline of the selected tab
  'plate-ink': ['plate', 'plate-2'],    // the focus ring on the rail
};

describe.each([['paper', paper], ['night', night]])('the %s theme', (_, theme) => {
  const colour = (name: string) => parse(theme[name] ?? name);
  const ground = (name: string) => name.split('/').map(colour).reduceRight((under, top) => over(top, under));
  const pairs = (table: Record<string, string[]>) => Object.entries(table).flatMap(([mark, grounds]) => grounds.map((on) => [mark, on]));

  it.each(pairs(TEXT))('has readable %s text on %s', (mark, on) => expect(contrast(colour(mark), ground(on))).toBeGreaterThanOrEqual(4.5));
  it.each(pairs(SHAPES))('has a visible %s on %s', (mark, on) => expect(contrast(colour(mark), ground(on))).toBeGreaterThanOrEqual(3));
});

it('uses the colours of DESIGN.md', () => {
  const described = Object.fromEntries([...design.matchAll(/^ {2}([\w-]+): "(#\w{6}|rgba\([^)]*\))"$/gm)].map(([, name, value]) => [name, value]));
  expect(described).toEqual({ ...paper, ...Object.fromEntries(Object.entries(night).map(([name, value]) => [`night-${name}`, value])) });
});
