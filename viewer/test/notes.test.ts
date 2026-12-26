import { describe, expect, it } from 'vitest';
import { allStops } from '../src/model.js';
import { loadNotes, MAX_NOTE_LENGTH, notesFileName, notesKey, notesToMarkdown, saveNotes, setNote } from '../src/notes.js';
import { progressKey } from '../src/progress.js';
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

describe('notes', () => {
  it('round-trips notes under a key of their own', () => {
    const storage = memoryStorage();
    saveNotes(tour, { 2: 'check the retry', 1: 'entry' }, storage);
    expect(notesKey(tour)).not.toBe(progressKey(tour));
    expect(loadNotes(tour, storage)).toEqual({ 1: 'entry', 2: 'check the retry' });
  });

  it('forgets everything when saving no notes', () => {
    const storage = memoryStorage();
    saveNotes(tour, { 1: 'x' }, storage);
    saveNotes(tour, {}, storage);
    expect(storage.data.size).toBe(0);
  });

  it('ignores malformed data, unknown stops, blank and non-text notes', () => {
    const key = notesKey(tour);
    expect(loadNotes(tour, memoryStorage({ [key]: 'not json' }))).toEqual({});
    expect(loadNotes(tour, memoryStorage({ [key]: '[1,2]' }))).toEqual({});
    expect(loadNotes(tour, memoryStorage({ [key]: 'null' }))).toEqual({});
    expect(loadNotes(tour, memoryStorage({ [key]: '{"1":"ok","2":"  ","3":7,"9999":"gone","x":"nan"}' }))).toEqual({ 1: 'ok' });
  });

  it('caps stored notes at the maximum length', () => {
    const key = notesKey(tour);
    const long = 'a'.repeat(MAX_NOTE_LENGTH + 10);
    expect(loadNotes(tour, memoryStorage({ [key]: JSON.stringify({ 1: long }) }))[1]).toHaveLength(MAX_NOTE_LENGTH);
    expect(setNote({}, 1, long)[1]).toHaveLength(MAX_NOTE_LENGTH);
  });

  it('sets, replaces and removes a note without changing the original', () => {
    const base = { 1: 'a' };
    expect(setNote(base, 2, 'b')).toEqual({ 1: 'a', 2: 'b' });
    expect(setNote(base, 1, 'c')).toEqual({ 1: 'c' });
    expect(setNote(base, 1, '   ')).toEqual({});
    expect(base).toEqual({ 1: 'a' });
  });

  it('survives storage that throws', () => {
    const broken = {
      getItem: () => { throw new Error('denied'); },
      setItem: () => { throw new Error('quota'); },
      removeItem: () => { throw new Error('denied'); },
    };
    expect(loadNotes(tour, broken)).toEqual({});
    expect(() => { saveNotes(tour, { 1: 'x' }, broken); saveNotes(tour, {}, broken); }).not.toThrow();
  });
});

describe('exporting notes', () => {
  it('writes the notes as Markdown in tour order, leaving out stops without a note', () => {
    const tour = fastapiBundle().tour;
    const stops = allStops(tour);
    const md = notesToMarkdown(tour, { 2: '  second thought  ', 1: 'first', 99: 'stale', 3: '   ' });
    expect(md).toBe(
      `# Notes on ${tour.repo}\n\n## 1. ${stops[0]?.name ?? ''}\n\n\`${stops[0]?.path ?? ''}:${String(stops[0]?.start_line)}\`\n\nfirst\n\n## 2. ${stops[1]?.name ?? ''}\n\n\`${stops[1]?.path ?? ''}:${String(stops[1]?.start_line)}\`\n\nsecond thought\n`,
    );
    expect(notesToMarkdown(tour, {})).toBe(`# Notes on ${tour.repo}\n`);
  });

  it('names the file after the repository without unsafe characters', () => {
    const tour = fastapiBundle().tour;
    expect(notesFileName({ ...tour, repo: 'my repo/v2' })).toBe('my-repo-v2-notes.md');
    expect(notesFileName({ ...tour, repo: '///' })).toBe('tour-notes.md');
  });
});
