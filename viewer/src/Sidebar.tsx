import type { Chapter } from './model.js';
import { stopHash } from './route.js';

export interface SidebarProps {
  chapters: readonly Chapter[];
  current: number;
  visited: ReadonlySet<number>;
}

export function Sidebar({ chapters, current, visited }: SidebarProps) {
  return (
    <nav aria-label="Tour chapters">
      {chapters.map((chapter) => (
        <section key={chapter.kind}>
          <h2>{chapter.title}</h2>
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
      ))}
    </nav>
  );
}
