import type { Chapter, Stop } from './model.js';

/** The text of a stop that a filter query is matched against. */
function haystack(stop: Stop): string {
  const entry = stop.entry ? ` ${stop.entry.framework} ${stop.entry.label}` : '';
  const narration = stop.narration ? ` ${stop.narration.summary} ${stop.narration.watch_out.join(' ')}` : '';
  return `${String(stop.number)} ${stop.name} ${stop.kind} ${stop.path}${entry}${narration}`.toLowerCase();
}

/**
 * Keep the stops that match every whitespace-separated word of the query (case-insensitive, in the
 * stop's number, name, kind, file path, entry point or narration). Chapters left with no stop are dropped; an
 * empty query keeps the tour as it is.
 */
export function filterChapters(chapters: readonly Chapter[], query: string): readonly Chapter[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return chapters;
  return chapters
    .map((chapter) => ({ ...chapter, stops: chapter.stops.filter((stop) => words.every((w) => haystack(stop).includes(w))) }))
    .filter((chapter) => chapter.stops.length > 0);
}

/**
 * Keep only the stops not yet read, plus `keep` (the stop being read, which counts as read the moment it is opened
 * but must not vanish from under the reader). Chapters left with no stop are dropped.
 */
export function unreadChapters(chapters: readonly Chapter[], visited: ReadonlySet<number>, keep?: number): readonly Chapter[] {
  return chapters
    .map((chapter) => ({ ...chapter, stops: chapter.stops.filter((stop) => stop.number === keep || !visited.has(stop.number)) }))
    .filter((chapter) => chapter.stops.length > 0);
}

/** Keep only the stops the reader has written a note on. Chapters left with no stop are dropped. */
export function notedChapters(chapters: readonly Chapter[], noted: ReadonlySet<number>): readonly Chapter[] {
  return chapters
    .map((chapter) => ({ ...chapter, stops: chapter.stops.filter((stop) => noted.has(stop.number)) }))
    .filter((chapter) => chapter.stops.length > 0);
}
