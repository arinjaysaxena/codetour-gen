"""Weighted PageRank by power iteration. Pure Python so the engine needs no numeric stack."""

from __future__ import annotations

import networkx as nx


def pagerank(
    graph: nx.DiGraph[str],
    damping: float = 0.85,
    tolerance: float = 1e-10,
    max_iterations: int = 200,
) -> dict[str, float]:
    """Importance flows along edges ``a -> b`` (``a`` depends on ``b``): used code scores high.

    Edge attribute ``weight`` (default 1) splits a node's score among its dependencies. Dangling
    nodes spread their score uniformly. The result sums to 1 and is deterministic.
    """
    nodes = sorted(graph.nodes)
    n = len(nodes)
    if n == 0:
        return {}
    if not 0 < damping < 1:
        raise ValueError("damping must be between 0 and 1")
    out_weight = {
        u: sum(float(d.get("weight", 1.0)) for _, _, d in graph.out_edges(u, data=True))
        for u in nodes
    }
    rank = dict.fromkeys(nodes, 1.0 / n)
    for _ in range(max_iterations):
        dangling = sum(rank[u] for u in nodes if out_weight[u] == 0)
        base = (1.0 - damping) / n + damping * dangling / n
        fresh = dict.fromkeys(nodes, base)
        for u, v, data in graph.edges(data=True):
            if out_weight[u] > 0:
                fresh[v] += damping * rank[u] * float(data.get("weight", 1.0)) / out_weight[u]
        delta = sum(abs(fresh[u] - rank[u]) for u in nodes)
        rank = fresh
        if delta < tolerance:
            break
    return rank
