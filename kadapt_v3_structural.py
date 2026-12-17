"""R15.13. Unweighted simple graphs with comparable labels. Experimental."""

from collections import defaultdict
from time import perf_counter_ns as clock
import random
import networkx as nx
import rustworkx as rx
from kadapt_v3_instant import solve_instant, forest, budget
from kadapt_v3_anytime import Snapshot, edges


def edge(u, v):
    return (u, v) if u < v else (v, u)


def bound(g):
    # Caller has certified bipartiteness. Peel leaves before applying Euler.
    total = 0
    for c in nx.connected_components(g):
        n = len(c)
        total += min(sum(g.degree(u) for u in c) // 2, max(n - 1, 2 * n - 4))
    return total


def reduce_paths(g):
    adj = {u: set(g[u]) for u in g}
    leaves = [u for u in g if len(adj[u]) == 1]
    fixed = set()
    while leaves:
        u = leaves.pop()
        if not adj[u]:
            continue
        v = adj[u].pop()
        fixed.add(edge(u, v))
        adj[v].remove(u)
        if len(adj[v]) == 1:
            leaves.append(v)
    core = nx.Graph()
    core.add_edges_from((u, v) for u in g for v in adj[u] if u < v)
    upper = len(fixed) + bound(core)
    seen = set()
    groups = defaultdict(list)
    for u in g:
        if len(adj[u]) < 3:
            continue
        for v in sorted(adj[u]):
            if edge(u, v) in seen:
                continue
            a, b = u, v
            path = [edge(a, b)]
            while len(adj[b]) == 2:
                a, b = b, next(w for w in adj[b] if w != a)
                path.append(edge(a, b))
            seen.update(path)
            if u == b:
                fixed.update(path)
            else:
                fixed.update(path[1:])
                groups[edge(u, b)].append(path[0])
    # Components containing only degree-two vertices are cycles.
    fixed.update(edges(core) - seen)
    return fixed, groups, upper


def solve_structural(
    g,
    budget_ns=None,
    *,
    seed=0,
    strategies=("conflict", "low", "shuffle"),
    observer=None,
    cancelled=lambda: False
):
    start = clock()
    if g.is_directed() or g.is_multigraph() or nx.number_of_selfloops(g):
        raise ValueError("simple graph required")
    if budget_ns is None:
        budget_ns = budget(len(g), g.size())
    if (
        type(budget_ns) != int
        or budget_ns < 0
        or not strategies
        or not set(strategies) <= {"conflict", "low", "shuffle", "lex"}
    ):
        raise ValueError("invalid setup")
    end = start + budget_ns
    if not nx.is_bipartite(g):
        h, t, d = solve_instant(
            g, max(0, end - clock()), seed=seed, observer=observer, cancelled=cancelled
        )
        d["route"] = "general"
        return h, t, d
    trace = []
    stopped = False
    best = frozenset()

    def publish(sol, phase):
        nonlocal best, stopped
        if trace and len(sol) <= len(best):
            return
        best = frozenset(sol)
        snap = Snapshot(clock() - start, phase, best)
        trace[:] = [snap]
        stopped = observer is not None and observer(snap) is False

    def done():
        return stopped or cancelled() or clock() >= end - reserve

    reserve = 120000 + len(g) * 1000 + g.size() * 1400
    publish(forest(g), "forest")
    stats = dict(route="bipartite", starts=[], checks=0)
    if not done() and len(best) < g.size():
        fixed, groups, upper = reduce_paths(g)
        stats.update(fixed=len(fixed), bundles=len(groups), upper=upper)
        publish(fixed, "fixed")
        deg = defaultdict(int)
        for u, v in groups:
            deg[u] += 1
            deg[v] += 1
        rng = random.Random(seed)
        for mode in strategies:
            if done() or len(best) >= upper:
                break
            order = sorted(groups)
            if mode == "shuffle":
                rng.shuffle(order)
            sign = {"conflict": -1, "low": 1}.get(mode, 0)
            order.sort(key=lambda e: (-len(groups[e]), sign * deg[e[0]] * deg[e[1]]))
            graph = rx.PyGraph(multigraph=False)
            ids = dict(zip(deg, graph.add_nodes_from(list(deg))))
            sol = set(fixed)

            def try_group(chunk):
                if not chunk or done() or len(best) >= upper:
                    return
                for u, v in chunk:
                    graph.add_edge(ids[u], ids[v], None)
                stats["checks"] += 1
                if rx.is_planar(graph):
                    for e in chunk:
                        sol.update(groups[e])
                    publish(sol, mode)
                else:
                    for u, v in chunk:
                        graph.remove_edge(ids[u], ids[v])
                    if 1 < len(chunk) <= 16:
                        for item in chunk:
                            try_group([item])
                    elif len(chunk) > 16:
                        mid = len(chunk) // 2
                        try_group(chunk[:mid])
                        try_group(chunk[mid:])

            try_group(order)
            stats["starts"].append([mode, len(sol)])
    h = nx.Graph()
    h.add_nodes_from(g)
    h.add_edges_from(sorted(best))
    return h, tuple(trace), stats
