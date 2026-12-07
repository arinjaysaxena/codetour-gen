import { describe, expect, it } from 'vitest';
import { allStops, BundleError, parseBundle, readEmbeddedBundle } from '../src/model.js';
import { fastapiBundle } from './fixture.js';

describe('parseBundle', () => {
  it('accepts the engine golden tour', () => {
    const bundle = fastapiBundle();
    expect(bundle.tour.repo).toBe('fastapi-service');
    expect(allStops(bundle.tour)).toHaveLength(bundle.tour.stats.stops);
  });

  it('explains missing and malformed data', () => {
    expect(() => parseBundle(null)).toThrow(BundleError);
    expect(() => parseBundle({ tour: { schema_version: 2 }, sources: {} })).toThrow(/tour\.schema_version/);
  });
});

describe('readEmbeddedBundle', () => {
  const doc = (content: string | null): Document => {
    const d = document.implementation.createHTMLDocument('t');
    if (content !== null) {
      const el = d.createElement('script');
      el.id = 'codetour-data';
      el.type = 'application/json';
      el.textContent = content;
      d.body.append(el);
    }
    return d;
  };

  it('fails clearly when the page was never built', () => {
    expect(() => readEmbeddedBundle(doc(null))).toThrow(/no tour data/);
    expect(() => readEmbeddedBundle(doc('  '))).toThrow(/no tour data/);
    expect(() => readEmbeddedBundle(doc('null'))).toThrow(/no tour data/);
    expect(() => readEmbeddedBundle(doc('{oops'))).toThrow(/not valid JSON/);
  });

  it('reads valid embedded data', () => {
    const json = JSON.stringify({ tour: fastapiBundle().tour, sources: { 'a.py': 'x = 1' } });
    expect(readEmbeddedBundle(doc(json)).sources['a.py']).toBe('x = 1');
  });
});
