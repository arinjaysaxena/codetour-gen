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
