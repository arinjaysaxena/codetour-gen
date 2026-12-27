import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../src/App.js';
import { allStops } from '../src/model.js';
import { notesKey } from '../src/notes.js';
import { progressKey } from '../src/progress.js';
import { fastapiBundle } from './fixture.js';

beforeEach(() => {
  window.location.hash = '';
  window.localStorage.clear();
  window.matchMedia = ((query: string) => ({ matches: false, media: query, addEventListener: () => undefined, removeEventListener: () => undefined })) as unknown as typeof window.matchMedia;
});
afterEach(cleanup);

function setHash(hash: string): void {
  act(() => {
    window.location.hash = hash;
    window.dispatchEvent(new HashChangeEvent('hashchange'));
  });
}

describe('App', () => {
  it('opens on the first stop and shows narration and the stop counter', async () => {
    const bundle = fastapiBundle();
    render(<App bundle={bundle} />);
    expect(screen.getByText(`Stop 1 of ${String(bundle.tour.stats.stops)}`)).toBeTruthy();
    const first = bundle.tour.chapters[0]?.stops[0];
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe(first?.name);
    expect(await screen.findByLabelText(/^Code for/)).toBeTruthy();
  });

  it('follows deep links and falls back for unknown ones', () => {
    render(<App bundle={fastapiBundle()} />);
    setHash('#/stop/3');
    expect(screen.getByText(/^Stop 3 of/)).toBeTruthy();
    setHash('#/stop/999');
    expect(screen.getByText(/^Stop 1 of/)).toBeTruthy();
  });

  it('moves with the keyboard but not while typing', () => {
    render(<App bundle={fastapiBundle()} />);
    fireEvent.keyDown(window, { key: 'ArrowRight' });
    expect(window.location.hash).toBe('#/stop/2');
    setHash('#/stop/2');
    fireEvent.keyDown(window, { key: 'k' });
    expect(window.location.hash).toBe('#/stop/1');
    const input = document.createElement('input');
    document.body.append(input);
    fireEvent.keyDown(input, { key: 'j' });
    expect(window.location.hash).toBe('#/stop/1');
    input.remove();
  });

  it('jumps to the next unread stop with u, not while typing, and stays put once all are read', () => {
    const bundle = fastapiBundle();
    const total = bundle.tour.stats.stops;
    render(<App bundle={bundle} />);
    setHash('#/stop/3');
    // Stops 1 and 3 are read; "u" searches forward from stop 3.
    fireEvent.keyDown(window, { key: 'u' });
    expect(window.location.hash).toBe('#/stop/4');
    setHash(`#/stop/${String(total)}`);
    // From the last stop it wraps to the first unread one, stop 2.
    fireEvent.keyDown(window, { key: 'u' });
    expect(window.location.hash).toBe('#/stop/2');
    const input = document.createElement('input');
    document.body.append(input);
    fireEvent.keyDown(input, { key: 'u' });
    expect(window.location.hash).toBe('#/stop/2');
    input.remove();
    for (let n = 1; n <= total; n++) setHash(`#/stop/${String(n)}`);
    fireEvent.keyDown(window, { key: 'u' });
    expect(window.location.hash).toBe(`#/stop/${String(total)}`);
  });

  it('jumps back to the previous unread stop with Shift+U, wrapping to the end', () => {
    const bundle = fastapiBundle();
    const total = bundle.tour.stats.stops;
    render(<App bundle={bundle} />);
    setHash('#/stop/1');
    // Only stop 1 is read, so going back from it wraps to the last stop.
    fireEvent.keyDown(window, { key: 'U', shiftKey: true });
    expect(window.location.hash).toBe(`#/stop/${String(total)}`);
    setHash('#/stop/4');
    fireEvent.keyDown(window, { key: 'U', shiftKey: true });
    expect(window.location.hash).toBe('#/stop/3');
  });

  it('marks the current stop in the sidebar and disables Previous on the first stop', () => {
    render(<App bundle={fastapiBundle()} />);
    expect(screen.getAllByRole('link', { current: 'step' })).toHaveLength(1);
    expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Previous' }).disabled).toBe(true);
  });

  it('toggles the theme and remembers it', () => {
    render(<App bundle={fastapiBundle()} />);
    fireEvent.click(screen.getByRole('button', { name: 'Toggle theme' }));
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(window.localStorage.getItem('codetour-theme')).toBe('dark');
  });

  it('says so when a stop has no bundled source', () => {
    const bundle = fastapiBundle();
    render(<App bundle={{ ...bundle, sources: {} }} />);
    expect(screen.getByText(/source for this file was not included/)).toBeTruthy();
  });

  it('filters the sidebar, reports no match, and clears with Escape', () => {
    const bundle = fastapiBundle();
    render(<App bundle={bundle} />);
    const box = screen.getByLabelText('Filter stops');
    const last = bundle.tour.chapters.flatMap((c) => c.stops).at(-1);
    if (!last) throw new Error('fixture has no stops');
    fireEvent.change(box, { target: { value: last.name } });
    const nav = screen.getByRole('navigation', { name: 'Tour chapters' });
    expect(nav.textContent).toContain(last.name);
    fireEvent.change(box, { target: { value: 'zzz-no-such-stop' } });
    expect(screen.getByText(/No stop matches/)).toBeTruthy();
    fireEvent.keyDown(box, { key: 'Escape' });
    expect((box as HTMLInputElement).value).toBe('');
    expect(screen.queryByText(/No stop matches/)).toBeNull();
  });

  it('focuses the filter with the slash key', () => {
    render(<App bundle={fastapiBundle()} />);
    fireEvent.keyDown(window, { key: '/' });
    expect(document.activeElement).toBe(screen.getByLabelText('Filter stops'));
  });

  it('toggles a keyboard shortcut dialog with ? and closes it with Escape, but not while typing', () => {
    render(<App bundle={fastapiBundle()} />);
    expect(screen.queryByRole('dialog')).toBeNull();
    fireEvent.keyDown(window, { key: '?' });
    expect(screen.getByRole('dialog', { name: 'Keyboard shortcuts' })).toBeTruthy();
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Keyboard shortcuts' }));
    expect(screen.getByRole('dialog')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    const input = document.createElement('input');
    document.body.append(input);
    fireEvent.keyDown(input, { key: '?' });
    expect(screen.queryByRole('dialog')).toBeNull();
    input.remove();
  });

  it('remembers read stops across reloads and can reset them', () => {
    const bundle = fastapiBundle();
    const total = String(bundle.tour.stats.stops);
    const first = render(<App bundle={bundle} />);
    expect(screen.getByText(`1 of ${total} read`)).toBeTruthy();
    setHash('#/stop/2');
    setHash('#/stop/3');
    expect(screen.getByText(`3 of ${total} read`)).toBeTruthy();
    first.unmount();

    setHash('#/stop/3');
    render(<App bundle={bundle} />);
    expect(screen.getByText(`3 of ${total} read`)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Reset progress' }));
    expect(screen.getByText(`1 of ${total} read`)).toBeTruthy();
    expect(window.localStorage.getItem(progressKey(bundle.tour))).toBe('[3]');
  });

  it('shows how many stops of each chapter are read, counting the whole chapter while filtering', () => {
    const bundle = fastapiBundle();
    render(<App bundle={bundle} />);
    const [first, second] = bundle.tour.chapters;
    if (!first || !second) throw new Error('fixture needs two chapters');
    const nav = screen.getByRole('navigation', { name: 'Tour chapters' });
    const label = (n: number, of: number) => `${String(n)} of ${String(of)} read in this chapter`;
    expect(within(nav).getByLabelText(label(1, first.stops.length))).toBeTruthy();
    expect(within(nav).getByLabelText(label(0, second.stops.length))).toBeTruthy();
    const lastOfSecond = second.stops[second.stops.length - 1];
    if (!lastOfSecond) throw new Error('empty chapter');
    setHash(`#/stop/${String(lastOfSecond.number)}`);
    expect(within(nav).getByLabelText(label(1, second.stops.length))).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Filter stops'), { target: { value: String(lastOfSecond.number) } });
    expect(within(nav).getByLabelText(label(1, second.stops.length))).toBeTruthy();
  });

  it('hides read stops with the unread-only toggle, keeping the current stop', () => {
    const bundle = fastapiBundle();
    render(<App bundle={bundle} />);
    const stops = bundle.tour.chapters.flatMap((c) => c.stops);
    const nav = screen.getByRole('navigation', { name: 'Tour chapters' });
    const links = () => within(nav).queryAllByRole('link').length;
    expect(links()).toBe(stops.length);
    setHash('#/stop/2');
    fireEvent.click(within(nav).getByLabelText('Unread only'));
    expect(links()).toBe(stops.length - 1);
    expect(within(nav).getByRole('link', { current: 'step' }).textContent).toContain('2.');
    expect(nav.textContent).not.toContain(`1. ${stops[0]?.name ?? ''}`);
    fireEvent.click(within(nav).getByLabelText('Unread only'));
    expect(links()).toBe(stops.length);
  });

  it('marks a whole chapter read from the sidebar, then unread again', () => {
    const bundle = fastapiBundle();
    render(<App bundle={bundle} />);
    const [first, second] = bundle.tour.chapters;
    if (!first || !second) throw new Error('fixture needs two chapters');
    const nav = screen.getByRole('navigation', { name: 'Tour chapters' });
    const label = (n: number, of: number) => `${String(n)} of ${String(of)} read in this chapter`;
    fireEvent.click(within(nav).getByRole('button', { name: `Mark read: ${second.title}` }));
    expect(within(nav).getByLabelText(label(second.stops.length, second.stops.length))).toBeTruthy();
    expect(within(nav).getByLabelText(label(1, first.stops.length))).toBeTruthy();
    expect(screen.getByText(`${String(second.stops.length + 1)} of ${String(bundle.tour.stats.stops)} read`)).toBeTruthy();
    fireEvent.click(within(nav).getByRole('button', { name: `Mark unread: ${second.title}` }));
    expect(within(nav).getByLabelText(label(0, second.stops.length))).toBeTruthy();
  });

  it('marks the current stop unread with m and read again, so u and reopening return to it', () => {
    const bundle = fastapiBundle();
    const total = String(bundle.tour.stats.stops);
    const first = render(<App bundle={bundle} />);
    setHash('#/stop/2');
    expect(screen.getByText(`2 of ${total} read`)).toBeTruthy();
    fireEvent.keyDown(window, { key: 'm' });
    expect(screen.getByText(`1 of ${total} read`)).toBeTruthy();
    expect(window.localStorage.getItem(progressKey(bundle.tour))).toBe('[1]');
    expect(screen.getByRole('button', { name: 'Mark read' })).toBeTruthy();
    // Stop 2 is now the first unread stop, so a reopened tour resumes there.
    first.unmount();
    window.location.hash = '';
    render(<App bundle={bundle} />);
    expect(screen.getByText(/^Stop 2 of/)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Mark unread' }));
    expect(screen.getByText(`1 of ${total} read`)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Mark read' }));
    expect(screen.getByText(`2 of ${total} read`)).toBeTruthy();
    const input = document.createElement('input');
    document.body.append(input);
    fireEvent.keyDown(input, { key: 'm' });
    expect(screen.getByText(`2 of ${total} read`)).toBeTruthy();
    input.remove();
  });

  it('reopens a tour that was started at its first unread stop, unless the link names a stop', () => {
    const bundle = fastapiBundle();
    window.localStorage.setItem(progressKey(bundle.tour), JSON.stringify([1, 2]));
    const resumed = render(<App bundle={bundle} />);
    expect(screen.getByText(/^Stop 3 of/)).toBeTruthy();
    expect(window.location.hash).toBe('#/stop/3');
    resumed.unmount();

    window.location.hash = '#/stop/2';
    render(<App bundle={bundle} />);
    expect(screen.getByText(/^Stop 2 of/)).toBeTruthy();
  });

  it('copies the link to the current stop, by button or with c, and reports a refused copy', async () => {
    const written: string[] = [];
    let allow = true;
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: {
        writeText: (text: string) => {
          if (!allow) return Promise.reject(new Error('denied'));
          written.push(text);
          return Promise.resolve();
        },
      },
    });
    render(<App bundle={fastapiBundle()} />);
    setHash('#/stop/2');
    fireEvent.click(screen.getByRole('button', { name: 'Copy link' }));
    expect(await screen.findByText('Link copied')).toBeTruthy();
    expect(written[0]?.endsWith('#/stop/2')).toBe(true);

    setHash('#/stop/3');
    expect(screen.queryByText('Link copied')).toBeNull();
    fireEvent.keyDown(window, { key: 'c' });
    await screen.findByText('Link copied');
    expect(written[1]?.endsWith('#/stop/3')).toBe(true);

    allow = false;
    setHash('#/stop/4');
    fireEvent.click(screen.getByRole('button', { name: 'Copy link' }));
    expect(await screen.findByText(/Could not copy/)).toBeTruthy();
  });

  it('keeps a note per stop, marks noted stops in the sidebar and remembers them on reopening', () => {
    const bundle = fastapiBundle();
    const { unmount } = render(<App bundle={bundle} />);
    const nav = screen.getByRole('navigation', { name: 'Tour chapters' });
    expect(within(nav).queryAllByLabelText('Has a note')).toHaveLength(0);
    const first = bundle.tour.chapters[0]?.stops[0];
    const box = screen.getByLabelText<HTMLTextAreaElement>(`Your notes on ${first?.name ?? ''}`);
    // Typing in the note must not trigger stop shortcuts such as j.
    fireEvent.change(box, { target: { value: 'jump here later' } });
    fireEvent.keyDown(box, { key: 'j' });
    expect(screen.getByText(/^Stop 1 of/)).toBeTruthy();
    expect(within(nav).getAllByLabelText('Has a note')).toHaveLength(1);
    expect(JSON.parse(window.localStorage.getItem(notesKey(bundle.tour)) ?? '{}')).toEqual({ 1: 'jump here later' });

    // The note belongs to its stop, and survives a reload.
    setHash('#/stop/2');
    expect((screen.getAllByRole('textbox').find((e) => e.tagName === 'TEXTAREA') as HTMLTextAreaElement).value).toBe('');
    unmount();
    window.location.hash = '#/stop/1';
    render(<App bundle={bundle} />);
    expect((screen.getAllByRole('textbox').find((e) => e.tagName === 'TEXTAREA') as HTMLTextAreaElement).value).toBe('jump here later');

    // Clearing the note forgets it.
    fireEvent.change(screen.getAllByRole('textbox').find((e) => e.tagName === 'TEXTAREA') as HTMLTextAreaElement, { target: { value: '' } });
    expect(window.localStorage.getItem(notesKey(bundle.tour))).toBeNull();
  });
  it('lists only stops with a note when Noted only is on, and says so when there are none', () => {
    const bundle = fastapiBundle();
    render(<App bundle={bundle} />);
    const nav = screen.getByRole('navigation', { name: 'Tour chapters' });
    const links = () => within(nav).queryAllByRole('link').length;
    const total = bundle.tour.chapters.flatMap((c) => c.stops).length;
    fireEvent.click(within(nav).getByLabelText('Noted only'));
    expect(links()).toBe(0);
    expect(within(nav).getByRole('status').textContent).toBe('No stop has a note yet.');
    fireEvent.click(within(nav).getByLabelText('Noted only'));
    expect(links()).toBe(total);
    fireEvent.change(screen.getByLabelText<HTMLTextAreaElement>(/^Your notes on/), { target: { value: 'mine' } });
    fireEvent.click(within(nav).getByLabelText('Noted only'));
    expect(links()).toBe(1);
    expect(within(nav).getByRole('link').textContent).toContain('1.');
    setHash('#/stop/2');
    fireEvent.click(within(nav).getByLabelText('Unread only'));
    expect(within(nav).getByRole('status').textContent).toBe('No unread stop has a note.');
  });

  it('jumps between stops with a note using n and Shift+N, but not while typing', () => {
    const bundle = fastapiBundle();
    render(<App bundle={bundle} />);
    const box = () => screen.getByLabelText<HTMLTextAreaElement>(/^Your notes on/);
    const press = (init: KeyboardEventInit): void => {
      fireEvent.keyDown(window, init);
      act(() => {
        window.dispatchEvent(new HashChangeEvent('hashchange'));
      });
    };
    fireEvent.change(box(), { target: { value: 'first' } });
    setHash('#/stop/3');
    fireEvent.change(box(), { target: { value: 'third' } });
    setHash('#/stop/2');
    fireEvent.keyDown(box(), { key: 'n' });
    expect(window.location.hash).toBe('#/stop/2');
    press({ key: 'n' });
    expect(window.location.hash).toBe('#/stop/3');
    press({ key: 'n' });
    expect(window.location.hash).toBe('#/stop/1');
    press({ key: 'N', shiftKey: true });
    expect(window.location.hash).toBe('#/stop/3');
  });

  it('exports the notes as a Markdown download, only once there is a note', () => {
    const bundle = fastapiBundle();
    const created: Blob[] = [];
    const urls = URL as unknown as { createObjectURL: (b: Blob) => string; revokeObjectURL: (u: string) => void };
    urls.createObjectURL = (b) => {
      created.push(b);
      return 'blob:notes';
    };
    urls.revokeObjectURL = () => undefined;
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);
    render(<App bundle={bundle} />);
    const button = screen.getByRole<HTMLButtonElement>('button', { name: 'Export notes' });
    expect(button.disabled).toBe(true);
    const first = bundle.tour.chapters[0]?.stops[0];
    fireEvent.change(screen.getByLabelText(`Your notes on ${first?.name ?? ''}`), { target: { value: 'remember this' } });
    expect(button.disabled).toBe(false);
    fireEvent.click(button);
    expect(click).toHaveBeenCalledTimes(1);
    expect(created).toHaveLength(1);
    expect(created[0]?.type).toContain('text/markdown');
    click.mockRestore();
  });

  it('imports notes from an exported file into the stops they belong to', async () => {
    const bundle = fastapiBundle();
    render(<App bundle={bundle} />);
    const a = allStops(bundle.tour)[0];
    const md = `# Notes\n\n## ${String(a?.number)}. ${a?.name ?? ''}\n\n\`${a?.path ?? ''}:${String(a?.start_line)}\`\n\nfrom a colleague\n\n## 9999. Gone\n\n\`x.py:1\`\n\nstale\n`;
    const input = screen.getByLabelText<HTMLInputElement>('Import notes');
    const file = new File([md], 'notes.md', { type: 'text/markdown' });
    Object.defineProperty(file, 'text', { value: () => Promise.resolve(md) });
    fireEvent.change(input, { target: { files: [file] } });
    expect((await screen.findByText(/^Imported 1 note/)).textContent).toBe('Imported 1 note, 1 skipped (not from this tour).');
    expect(JSON.parse(window.localStorage.getItem(notesKey(bundle.tour)) ?? '{}')).toEqual({ [a?.number ?? 0]: 'from a colleague' });
  });
});
