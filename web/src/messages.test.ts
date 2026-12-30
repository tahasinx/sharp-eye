import { readdirSync, readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { stillness } from './camera';
import { messages } from './messages';
import { ticks } from './pages/Report';

const holes = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
const read = (dir: string, end: RegExp) => readdirSync(dir, { recursive: true, encoding: 'utf8' }).filter((f) => end.test(f)).map((f) => readFileSync(`${dir}/${f}`, 'utf8')).join('\n');

test('both languages fill in the same values, and Bangla is written in Bangla', () => {
  for (const [key, [en, bn]] of Object.entries(messages)) { expect(holes(bn), key).toEqual(holes(en)); if (key !== 'common.language' && key !== 'look.alt') expect(bn, key).toMatch(/[\u0980-\u09ff]/); }
});

test('every rule the server can break has a sentence', () => {
  const source = read('../sharp_eye', /\.py$/);
  const codes = [...source.matchAll(/RuleError\(\s*"([\w.]+)"/g)].map((m) => m[1]!).concat([...source.matchAll(/missing\("(\w+)"\)/g)].map((m) => `notFound.${m[1]}`), [...source.matchAll(/text\([^"\n]*"(\w+\.\w+)"\)/g)].map((m) => m[1]!));
  expect(codes.length).toBeGreaterThan(30);
  for (const code of codes) expect(messages, code).toHaveProperty([`error.${code}`]);
  for (const [, why] of source.matchAll(/Look\("unsure", [\w.]+, "(\w+)"/g)) expect(messages, why).toHaveProperty([`reason.${why}`]);
});

test('no sentence is left over', () => {
  const pages = read('src', /\.tsx?$/).replace(/export const messages[\s\S]*?as const satisfies/, '');
  expect(Object.keys(messages).filter((key) => !/^(error|role|verdict|reason|goods|land|find)\./.test(key) && !pages.includes(`'${key}'`))).toEqual([]);
});

test('axis steps are round and reach the top', () => {
  expect(ticks(3)).toEqual([0, 1, 2, 3]);
  expect(ticks(23)).toEqual([0, 10, 20, 30]);
  expect(ticks(0)).toEqual([0, 1]);
});

test('each product is judged once, when it lies still', () => {
  const now = stillness();
  const frame = (v: number) => new Uint8ClampedArray(48 * 4).fill(v);
  const seen = [90, 90, 90, 90, 90, 90, 200, 120, 60, 61, 60, 61, 60, 60].map((v) => now(frame(v)));
  expect(seen.map((s, i) => (s ? i : -1)).filter((i) => i >= 0)).toEqual([3, 11]);
});
