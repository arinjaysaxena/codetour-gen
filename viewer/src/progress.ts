import type { Chapter, Tour } from './model.js';
import { allStops } from './model.js';

/** A short stable hash (FNV-1a, 32 bit) of the stops a tour visits, so a rebuilt tour with different stops starts fresh. */
export function fingerprint(tour: Tour): string {
  let h = 0x811c9dc5;
  for (const ch of allStops(tour).map((s) => s.symbol_id).join('\n')) {
    h ^= ch.codePointAt(0) ?? 0;
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h.toString(16).padStart(8, '0');
}

/** The storage key under which the stops a reader has seen in this tour are remembered. */
export function progressKey(tour: Tour): string {
  return `codetour-progress:${tour.repo}:${fingerprint(tour)}`;
}

/**
 * The stop numbers remembered for this tour. Unreadable, malformed or stale data (numbers the tour does not have)
 * yields what is valid, never an error: remembering progress must not break the viewer.
 */
export function loadVisited(tour: Tour, storage: Pick<Storage, 'getItem'> | undefined = safeStorage()): ReadonlySet<number> {
  const valid = new Set(allStops(tour).map((s) => s.number));
  try {
    const raw = storage?.getItem(progressKey(tour));
    if (!raw) return new Set();
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return new Set();
    return new Set(parsed.filter((n): n is number => typeof n === 'number' && valid.has(n)));
  } catch {
    return new Set();
  }
}

/** Remember the stops seen so far; an empty set forgets them. Storage failures (private mode, quota) are ignored. */
export function saveVisited(tour: Tour, visited: ReadonlySet<number>, storage: Pick<Storage, 'setItem' | 'removeItem'> | undefined = safeStorage()): void {
  try {
    if (visited.size === 0) storage?.removeItem(progressKey(tour));
    else storage?.setItem(progressKey(tour), JSON.stringify([...visited].sort((a, b) => a - b)));
  } catch {
    // Not persisting progress is fine.
  }
}

/**
 * The next stop, in tour order, that has not been read: the first one after `current`, wrapping to the start of
 * the tour. `undefined` when every stop has been read, so the key does nothing rather than jump somewhere read.
 */
export function nextUnread(numbers: readonly number[], visited: ReadonlySet<number>, current: number): number | undefined {
  const from = numbers.indexOf(current) + 1;
  const ordered = [...numbers.slice(from), ...numbers.slice(0, from)];
  return ordered.find((n) => n !== current && !visited.has(n));
}

/**
 * The nearest unread stop before the current one, in tour order, wrapping to the end of the tour: the backwards
 * counterpart of `nextUnread`. `undefined` when every stop has been read.
 */
export function previousUnread(numbers: readonly number[], visited: ReadonlySet<number>, current: number): number | undefined {
  const at = numbers.indexOf(current);
  const ordered = [...numbers.slice(0, Math.max(at, 0)).reverse(), ...numbers.slice(at + 1).reverse()];
  return ordered.find((n) => n !== current && !visited.has(n));
}

/**
 * Where to reopen a tour that has been read before: the first unread stop in tour order. `undefined` for a tour
 * that was never read or has been read through, which then opens at its first stop as usual.
 */
export function resumeStop(numbers: readonly number[], visited: ReadonlySet<number>): number | undefined {
  if (!numbers.some((n) => visited.has(n))) return undefined;
  return numbers.find((n) => !visited.has(n));
}

/** The read set with `stop` flipped: read becomes unread (so `u` and reopening return to it) and unread becomes read. */
export function toggleRead(visited: ReadonlySet<number>, stop: number): ReadonlySet<number> {
  const next = new Set(visited);
  if (!next.delete(stop)) next.add(stop);
  return next;
}

/**
 * The read set with every stop of `chapter` marked read, or, when the chapter is already fully read, every one of
 * them marked unread. The set it is given is not changed.
 */
export function toggleChapterRead(visited: ReadonlySet<number>, chapter: Pick<Chapter, 'stops'>): ReadonlySet<number> {
  const { read, total } = chapterProgress(chapter, visited);
  const next = new Set(visited);
  for (const s of chapter.stops) {
    if (read === total) next.delete(s.number);
    else next.add(s.number);
  }
  return next;
}

/** How many of a chapter's stops have been read, and how many it has. */
export function chapterProgress(chapter: Pick<Chapter, 'stops'>, visited: ReadonlySet<number>): { read: number; total: number } {
  return { read: chapter.stops.filter((s) => visited.has(s.number)).length, total: chapter.stops.length };
}

function safeStorage(): Storage | undefined {
  try {
    return window.localStorage;
  } catch {
    return undefined;
  }
}
