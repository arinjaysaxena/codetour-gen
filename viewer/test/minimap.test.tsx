import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { Minimap } from '../src/Minimap.js';
import { buildMinimapGraph } from '../src/minimap-graph.js';
import { layoutMinimap, NODE_HEIGHT, NODE_WIDTH } from '../src/minimap-layout.js';
import { fastapiBundle } from './fixture.js';

afterEach(cleanup);

describe('buildMinimapGraph', () => {
  const { tour } = fastapiBundle();
  const graph = buildMinimapGraph(tour);

  it('has one node per stop, in tour order, with its chapter', () => {
    expect(graph.nodes.map((n) => n.id)).toEqual(tour.chapters.flatMap((c) => c.stops.map((s) => s.number)));
    expect(graph.nodes[0]).toMatchObject({ id: 1, chapter: tour.chapters[0]?.kind });
  });

  it('draws call edges only between stops and never twice or to itself', () => {
    const keys = graph.edges.map((e) => `${String(e.from)}>${String(e.to)}`);
    expect(new Set(keys).size).toBe(keys.length);
    expect(graph.edges.every((e) => e.from !== e.to)).toBe(true);
    // create_order (1) calls OrderService.place (4), and place instantiates Order (5).
    expect(keys).toContain('1>4');
    expect(keys).toContain('4>5');
    const ids = new Set(graph.nodes.map((n) => n.id));
    expect(graph.edges.every((e) => ids.has(e.from) && ids.has(e.to))).toBe(true);
  });
});

describe('layoutMinimap', () => {
  it('places every node inside the canvas and routes every edge', async () => {
    const graph = buildMinimapGraph(fastapiBundle().tour);
    const layout = await layoutMinimap(graph);
    expect(layout.nodes).toHaveLength(graph.nodes.length);
    for (const n of layout.nodes) {
      expect(Number.isFinite(n.x) && Number.isFinite(n.y)).toBe(true);
      expect(n.x + NODE_WIDTH).toBeLessThanOrEqual(layout.width + 1);
      expect(n.y + NODE_HEIGHT).toBeLessThanOrEqual(layout.height + 1);
    }
    expect(layout.edges).toHaveLength(graph.edges.length);
    expect(layout.edges.every((e) => e.points.length >= 2)).toBe(true);
  });

  it('handles a graph without edges', async () => {
    const layout = await layoutMinimap({ nodes: [{ id: 1, label: 'only', chapter: 'entry' }], edges: [] });
    expect(layout.nodes).toHaveLength(1);
    expect(layout.edges).toEqual([]);
  });
});

describe('Minimap', () => {
  it('highlights the current stop, dims visited ones and links every node to its stop', async () => {
    const { tour } = fastapiBundle();
    const { container } = render(<Minimap tour={tour} current={4} visited={new Set([1, 4])} />);
    expect(screen.getByRole('status').textContent).toContain('Laying out');
    const map = await screen.findByRole('group', { name: 'Dependency map' });
    expect(map.querySelectorAll('a')).toHaveLength(tour.stats.stops);
    const current = container.querySelector('a[aria-current="step"]');
    expect(current?.getAttribute('href')).toBe('#/stop/4');
    expect(current?.querySelector('.node.current')).toBeTruthy();
    expect(container.querySelectorAll('.node.visited')).toHaveLength(1);
    expect(container.querySelector('a[href="#/stop/1"] .node.visited')).toBeTruthy();
  });
});
