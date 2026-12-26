import { useEffect, useRef, useState } from 'react';
import { filterChapters, unreadChapters } from './filter.js';
import type { Chapter } from './model.js';
import { chapterProgress } from './progress.js';
import { stopHash } from './route.js';

export interface SidebarProps {
  chapters: readonly Chapter[];
  current: number;
  visited: ReadonlySet<number>;
  /** Stop numbers the reader has written a note on. */
  noted: ReadonlySet<number>;
  /** Called with a chapter whose stops should all be marked read (or all unread, when it is fully read). */
  onToggleChapter: (chapter: Chapter) => void;
}

export function Sidebar({ chapters, current, visited, noted, onToggleChapter }: SidebarProps) {
  const [query, setQuery] = useState('');
  const input = useRef<HTMLInputElement>(null);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const matching = filterChapters(chapters, query);
  const shown = unreadOnly ? unreadChapters(matching, visited, current) : matching;

  useEffect(() => {
    const onKey = (e: KeyboardEvent): void => {
      if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey) return;
      const target = e.target;
      if (target instanceof HTMLElement && /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName)) return;
      e.preventDefault();
      input.current?.focus();
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
    };
  }, []);

  return (
    <nav aria-label="Tour chapters">
      <input
        ref={input}
        type="search"
        className="filter"
        aria-label="Filter stops"
        placeholder="Filter stops (press /)"
        value={query}
        onChange={(e) => {
          setQuery(e.target.value);
        }}
        onKeyDown={(e) => {
          if (e.key !== 'Escape') return;
          setQuery('');
          e.currentTarget.blur();
        }}
      />
      <label className="unread-only">
        <input
          type="checkbox"
          checked={unreadOnly}
          onChange={(e) => {
            setUnreadOnly(e.target.checked);
          }}
        />{' '}
        Unread only
      </label>
      {(query.trim() !== '' || unreadOnly) && shown.length === 0 && <p role="status" className="no-match">{query.trim() === '' ? 'Every stop has been read.' : `No stop matches “${query.trim()}”.`}</p>}
      {shown.map((chapter) => {
        // Counts cover the whole chapter, not just the stops the filter leaves visible.
        const whole = chapters.find((c) => c.kind === chapter.kind) ?? chapter;
        const { read, total } = chapterProgress(whole, visited);
        const done = read === total;
        return (
        <section key={chapter.kind}>
          <h2>
            {chapter.title}{' '}
            <span className="chapter-progress" aria-label={`${String(read)} of ${String(total)} read in this chapter`}>
              {read}/{total}
            </span>
            <button
              type="button"
              className="chapter-toggle"
              aria-label={`${done ? 'Mark unread' : 'Mark read'}: ${chapter.title}`}
              onClick={() => {
                onToggleChapter(whole);
              }}
            >
              {done ? '↺' : '✓'}
            </button>
          </h2>
          <ol>
            {chapter.stops.map((stop) => (
              <li key={stop.number} className={visited.has(stop.number) && stop.number !== current ? 'visited' : undefined}>
                <a href={stopHash(stop.number)} aria-current={stop.number === current ? 'step' : undefined}>
                  {stop.number}. {stop.name}
                </a>
                {noted.has(stop.number) && (
                  <span className="noted" role="img" aria-label="Has a note">
                    ✎
                  </span>
                )}
              </li>
            ))}
          </ol>
        </section>
        );
      })}
    </nav>
  );
}
