import type { Tour } from './model.js';
import { allStops } from './model.js';
import { fingerprint } from './progress.js';

/** Notes a reader keeps per stop number. A stop without a note has no entry. */
export type Notes = Readonly<Record<number, string>>;

/** The most a note may hold, so one runaway paste cannot fill the browser's storage quota. */
export const MAX_NOTE_LENGTH = 5000;

/** The storage key under which this tour's notes are remembered; a rebuilt tour with other stops starts fresh. */
export function notesKey(tour: Tour): string {
  return `codetour-notes:${tour.repo}:${fingerprint(tour)}`;
}

/**
 * The notes remembered for this tour. Unreadable, malformed or stale data (stops the tour does not have, non-text or
 * blank notes) yields what is valid, never an error: remembering notes must not break the viewer.
 */
export function loadNotes(tour: Tour, storage: Pick<Storage, 'getItem'> | undefined = safeStorage()): Notes {
  const valid = new Set(allStops(tour).map((s) => s.number));
  try {
    const raw = storage?.getItem(notesKey(tour));
    if (!raw) return {};
    const parsed: unknown = JSON.parse(raw);
    if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) return {};
    const notes: Record<number, string> = {};
    for (const [key, value] of Object.entries(parsed)) {
      const stop = Number(key);
      if (valid.has(stop) && typeof value === 'string' && value.trim() !== '') notes[stop] = value.slice(0, MAX_NOTE_LENGTH);
    }
    return notes;
  } catch {
    return {};
  }
}

/** Remember the notes; no notes at all forgets them. Storage failures (private mode, quota) are ignored. */
export function saveNotes(tour: Tour, notes: Notes, storage: Pick<Storage, 'setItem' | 'removeItem'> | undefined = safeStorage()): void {
  try {
    if (Object.keys(notes).length === 0) storage?.removeItem(notesKey(tour));
    else storage?.setItem(notesKey(tour), JSON.stringify(notes));
  } catch {
    // Not persisting notes is fine.
  }
}

/** The notes with the note for `stop` replaced; a blank text removes it. The notes it is given are not changed. */
export function setNote(notes: Notes, stop: number, text: string): Notes {
  const kept = Object.entries(notes).filter(([key]) => Number(key) !== stop);
  const next: Record<number, string> = Object.fromEntries(kept);
  if (text.trim() !== '') next[stop] = text.slice(0, MAX_NOTE_LENGTH);
  return next;
}

function safeStorage(): Storage | undefined {
  try {
    return window.localStorage;
  } catch {
    return undefined;
  }
}

/**
 * The reader's notes as one Markdown document, in tour order: a heading per stop (number, name, `path:line`) followed
 * by the note. Stops without a note are left out; no notes at all yields only the title.
 */
export function notesToMarkdown(tour: Tour, notes: Notes): string {
  const sections = allStops(tour)
    .filter((s) => (notes[s.number] ?? '').trim() !== '')
    .map((s) => `## ${String(s.number)}. ${s.name}\n\n\`${s.path}:${String(s.start_line)}\`\n\n${(notes[s.number] ?? '').trim()}\n`);
  return [`# Notes on ${tour.repo}\n`, ...sections].join('\n');
}

/** A file name for the exported notes, safe on every platform: `<repo>-notes.md` with unsafe characters replaced. */
export function notesFileName(tour: Tour): string {
  const base = tour.repo.replace(/[^A-Za-z0-9._-]+/g, '-').replace(/^-+|-+$/g, '');
  return `${base === '' ? 'tour' : base}-notes.md`;
}

/** Offer `text` to the browser as a file download. */
export function downloadText(fileName: string, text: string): void {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/markdown;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

/** The most an imported notes file may hold; a larger file is refused rather than read into memory. */
export const MAX_IMPORT_BYTES = 1_000_000;

/** One section of an exported notes file: `## N. name`, the `path:line` line, then the note. */
const SECTION = /^## (\d+)\. (.*)\n\n`([^`\n]+):(\d+)`\n\n/gm;

/** What reading a notes file found: the notes that belong to this tour, and how many sections did not. */
export interface ParsedNotes {
  readonly notes: Notes;
  readonly skipped: number;
}

/**
 * Read a file written by `notesToMarkdown` back into notes. A section is kept only when this tour has a stop with the
 * same number, name, path and start line, so notes exported from another tour or an older build of this one never land
 * on the wrong stop; each section that is not kept is counted in `skipped`. Anything that is not a notes file yields
 * no notes.
 */
export function parseNotesMarkdown(tour: Tour, markdown: string): ParsedNotes {
  const text = markdown.replace(/\r\n?/g, '\n');
  const stops = new Map(allStops(tour).map((s) => [s.number, s]));
  const headings = [...text.matchAll(SECTION)];
  const notes: Record<number, string> = {};
  let skipped = 0;
  headings.forEach((heading, index) => {
    const [whole, number, name, path, line] = heading;
    const body = text.slice(heading.index + whole.length, headings[index + 1]?.index ?? text.length).trim();
    const stop = stops.get(Number(number));
    const matches = stop !== undefined && stop.name === name && stop.path === path && stop.start_line === Number(line);
    if (matches && body !== '') notes[stop.number] = body.slice(0, MAX_NOTE_LENGTH);
    else skipped += 1;
  });
  return { notes, skipped };
}

/**
 * The notes with `incoming` added. A stop that already has a note keeps it; when the imported note says something
 * else, it is appended after a rule, and an imported note the stop already contains is not added twice, so importing
 * the same file again changes nothing. The notes it is given are not changed.
 */
export function mergeNotes(existing: Notes, incoming: Notes): Notes {
  const merged: Record<number, string> = { ...existing };
  for (const [key, text] of Object.entries(incoming)) {
    const stop = Number(key);
    const current = merged[stop]?.trim() ?? '';
    if (current === '') merged[stop] = text;
    else if (!current.includes(text.trim())) merged[stop] = `${current}\n\n---\n\n${text}`.slice(0, MAX_NOTE_LENGTH);
  }
  return merged;
}

/**
 * The next stop with a note, in tour order, wrapping to the start: the first one after `current`. A note on the
 * current stop alone does not count, so the key moves somewhere else or does nothing (`undefined`).
 */
export function nextNoted(numbers: readonly number[], notes: Notes, current: number): number | undefined {
  const from = numbers.indexOf(current) + 1;
  const ordered = [...numbers.slice(from), ...numbers.slice(0, from)];
  return ordered.find((n) => n !== current && hasNote(notes, n));
}

/** The nearest stop with a note before the current one, wrapping to the end of the tour: the backwards `nextNoted`. */
export function previousNoted(numbers: readonly number[], notes: Notes, current: number): number | undefined {
  const at = numbers.indexOf(current);
  const ordered = [...numbers.slice(0, Math.max(at, 0)).reverse(), ...numbers.slice(at + 1).reverse()];
  return ordered.find((n) => n !== current && hasNote(notes, n));
}

function hasNote(notes: Notes, stop: number): boolean {
  return (notes[stop] ?? '').trim() !== '';
}
