import { useEffect, useRef, useState } from 'react';
import { filterChapters } from './filter.js';
import type { Chapter } from './model.js';
import { chapterProgress } from './progress.js';
import { stopHash } from './route.js';

export interface SidebarProps {
  chapters: readonly Chapter[];
  current: number;
  visited: ReadonlySet<number>;
}

export function Sidebar({ chapters, current, visited }: SidebarProps) {
  const [query, setQuery] = useState('');
  const input = useRef<HTMLInputElement>(null);
  const shown = filterChapters(chapters, query);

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
      {query.trim() !== '' && shown.length === 0 && <p role="status" className="no-match">No stop matches “{query.trim()}”.</p>}
      {shown.map((chapter) => {
        // Counts cover the whole chapter, not just the stops the filter leaves visible.
        const { read, total } = chapterProgress(chapters.find((c) => c.kind === chapter.kind) ?? chapter, visited);
        return (
        <section key={chapter.kind}>
          <h2>
            {chapter.title}{' '}
            <span className="chapter-progress" aria-label={`${String(read)} of ${String(total)} read in this chapter`}>
              {read}/{total}
            </span>
          </h2>
          <ol>
            {chapter.stops.map((stop) => (
              <li key={stop.number} className={visited.has(stop.number) && stop.number !== current ? 'visited' : undefined}>
                <a href={stopHash(stop.number)} aria-current={stop.number === current ? 'step' : undefined}>
                  {stop.number}. {stop.name}
                </a>
              </li>
            ))}
          </ol>
        </section>
        );
      })}
    </nav>
  );
}
