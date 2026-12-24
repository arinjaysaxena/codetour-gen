/** Deep links look like `#/stop/7`: the number is the stop's tour-wide `number`. */
export function parseHash(hash: string): number | undefined {
  const match = /^#\/stop\/(\d+)$/.exec(hash);
  if (!match?.[1]) return undefined;
  const n = Number(match[1]);
  return n >= 1 ? n : undefined;
}

export function stopHash(number: number): string {
  return `#/stop/${number}`;
}

/** Resolve the stop to show: the linked one if it exists, otherwise the first. */
export function resolveStop(numbers: readonly number[], hash: string): number | undefined {
  const wanted = parseHash(hash);
  if (wanted !== undefined && numbers.includes(wanted)) return wanted;
  return numbers[0];
}

export type Direction = 'next' | 'prev' | 'first' | 'last' | 'next-chapter' | 'prev-chapter';

/** Keys that move through the tour; anything else returns undefined so the browser keeps its default. */
export function directionForKey(key: string, shift = false): Direction | undefined {
  switch (key) {
    case 'ArrowRight':
    case 'j':
    case 'l':
      return shift ? 'next-chapter' : 'next';
    case 'ArrowLeft':
    case 'k':
    case 'h':
      return shift ? 'prev-chapter' : 'prev';
    case 'Home':
      return 'first';
    case 'End':
      return 'last';
    case ']':
      return 'next-chapter';
    case '[':
      return 'prev-chapter';
    default:
      return undefined;
  }
}

/**
 * The stop number reached by moving; chapters are given as lists of stop numbers. Moving past either
 * end stays put rather than wrapping, so a long press of "next" does not jump back to the start.
 */
export function move(chapters: readonly (readonly number[])[], current: number, direction: Direction): number {
  const flat = chapters.flat();
  const i = flat.indexOf(current);
  if (i < 0) return flat[0] ?? current;
  const chapterIndex = chapters.findIndex((c) => c.includes(current));
  switch (direction) {
    case 'next':
      return flat[Math.min(i + 1, flat.length - 1)] ?? current;
    case 'prev':
      return flat[Math.max(i - 1, 0)] ?? current;
    case 'first':
      return flat[0] ?? current;
    case 'last':
      return flat[flat.length - 1] ?? current;
    case 'next-chapter':
      return chapters[chapterIndex + 1]?.[0] ?? current;
    case 'prev-chapter': {
      const start = chapters[chapterIndex]?.[0];
      // From the middle of a chapter the first press goes to its start, as in a media player.
      if (start !== undefined && start !== current) return start;
      return chapters[chapterIndex - 1]?.[0] ?? current;
    }
  }
}

/** A shareable address for a stop: the current page with its hash replaced by the stop's deep link. */
export function stopUrl(href: string, number: number): string {
  const hashAt = href.indexOf('#');
  return (hashAt < 0 ? href : href.slice(0, hashAt)) + stopHash(number);
}
