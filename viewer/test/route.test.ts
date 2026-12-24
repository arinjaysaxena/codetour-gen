import { describe, expect, it } from 'vitest';
import { directionForKey, move, parseHash, resolveStop, stopHash, stopUrl } from '../src/route.js';

const chapters = [[1, 2], [3, 4, 5], [6]];

describe('hash routing', () => {
  it.each([
    ['#/stop/7', 7],
    ['#/stop/0', undefined],
    ['#/stop/x', undefined],
    ['#/stop/7/extra', undefined],
    ['', undefined],
  ])('parses %j', (hash, expected) => {
    expect(parseHash(hash)).toBe(expected);
  });

  it('round-trips and falls back to the first stop for unknown links', () => {
    expect(parseHash(stopHash(12))).toBe(12);
    expect(resolveStop([1, 2, 3], '#/stop/2')).toBe(2);
    expect(resolveStop([1, 2, 3], '#/stop/99')).toBe(1);
    expect(resolveStop([], '#/stop/1')).toBeUndefined();
  });
});

describe('move', () => {
  it('steps through stops and stops at the ends', () => {
    expect(move(chapters, 2, 'next')).toBe(3);
    expect(move(chapters, 3, 'prev')).toBe(2);
    expect(move(chapters, 6, 'next')).toBe(6);
    expect(move(chapters, 1, 'prev')).toBe(1);
    expect(move(chapters, 4, 'first')).toBe(1);
    expect(move(chapters, 4, 'last')).toBe(6);
  });

  it('jumps between chapters, restarting the current one first', () => {
    expect(move(chapters, 4, 'next-chapter')).toBe(6);
    expect(move(chapters, 6, 'next-chapter')).toBe(6);
    expect(move(chapters, 5, 'prev-chapter')).toBe(3);
    expect(move(chapters, 3, 'prev-chapter')).toBe(1);
    expect(move(chapters, 1, 'prev-chapter')).toBe(1);
  });

  it('recovers from an unknown current stop', () => {
    expect(move(chapters, 42, 'next')).toBe(1);
  });
});

describe('directionForKey', () => {
  it('maps navigation keys and leaves the rest alone', () => {
    expect(directionForKey('ArrowRight')).toBe('next');
    expect(directionForKey('j')).toBe('next');
    expect(directionForKey('ArrowLeft', true)).toBe('prev-chapter');
    expect(directionForKey(']')).toBe('next-chapter');
    expect(directionForKey('Home')).toBe('first');
    expect(directionForKey('a')).toBeUndefined();
  });
});

describe('stopUrl', () => {
  it('replaces any existing hash and keeps the path and query', () => {
    expect(stopUrl('https://example.org/tour/?a=1#/stop/2', 7)).toBe('https://example.org/tour/?a=1#/stop/7');
    expect(stopUrl('https://example.org/tour/', 3)).toBe('https://example.org/tour/#/stop/3');
    expect(stopUrl('file:///tmp/site/index.html#', 1)).toBe('file:///tmp/site/index.html#/stop/1');
  });
});
