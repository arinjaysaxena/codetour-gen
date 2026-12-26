import type { Neighbor, Stop } from './model.js';
import { MAX_NOTE_LENGTH } from './notes.js';

export interface StopDetailsProps {
  stop: Stop;
  numberFor: (symbolId: string) => number | undefined;
  /** The reader's note for this stop, empty when there is none. */
  note: string;
  onNoteChange: (text: string) => void;
}

export function StopDetails({ stop, numberFor, note, onNoteChange }: StopDetailsProps) {
  const narration = stop.narration;
  return (
    <article aria-label="Narration">
      <h1>{stop.name}</h1>
      <p className="role">
        {stop.kind} · {stop.role}
      </p>
      {narration ? (
        <>
          <p>{narration.summary}</p>
          {narration.watch_out.length > 0 && (
            <>
              <h3>Watch out for</h3>
              <ul>
                {narration.watch_out.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            </>
          )}
        </>
      ) : (
        <p>No narration for this stop.</p>
      )}
      <Neighbors title="Called from" total={stop.n_callers} items={stop.callers} numberFor={numberFor} />
      <Neighbors title="Goes deeper into" total={stop.n_callees} items={stop.callees} numberFor={numberFor} />
      <h3>Your notes</h3>
      <textarea
        className="note"
        aria-label={`Your notes on ${stop.name}`}
        placeholder="Private to this browser; saved as you type"
        maxLength={MAX_NOTE_LENGTH}
        rows={3}
        value={note}
        onChange={(e) => {
          onNoteChange(e.target.value);
        }}
      />
    </article>
  );
}

function Neighbors({ title, total, items, numberFor }: { title: string; total: number; items: readonly Neighbor[]; numberFor: (id: string) => number | undefined }) {
  if (items.length === 0) return null;
  return (
    <>
      <h3>{title}</h3>
      <ul>
        {items.map((n) => {
          const target = numberFor(n.id);
          return (
            <li key={n.id}>
              {target === undefined ? <span>{n.name}</span> : <a href={`#/stop/${target}`}>{n.name}</a>}{' '}
              <small>
                {n.path}:{n.line}
              </small>
            </li>
          );
        })}
        {total > items.length && <li>and {total - items.length} more</li>}
      </ul>
    </>
  );
}
