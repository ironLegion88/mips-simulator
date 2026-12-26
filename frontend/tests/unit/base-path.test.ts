import { readdirSync, readFileSync } from 'node:fs';
import { expect, it } from 'vitest';

it('asks for the files of public/ under the base path of the site', () => {
  const served = [...new Set(['engine', 'monaco', ...readdirSync('public')])]; // the first two are not in the repository
  const atTheRoot = new RegExp(`['"\`(]/(${served.join('|')})\\b`);
  const sources = readdirSync('src', { recursive: true, encoding: 'utf8' }).filter((name) => /\.(tsx?|mjs|css)$/.test(name));
  expect(sources.length).toBeGreaterThan(20);
  expect(sources.filter((name) => atTheRoot.test(readFileSync(`src/${name}`, 'utf8')))).toEqual([]);
});
