import { useCallback, useEffect, useMemo, useState } from 'react';
import { CodePane } from './CodePane.js';
import { CopyLink } from './CopyLink.js';
import type { ThemeName } from './highlight.js';
import { allStops, type Bundle } from './model.js';
import { Minimap } from './Minimap.js';
import { MAX_IMPORT_BYTES, downloadText, loadNotes, mergeNotes, nextNoted, notesFileName, notesToMarkdown, parseNotesMarkdown, previousNoted, saveNotes, setNote } from './notes.js';
import { loadVisited, nextUnread, previousUnread, resumeStop, saveVisited, toggleChapterRead, toggleRead } from './progress.js';
import { directionForKey, move, parseHash, resolveStop, stopHash, stopUrl } from './route.js';
import { Shortcuts, isHelpKey } from './Shortcuts.js';
import { Sidebar } from './Sidebar.js';
import { StopDetails } from './StopDetails.js';

function initialTheme(): ThemeName {
  try {
    const saved = window.localStorage.getItem('codetour-theme');
    if (saved === 'light' || saved === 'dark') return saved;
  } catch {
    // Storage can be unavailable (private mode); fall through to the system preference.
  }
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

export function App({ bundle }: { bundle: Bundle }) {
  const { tour, sources } = bundle;
  const stops = useMemo(() => allStops(tour), [tour]);
  const chapters = useMemo(() => tour.chapters.map((c) => c.stops.map((s) => s.number)), [tour]);
  const numbers = useMemo(() => stops.map((s) => s.number), [stops]);
  const [theme, setTheme] = useState<ThemeName>(initialTheme);
  const [help, setHelp] = useState(false);
  const [visited, setVisited] = useState<ReadonlySet<number>>(() => loadVisited(tour));
  // A link to a stop wins; without one, a tour read before reopens at its first unread stop.
  const [notes, setNotes] = useState(() => loadNotes(tour));
  const [importMessage, setImportMessage] = useState('');
  const [hash, setHash] = useState(() => {
    const linked = window.location.hash;
    if (parseHash(linked) !== undefined) return linked;
    const resume = resumeStop(numbers, visited);
    if (resume === undefined) return linked;
    window.history.replaceState(null, '', stopHash(resume));
    return stopHash(resume);
  });

  const current = resolveStop(numbers, hash);
  const stop = stops.find((s) => s.number === current);

  useEffect(() => {
    const onHash = (): void => {
      setHash(window.location.hash);
    };
    window.addEventListener('hashchange', onHash);
    return () => {
      window.removeEventListener('hashchange', onHash);
    };
  }, []);

  useEffect(() => {
    if (current !== undefined) setVisited((prev) => (prev.has(current) ? prev : new Set(prev).add(current)));
  }, [current]);

  useEffect(() => {
    saveVisited(tour, visited);
  }, [tour, visited]);

  useEffect(() => {
    saveNotes(tour, notes);
  }, [tour, notes]);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      window.localStorage.setItem('codetour-theme', theme);
    } catch {
      // Not persisting the theme is fine.
    }
  }, [theme]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent): void => {
      if (!isHelpKey(e)) return;
      e.preventDefault();
      setHelp((open) => !open);
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
    };
  }, []);

  const closeHelp = useCallback(() => {
    setHelp(false);
  }, []);

  const go = useCallback((next: number) => {
    window.location.hash = stopHash(next);
  }, []);

  useEffect(() => {
    if (current === undefined) return;
    const onKey = (e: KeyboardEvent): void => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const target = e.target;
      if (target instanceof HTMLElement && /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName)) return;
      if (e.key === 'm') {
        e.preventDefault();
        setVisited((prev) => toggleRead(prev, current));
        return;
      }
      if (e.key === 'u' || e.key === 'U') {
        const unread = (e.shiftKey ? previousUnread : nextUnread)(numbers, visited, current);
        if (unread === undefined) return;
        e.preventDefault();
        go(unread);
        return;
      }
      if (e.key === 'n' || e.key === 'N') {
        const noted = (e.shiftKey ? previousNoted : nextNoted)(numbers, notes, current);
        if (noted === undefined) return;
        e.preventDefault();
        go(noted);
        return;
      }
      const direction = directionForKey(e.key, e.shiftKey);
      if (!direction) return;
      e.preventDefault();
      go(move(chapters, current, direction));
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
    };
  }, [chapters, current, go, notes, numbers, visited]);

  const numberFor = useCallback((symbolId: string) => stops.find((s) => s.symbol_id === symbolId)?.number, [stops]);

  if (!stop || current === undefined) {
    return (
      <main>
        <h1>{tour.repo}</h1>
        <p role="status">This tour has no stops.</p>
      </main>
    );
  }

  const position = numbers.indexOf(current);
  const noted = new Set(Object.keys(notes).map(Number));
  return (
    <div className="layout">
      <header>
        <strong>{tour.repo}</strong>
        <span>
          Stop {position + 1} of {stops.length}
        </span>
        <span className="progress">
          {visited.size} of {stops.length} read
        </span>
        <button
          type="button"
          className="reset-progress"
          disabled={visited.size <= 1}
          onClick={() => {
            setVisited(new Set([current]));
          }}
        >
          Reset progress
        </button>
        <button
          type="button"
          className="toggle-read"
          onClick={() => {
            setVisited((prev) => toggleRead(prev, current));
          }}
        >
          {visited.has(current) ? 'Mark unread' : 'Mark read'}
        </button>
        <button
          type="button"
          className="export-notes"
          disabled={noted.size === 0}
          onClick={() => {
            downloadText(notesFileName(tour), notesToMarkdown(tour, notes));
          }}
        >
          Export notes
        </button>
        <label className="import-notes">
          Import notes
          <input
            type="file"
            accept=".md,text/markdown,text/plain"
            onChange={(event) => {
              const input = event.currentTarget;
              const file = input.files?.[0];
              input.value = '';
              if (file === undefined) return;
              if (file.size > MAX_IMPORT_BYTES) {
                setImportMessage(`${file.name} is too large to import.`);
                return;
              }
              file.text().then(
                (text) => {
                  const { notes: incoming, skipped } = parseNotesMarkdown(tour, text);
                  const count = Object.keys(incoming).length;
                  setNotes((prev) => mergeNotes(prev, incoming));
                  const left = skipped === 0 ? '' : `, ${String(skipped)} skipped (not from this tour)`;
                  setImportMessage(`Imported ${String(count)} note${count === 1 ? '' : 's'}${left}.`);
                },
                () => {
                  setImportMessage(`Could not read ${file.name}.`);
                },
              );
            }}
          />
        </label>
        <span className="import-status" role="status">
          {importMessage}
        </span>
        <CopyLink url={stopUrl(window.location.href, current)} />
        <button type="button" className="help-button" onClick={() => { setHelp(true); }} aria-label="Keyboard shortcuts">
          ?
        </button>
        <button type="button" onClick={() => { setTheme(theme === 'dark' ? 'light' : 'dark'); }} aria-label="Toggle theme">
          {theme === 'dark' ? 'Light theme' : 'Dark theme'}
        </button>
      </header>
      <aside>
        <Sidebar
          chapters={tour.chapters}
          current={current}
          visited={visited}
          noted={noted}
          onToggleChapter={(chapter) => {
            setVisited((prev) => toggleChapterRead(prev, chapter));
          }}
        />
        <Minimap tour={tour} current={current} visited={visited} />
      </aside>
      <main>
        <StopDetails
          stop={stop}
          numberFor={numberFor}
          note={notes[current] ?? ''}
          onNoteChange={(text) => {
            setNotes((prev) => setNote(prev, current, text));
          }}
        />
        <CodePane stop={stop} source={sources[stop.path]} theme={theme} />
        <div className="pager">
          <button type="button" disabled={position === 0} onClick={() => { go(move(chapters, current, 'prev')); }}>
            Previous
          </button>
          <button type="button" disabled={position === stops.length - 1} onClick={() => { go(move(chapters, current, 'next')); }}>
            Next
          </button>
        </div>
      </main>
      <Shortcuts open={help} onClose={closeHelp} />
    </div>
  );
}
