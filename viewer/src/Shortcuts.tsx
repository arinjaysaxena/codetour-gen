import { useEffect, useRef } from 'react';

/** The viewer's keyboard shortcuts, grouped as the help dialog lists them. */
export const SHORTCUTS: readonly { keys: readonly string[]; action: string }[] = [
  { keys: ['→', 'j', 'l'], action: 'Next stop' },
  { keys: ['←', 'k', 'h'], action: 'Previous stop' },
  { keys: [']', 'Shift →'], action: 'Next chapter' },
  { keys: ['[', 'Shift ←'], action: 'Start of the chapter, then the previous chapter' },
  { keys: ['Home', 'End'], action: 'First or last stop' },
  { keys: ['u'], action: 'Next unread stop' },
  { keys: ['Shift U'], action: 'Previous unread stop' },
  { keys: ['m'], action: 'Mark this stop unread, or read again' },
  { keys: ['n'], action: 'Next stop with a note' },
  { keys: ['Shift N'], action: 'Previous stop with a note' },
  { keys: ['/'], action: 'Filter stops' },
  { keys: ['c'], action: 'Copy the link to this stop' },
  { keys: ['?'], action: 'Show or hide this help' },
];

/** True for the key press that toggles the help dialog (not while typing in a field). */
export function isHelpKey(e: Pick<KeyboardEvent, 'key' | 'ctrlKey' | 'metaKey' | 'altKey' | 'target'>): boolean {
  if (e.key !== '?' || e.ctrlKey || e.metaKey || e.altKey) return false;
  const target = e.target;
  return !(target instanceof HTMLElement && /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));
}

export function Shortcuts({ open, onClose }: { open: boolean; onClose: () => void }) {
  const close = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    close.current?.focus();
    const onKey = (e: KeyboardEvent): void => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
    };
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div className="backdrop" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label="Keyboard shortcuts" className="dialog" onClick={(e) => { e.stopPropagation(); }}>
        <h2>Keyboard shortcuts</h2>
        <dl>
          {SHORTCUTS.map((s) => (
            <div key={s.action}>
              <dt>
                {s.keys.map((k) => (
                  <kbd key={k}>{k}</kbd>
                ))}
              </dt>
              <dd>{s.action}</dd>
            </div>
          ))}
        </dl>
        <button ref={close} type="button" onClick={onClose}>
          Close
        </button>
      </div>
    </div>
  );
}
