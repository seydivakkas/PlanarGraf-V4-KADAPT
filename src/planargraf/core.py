"""LDT+ and bounded restarts. No controller, MILP, or mutable shared cache."""

import itertools as it
import random
import time

import networkx as nx


def kenar(u, v):
    return tuple(sorted((u, v)))


def bridges(nodes, kept, original):
    """Join split components using input edges only. Each addition is a bridge."""
    groups = nx.utils.UnionFind(nodes)
    for a, b in kept:
        groups.union(a, b)
    for a, b in original:
        if groups[a] != groups[b]:
            groups.union(a, b)
            yield a, b


def tamamla(g, h, deadline=None, check=nx.check_planarity):
    """Maximality is attempted only while the soft search budget remains."""
    for e in sorted(kenar(*e) for e in g.edges):
        if deadline is not None and time.monotonic() >= deadline:
            break
        if not h.has_edge(*e):
            h.add_edge(*e)
            if not check(h)[0]:
                h.remove_edge(*e)
    return h


def ldt(g, deadline, limit, planarity_check=None):
    """ESA 2024 §4 LDT Phase I/II, deterministic forest construction."""
    h = nx.Graph()
    h.add_nodes_from(g)
    rounds = 0
    checks = 0
    planarity_calls = 0

    def check(graph):
        nonlocal planarity_calls
        planarity_calls += 1
        return (planarity_check or nx.check_planarity)(graph)

    triangles = []
    diamonds = []
    for a, b in sorted(kenar(*e) for e in g.edges):
        if time.monotonic() >= deadline:
            break
        common = sorted(set(g[a]) & set(g[b]))
        triangles.extend((a, b, c) for c in common if b < c)
        for c, d in it.combinations(common, 2):
            if time.monotonic() >= deadline:
                break
            diamonds.append(
                (a, b, c, d)
            )  # bases, tips; extra edge between tips ignored

    def te(t):
        return list(it.combinations(t, 2))

    def de(d):
        a, b, c, e = d
        return [(a, b), (a, c), (b, c), (a, e), (b, e)]

    def comps(graph):
        return {v: i for i, c in enumerate(nx.connected_components(graph)) for v in c}

    def distinct(c, vs):
        return len({c[v] for v in vs}) == len(vs)

    exhausted = False
    while rounds < limit and time.monotonic() < deadline:
        c = comps(h)
        tri = next((t for t in triangles if distinct(c, t)), None)
        if tri:
            h.add_edges_from(te(tri))
            rounds += 1
            continue
        forest = nx.Graph()
        forest.add_nodes_from(g)
        moves = []
        for block in nx.biconnected_components(h):
            b = sorted(block)
            sub = h.subgraph(b)
            if len(b) == 3:
                a, x, y = b
                forest.add_edges_from([(a, x), (a, y)])
                moves.extend([((a, x), te(b)), ((a, y), te(b))])
            elif len(b) == 4 and sub.number_of_edges() == 5:
                a, x = sorted(v for v in b if sub.degree(v) == 3)
                tips = sorted(set(b) - {a, x})
                forest.add_edge(a, x)
                for t in tips:
                    forest.add_edge(a, t)
                    moves.append(((a, t), [(a, t), (x, t)]))
            else:
                raise RuntimeError("LDT dt-yapı değişmezi bozuldu")
        improvement = False
        for e, remove in moves:
            if time.monotonic() >= deadline:
                break
            forest.remove_edge(*e)
            c = comps(forest)
            forest.add_edge(*e)
            for d in diamonds:
                checks += 1
                if checks % 128 == 0 and time.monotonic() >= deadline:
                    break
                if distinct(c, d):
                    h.remove_edges_from(remove)
                    h.add_edges_from(de(d))
                    improvement = True
                    rounds += 1
                    break
            if improvement:
                break
        if not improvement:
            exhausted = time.monotonic() < deadline
            break
    # Phase II: connect components without cycles; preserve all vertices.
    h.add_edges_from(bridges(g, h.edges, sorted(kenar(*e) for e in g.edges)))
    raw = h.number_of_edges()
    tamamla(g, h, deadline, check)
    # Mandatory final validation is outside the soft search deadline.
    if not check(h)[0]:
        raise RuntimeError("LDT geçersiz graf üretti")
    return h, {
        "algorithm": "LDT+ (ESA 2024)",
        "iterations": rounds,
        "candidate_checks": checks,
        "planarity_calls": planarity_calls,
        "planarity_count_kind": "oracle_requests"
        if planarity_check is not None
        else "networkx_calls",
        "raw_edges": raw,
        "converged": exhausted,
        "budget_exceeded": time.monotonic() > deadline,
        "note": "LDT Phase I/II + budget-aware maximality; final validation is mandatory.",
    }


def validation_reserve(n):
    """Soft reserve for label restoration and an independent planarity check."""
    return max(0.012, min(0.060, n * 0.00012))


def multistart_ldt(
    g: nx.Graph,
    deadline: float,
    limit: int = 100,
    seed: int = 42,
    *,
    planarity_check=None,
    reserve=None,
) -> tuple[nx.Graph, dict]:
    """Keep the first spanning forest and every improved completed start."""
    if g.is_directed() or g.is_multigraph() or nx.number_of_selfloops(g):
        raise ValueError("Basit yönsüz graf gerekli.")
    best = nx.minimum_spanning_tree(g)
    labels = sorted(g)
    # Euler bound avoids redundant restarts on triangulations.
    upper = min(g.size(), 3 * len(g) - 6) if len(g) >= 3 else g.size()
    starts = calls = 0
    rng = random.Random(seed)
    if reserve is None:
        reserve = validation_reserve(len(g))
    if not 0 <= reserve < float("inf"):
        raise ValueError("Geçersiz doğrulama süresi")
    end = deadline - reserve
    while time.monotonic() < end and best.size() < upper:
        perm = labels.copy()
        if starts:
            rng.shuffle(perm)
        mapping = dict(zip(labels, perm, strict=True))
        candidate, report = ldt(
            nx.relabel_nodes(g, mapping), end, limit, planarity_check=planarity_check
        )
        calls += report["planarity_calls"]
        starts += 1
        if candidate.size() > best.size():
            inverse = {v: u for u, v in mapping.items()}
            restored = nx.relabel_nodes(candidate, inverse)
            if time.monotonic() <= deadline:
                best = restored
    if not nx.is_planar(best):
        raise RuntimeError("LDT+ geçersiz sonuç")
    return best, {
        "algorithm": "Multi-start LDT+",
        "iterations": starts,
        "planarity_calls": calls + 1,
        "budget_exceeded": time.monotonic() > deadline,
    }
