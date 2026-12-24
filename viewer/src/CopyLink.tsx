import { useEffect, useState } from 'react';

type State = 'idle' | 'copied' | 'failed';

/** Write text to the clipboard; false when the page may not (insecure context, permission denied). */
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

/** Copies the address of the current stop and says whether it worked. */
export function CopyLink({ url }: { url: string }) {
  const [state, setState] = useState<State>('idle');

  // The message belongs to the stop it was shown for.
  useEffect(() => {
    setState('idle');
  }, [url]);

  useEffect(() => {
    if (state === 'idle') return;
    const timer = window.setTimeout(() => {
      setState('idle');
    }, 2500);
    return () => {
      window.clearTimeout(timer);
    };
  }, [state]);

  const copy = (): void => {
    void copyText(url).then((ok) => {
      setState(ok ? 'copied' : 'failed');
    });
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent): void => {
      if (e.key !== 'c' || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
      const target = e.target;
      if (target instanceof HTMLElement && /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName)) return;
      e.preventDefault();
      copy();
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
    };
  });

  return (
    <>
      <button type="button" className="copy-link" onClick={copy}>
        Copy link
      </button>
      <span role="status" className="copy-status">
        {state === 'copied' ? 'Link copied' : state === 'failed' ? 'Could not copy; the address bar has the link' : ''}
      </span>
    </>
  );
}
