import { useEffect, useState } from 'react';
import { highlightLines, escapeHtml, type HighlightedLine, type ThemeName } from './highlight.js';
import type { Stop } from './model.js';

export interface CodePaneProps {
  stop: Stop;
  /** Full text of the stop's file, or undefined if it was not bundled. */
  source: string | undefined;
  theme: ThemeName;
}

function inSpans(line: number, spans: Stop['shown']): boolean {
  return spans.some((s) => line >= s.start && line <= s.end);
}

export function CodePane({ stop, source, theme }: CodePaneProps) {
  const [lines, setLines] = useState<HighlightedLine[] | undefined>(undefined);

  useEffect(() => {
    if (source === undefined) return;
    let cancelled = false;
    void highlightLines(source, stop.path, theme).then((result) => {
      if (!cancelled) setLines(result);
    });
    return () => {
      cancelled = true;
    };
  }, [source, stop.path, theme]);

  if (source === undefined) {
    return (
      <section aria-label="Code">
        <h2>{stop.path}</h2>
        <p role="status">The source for this file was not included in the tour.</p>
        <pre>{stop.signature}</pre>
      </section>
    );
  }

  const plain = source.split(/\r?\n/).map((text, i) => ({ number: i + 1, html: escapeHtml(text) }));
  const visible = (lines ?? plain).filter((l) => inSpans(l.number, stop.shown));
  let previous = 0;
  return (
    <section aria-label="Code">
      <h2>
        {stop.path}:{stop.start_line}-{stop.end_line}
      </h2>
      <div className="code" role="region" aria-label={`Code for ${stop.name}`}>
        {visible.map((l) => {
          const gap = previous !== 0 && l.number !== previous + 1;
          previous = l.number;
          const highlighted = l.number >= stop.start_line && l.number <= stop.end_line;
          return (
            <div key={l.number}>
              {gap && <div className="gap" aria-hidden="true">⋯</div>}
              <div className={highlighted ? 'line hl' : 'line'} data-line={l.number}>
                <span className="ln">{l.number}</span>
                <code dangerouslySetInnerHTML={{ __html: l.html || ' ' }} />
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
