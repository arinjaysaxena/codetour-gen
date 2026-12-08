import { useEffect, useMemo, useState } from 'react';
import { buildMinimapGraph } from './minimap-graph.js';
import { layoutMinimap, NODE_HEIGHT, NODE_WIDTH, type MinimapLayout } from './minimap-layout.js';
import type { Tour } from './model.js';
import { stopHash } from './route.js';

export interface MinimapProps {
  tour: Tour;
  current: number;
  visited: ReadonlySet<number>;
}

type State = { status: 'loading' } | { status: 'ready'; layout: MinimapLayout } | { status: 'error'; message: string };

function truncate(text: string, max: number): string {
  return text.length <= max ? text : `${text.slice(0, max - 1)}…`;
}

/** Dependency minimap: every stop as a node, laid out by ELK; the current stop is highlighted and visited stops are dimmed. */
export function Minimap({ tour, current, visited }: MinimapProps) {
  const graph = useMemo(() => buildMinimapGraph(tour), [tour]);
  const [state, setState] = useState<State>({ status: 'loading' });

  useEffect(() => {
    let cancelled = false;
    setState({ status: 'loading' });
    layoutMinimap(graph).then(
      (layout) => {
        if (!cancelled) setState({ status: 'ready', layout });
      },
      (error: unknown) => {
        if (!cancelled) setState({ status: 'error', message: error instanceof Error ? error.message : String(error) });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [graph]);

  if (state.status === 'loading') return <p className="minimap-note" role="status">Laying out the map…</p>;
  if (state.status === 'error') return <p className="minimap-note" role="alert">The map could not be drawn: {state.message}</p>;

  const { layout } = state;
  return (
    <svg className="minimap" role="group" aria-label="Dependency map" viewBox={`0 0 ${String(layout.width)} ${String(layout.height)}`} width="100%">
      {layout.edges.map((edge) => (
        <polyline
          key={`${String(edge.from)}-${String(edge.to)}`}
          className={`edge edge-${edge.kind}`}
          fill="none"
          points={edge.points.map((p) => `${String(p.x)},${String(p.y)}`).join(' ')}
        />
      ))}
      {layout.nodes.map((node) => {
        const isCurrent = node.id === current;
        const cls = ['node', isCurrent ? 'current' : '', !isCurrent && visited.has(node.id) ? 'visited' : ''].filter(Boolean).join(' ');
        return (
          <a key={node.id} href={stopHash(node.id)} aria-current={isCurrent ? 'step' : undefined} aria-label={`Stop ${String(node.id)}: ${node.label}`}>
            <g className={cls} transform={`translate(${String(node.x)} ${String(node.y)})`}>
              <rect width={NODE_WIDTH} height={NODE_HEIGHT} rx="5" />
              <text x="8" y={NODE_HEIGHT / 2 + 4}>
                {node.id}. {truncate(node.label, 14)}
              </text>
            </g>
          </a>
        );
      })}
    </svg>
  );
}
