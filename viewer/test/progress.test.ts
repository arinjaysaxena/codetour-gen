import { describe, expect, it } from 'vitest';
import { chapterProgress, loadVisited, nextUnread, previousUnread, progressKey, resumeStop, saveVisited, toggleChapterRead, toggleRead } from '../src/progress.js';
import { fastapiBundle } from './fixture.js';

function memoryStorage(initial: Record<string, string> = {}) {
  const data = new Map(Object.entries(initial));
  return {
    data,
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
    removeItem: (k: string) => void data.delete(k),
  };
}

const tour = fastapiBundle().tour;

describe('progress', () => {
  it('round-trips the stops that were seen', () => {
    const storage = memoryStorage();
    saveVisited(tour, new Set([3, 1, 2]), storage);
    expect(storage.data.get(progressKey(tour))).toBe('[1,2,3]');
    expect([...loadVisited(tour, storage)]).toEqual([1, 2, 3]);
  });

  it('forgets everything when saving an empty set', () => {
    const storage = memoryStorage();
    saveVisited(tour, new Set([1]), storage);
    saveVisited(tour, new Set(), storage);
    expect(storage.data.size).toBe(0);
  });

  it('ignores malformed data and stop numbers the tour does not have', () => {
    const key = progressKey(tour);
    expect(loadVisited(tour, memoryStorage({ [key]: 'not json' })).size).toBe(0);
    expect(loadVisited(tour, memoryStorage({ [key]: '{"a":1}' })).size).toBe(0);
    expect([...loadVisited(tour, memoryStorage({ [key]: '[1,"2",9999,null,2]' }))]).toEqual([1, 2]);
  });

  it('keys progress by the tour so a rebuilt tour with other stops starts fresh', () => {
    const other = structuredClone(tour);
    const first = other.chapters[0]?.stops[0];
    if (!first) throw new Error('fixture has no stops');
    first.symbol_id = `${first.symbol_id}-renamed`;
    expect(progressKey(other)).not.toBe(progressKey(tour));
    expect(progressKey(structuredClone(tour))).toBe(progressKey(tour));
  });

  it('survives storage that throws', () => {
    const broken = {
      getItem: () => { throw new Error('denied'); },
      setItem: () => { throw new Error('quota'); },
      removeItem: () => { throw new Error('denied'); },
    };
    expect(loadVisited(tour, broken).size).toBe(0);
    expect(() => { saveVisited(tour, new Set([1]), broken); }).not.toThrow();
  });
});

describe('nextUnread', () => {
  const numbers = [1, 2, 3, 4, 5];

  it('finds the first unread stop after the current one', () => {
    expect(nextUnread(numbers, new Set([1, 2]), 2)).toBe(3);
    expect(nextUnread(numbers, new Set([1, 2, 3, 4]), 2)).toBe(5);
  });

  it('wraps to the start of the tour and skips the current stop', () => {
    expect(nextUnread(numbers, new Set([3, 4, 5]), 5)).toBe(1);
    expect(nextUnread(numbers, new Set([2, 4, 5]), 4)).toBe(1);
    expect(nextUnread(numbers, new Set(), 3)).toBe(4);
  });

  it('returns nothing when every stop has been read', () => {
    expect(nextUnread(numbers, new Set(numbers), 3)).toBeUndefined();
    expect(nextUnread([7], new Set(), 7)).toBeUndefined();
  });
});

describe('previousUnread', () => {
  const numbers = [1, 2, 3, 4, 5];

  it('finds the nearest unread stop before the current one', () => {
    expect(previousUnread(numbers, new Set([4, 5]), 4)).toBe(3);
    expect(previousUnread(numbers, new Set([2, 3, 5]), 5)).toBe(4);
    expect(previousUnread(numbers, new Set([3, 4]), 4)).toBe(2);
  });

  it('wraps to the end of the tour and skips the current stop', () => {
    expect(previousUnread(numbers, new Set([1, 2]), 1)).toBe(5);
    expect(previousUnread(numbers, new Set([1, 5]), 1)).toBe(4);
    expect(previousUnread(numbers, new Set(), 3)).toBe(2);
  });

  it('returns nothing when every stop has been read', () => {
    expect(previousUnread(numbers, new Set(numbers), 3)).toBeUndefined();
    expect(previousUnread([7], new Set(), 7)).toBeUndefined();
  });
});

describe('resumeStop', () => {
  const numbers = [1, 2, 3, 4];

  it('reopens at the first unread stop of a tour that was started', () => {
    expect(resumeStop(numbers, new Set([1, 2]))).toBe(3);
    expect(resumeStop(numbers, new Set([2, 3]))).toBe(1);
  });

  it('leaves a tour that was never read, or is read through, to open at the start', () => {
    expect(resumeStop(numbers, new Set())).toBeUndefined();
    expect(resumeStop(numbers, new Set([1, 2, 3, 4]))).toBeUndefined();
    expect(resumeStop(numbers, new Set([99]))).toBeUndefined();
  });
});

describe('toggleRead', () => {
  it('flips a stop without changing the set it was given', () => {
    const read: ReadonlySet<number> = new Set([1, 2]);
    expect([...toggleRead(read, 2)]).toEqual([1]);
    expect([...toggleRead(read, 3)].sort()).toEqual([1, 2, 3]);
    expect([...read]).toEqual([1, 2]);
  });

  it('counts the read stops of a chapter', () => {
    const chapter = tour.chapters[0];
    expect(chapter).toBeDefined();
    if (!chapter) return;
    const numbers = chapter.stops.map((s) => s.number);
    expect(chapterProgress(chapter, new Set())).toEqual({ read: 0, total: numbers.length });
    expect(chapterProgress(chapter, new Set([numbers[0] ?? -1, 9999]))).toEqual({ read: 1, total: numbers.length });
    expect(chapterProgress(chapter, new Set(numbers))).toEqual({ read: numbers.length, total: numbers.length });
  });
});

describe('toggleChapterRead', () => {
  it('marks a partly read chapter fully read, and a fully read chapter unread, leaving other stops alone', () => {
    const chapter = tour.chapters[0];
    if (!chapter) throw new Error('fixture needs a chapter');
    const numbers = chapter.stops.map((s) => s.number);
    const other = 9999;
    const start: ReadonlySet<number> = new Set([numbers[0] ?? -1, other]);
    const all = toggleChapterRead(start, chapter);
    expect(numbers.every((n) => all.has(n))).toBe(true);
    expect(all.has(other)).toBe(true);
    const none = toggleChapterRead(all, chapter);
    expect(numbers.some((n) => none.has(n))).toBe(false);
    expect(none.has(other)).toBe(true);
    expect([...start].sort()).toEqual([...new Set([numbers[0] ?? -1, other])].sort());
  });
});
