import ELK from 'elkjs/lib/elk.bundled.js';
import type { ElkExtendedEdge, ElkNode } from 'elkjs/lib/elk-api.js';
import type { MinimapGraph } from './minimap-graph.js';

export const NODE_WIDTH = 120;
export const NODE_HEIGHT = 30;

export interface PositionedNode {
  id: number;
  label: string;
  chapter: string;
  x: number;
  y: number;
}

export interface RoutedEdge {
  from: number;
  to: number;
  kind: string;
  /** Polyline from the source to the target, in layout coordinates. */
  points: { x: number; y: number }[];
}

export interface MinimapLayout {
  width: number;
  height: number;
  nodes: PositionedNode[];
  edges: RoutedEdge[];
}

const elk = new ELK();

const OPTIONS: Record<string, string> = {
  'elk.algorithm': 'layered',
  'elk.direction': 'RIGHT',
  'elk.layered.spacing.nodeNodeBetweenLayers': '36',
  'elk.spacing.nodeNode': '14',
  'elk.edgeRouting': 'POLYLINE',
};

/** Lay the graph out with ELK's layered algorithm. Rejects with the engine's error if layout fails. */
export async function layoutMinimap(graph: MinimapGraph): Promise<MinimapLayout> {
  const input: ElkNode = {
    id: 'root',
    layoutOptions: OPTIONS,
    children: graph.nodes.map((n) => ({ id: String(n.id), width: NODE_WIDTH, height: NODE_HEIGHT })),
    edges: graph.edges.map((e, i): ElkExtendedEdge => ({ id: `e${String(i)}`, sources: [String(e.from)], targets: [String(e.to)] })),
  };
  const laid: ElkNode = await elk.layout(input);

  const position = new Map((laid.children ?? []).map((c) => [c.id, c] as const));
  const nodes: PositionedNode[] = graph.nodes.map((n) => {
    const placed = position.get(String(n.id));
    if (placed?.x === undefined || placed.y === undefined) throw new Error(`ELK did not place stop ${String(n.id)}`);
    return { ...n, x: placed.x, y: placed.y };
  });

  const edges: RoutedEdge[] = graph.edges.map((e, i) => {
    const routed = (laid.edges ?? []).find((x) => x.id === `e${String(i)}`);
    const section = routed?.sections?.[0];
    const points = section ? [section.startPoint, ...(section.bendPoints ?? []), section.endPoint] : [];
    return { ...e, points };
  });

  return { width: Math.ceil(laid.width ?? 0), height: Math.ceil(laid.height ?? 0), nodes, edges };
}
