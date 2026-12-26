import { describe, expect, it } from 'vitest';
import { filterChapters, unreadChapters } from '../src/filter.js';
import { fastapiBundle } from './fixture.js';

const chapters = fastapiBundle().tour.chapters;
const all = chapters.flatMap((c) => c.stops);

describe('filterChapters', () => {
  it('keeps the tour for an empty or blank query', () => {
    expect(filterChapters(chapters, '')).toBe(chapters);
    expect(filterChapters(chapters, '   ')).toBe(chapters);
  });

  it('matches a name case-insensitively and drops chapters left empty', () => {
    const target = all[all.length - 1];
    if (!target) throw new Error('fixture has no stops');
    const out = filterChapters(chapters, target.name.toUpperCase());
    const numbers = out.flatMap((c) => c.stops.map((s) => s.number));
    expect(numbers).toContain(target.number);
    expect(out.every((c) => c.stops.length > 0)).toBe(true);
    expect(out.length).toBeLessThanOrEqual(chapters.length);
  });

  it('requires every word and also searches paths and stop numbers', () => {
    const target = all[0];
    if (!target) throw new Error('fixture has no stops');
    const byPath = filterChapters(chapters, `${target.path} ${target.name}`).flatMap((c) => c.stops);
    expect(byPath.map((s) => s.number)).toContain(target.number);
    expect(filterChapters(chapters, `${target.name} no-such-word-anywhere`)).toEqual([]);
    expect(filterChapters(chapters, '1').flatMap((c) => c.stops.map((s) => s.number))).toContain(1);
  });
});

describe('unreadChapters', () => {
  it('drops read stops and emptied chapters but keeps the stop being read', () => {
    const first = chapters[0];
    if (!first) throw new Error('fixture has no chapters');
    const read = new Set(first.stops.map((s) => s.number));
    const out = unreadChapters(chapters, read);
    expect(out.flatMap((c) => c.stops.map((s) => s.number)).some((n) => read.has(n))).toBe(false);
    expect(out.find((c) => c.kind === first.kind)).toBeUndefined();
    const keep = first.stops[0]?.number;
    const kept = unreadChapters(chapters, read, keep).flatMap((c) => c.stops.map((s) => s.number));
    expect(kept).toContain(keep);
  });

  it('is empty once everything is read', () => {
    expect(unreadChapters(chapters, new Set(all.map((s) => s.number)))).toEqual([]);
  });
});
