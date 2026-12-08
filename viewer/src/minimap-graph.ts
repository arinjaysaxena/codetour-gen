import { allStops, type Tour } from './model.js';

export interface MinimapNode {
  /** The stop number. */
  id: number;
  label: string;
  chapter: string;
}

export interface MinimapEdge {
  from: number;
  to: number;
  /** `call` and `instantiate` come from the symbol graph; `reference` is any other known neighbour link. */
  kind: string;
}

export interface MinimapGraph {
  nodes: MinimapNode[];
  edges: MinimapEdge[];
}

/**
 * The tour's stops as a small directed graph: an edge from A to B when A calls (or otherwise
 * references) the symbol B explains, or when B's `link_from_previous` says how it follows the stop before it.
 */
export function buildMinimapGraph(tour: Tour): MinimapGraph {
  const stops = allStops(tour);
  const bySymbol = new Map<string, number>();
  for (const s of stops) if (s.symbol_id !== null) bySymbol.set(s.symbol_id, s.number);

  const nodes: MinimapNode[] = [];
  for (const chapter of tour.chapters) {
    for (const s of chapter.stops) nodes.push({ id: s.number, label: s.name, chapter: chapter.kind });
  }

  const seen = new Set<string>();
  const edges: MinimapEdge[] = [];
  const add = (from: number, to: number, kind: string): void => {
    const key = `${String(from)}>${String(to)}`;
    if (from === to || seen.has(key)) return;
    seen.add(key);
    edges.push({ from, to, kind });
  };

  stops.forEach((stop, i) => {
    for (const callee of stop.callees) {
      const target = bySymbol.get(callee.id);
      if (target !== undefined) add(stop.number, target, 'call');
    }
    const previous = stops[i - 1];
    if (stop.link_from_previous && previous) add(previous.number, stop.number, stop.link_from_previous.kind);
  });
  return { nodes, edges };
}
