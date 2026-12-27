import { describe, expect, it } from 'vitest';
import { allStops } from '../src/model.js';
import { loadNotes, MAX_NOTE_LENGTH, mergeNotes, nextNoted, notesFileName, notesKey, notesToMarkdown, parseNotesMarkdown, previousNoted, saveNotes, setNote } from '../src/notes.js';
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

  it('reads an exported file back, with CRLF line endings too', () => {
    const notes = { 1: 'first\n\nwith a paragraph', 2: 'second' };
    expect(parseNotesMarkdown(tour, notesToMarkdown(tour, notes))).toEqual({ notes, skipped: 0 });
    expect(parseNotesMarkdown(tour, notesToMarkdown(tour, notes).replace(/\n/g, '\r\n')).notes).toEqual(notes);
  });

  it('skips sections that name another stop, and files that are not notes', () => {
    const [a, b] = allStops(tour);
    const md = [
      '# Notes on x',
      `## ${String(a?.number)}. ${a?.name ?? ''}\n\n\`${a?.path ?? ''}:${String(a?.start_line)}\`\n\nkept`,
      `## ${String(b?.number)}. Renamed\n\n\`${b?.path ?? ''}:${String(b?.start_line)}\`\n\nwrong name`,
      '## 9999. Gone\n\n`nowhere.py:1`\n\nstale',
      `## ${String(b?.number)}. ${b?.name ?? ''}\n\n\`${b?.path ?? ''}:${String(b?.start_line)}\`\n\n   \n`,
    ].join('\n\n');
    expect(parseNotesMarkdown(tour, md)).toEqual({ notes: { [a?.number ?? 0]: 'kept' }, skipped: 3 });
    expect(parseNotesMarkdown(tour, 'just some prose')).toEqual({ notes: {}, skipped: 0 });
    expect(parseNotesMarkdown(tour, '')).toEqual({ notes: {}, skipped: 0 });
  });

  it('merges imported notes without losing or duplicating what is there', () => {
    const existing = { 1: 'mine' };
    expect(mergeNotes(existing, { 2: 'new' })).toEqual({ 1: 'mine', 2: 'new' });
    expect(mergeNotes(existing, { 1: 'theirs' })).toEqual({ 1: 'mine\n\n---\n\ntheirs' });
    expect(mergeNotes({ 1: 'mine\n\n---\n\ntheirs' }, { 1: 'theirs' })).toEqual({ 1: 'mine\n\n---\n\ntheirs' });
    expect(mergeNotes(existing, { 1: 'mine' })).toEqual(existing);
    expect(existing).toEqual({ 1: 'mine' });
    expect(mergeNotes({ 1: 'x'.repeat(MAX_NOTE_LENGTH) }, { 1: 'y' })[1]).toHaveLength(MAX_NOTE_LENGTH);
  });
});

describe('jumping between noted stops', () => {
  const numbers = [1, 2, 3, 4, 5];
  const notes = { 2: 'a', 4: 'b', 5: '   ' };

  it('moves forward to the next noted stop and wraps around', () => {
    expect(nextNoted(numbers, notes, 1)).toBe(2);
    expect(nextNoted(numbers, notes, 2)).toBe(4);
    expect(nextNoted(numbers, notes, 4)).toBe(2);
  });

  it('moves backward and wraps around', () => {
    expect(previousNoted(numbers, notes, 4)).toBe(2);
    expect(previousNoted(numbers, notes, 2)).toBe(4);
    expect(previousNoted(numbers, notes, 1)).toBe(4);
  });

  it('does nothing without another noted stop; blank notes do not count', () => {
    expect(nextNoted(numbers, {}, 1)).toBeUndefined();
    expect(nextNoted(numbers, { 2: 'a' }, 2)).toBeUndefined();
    expect(previousNoted(numbers, { 2: 'a' }, 2)).toBeUndefined();
    expect(nextNoted(numbers, { 5: ' ' }, 1)).toBeUndefined();
  });
});
