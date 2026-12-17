"""R15.11 experimental unweighted solver. Observer receives all gains, trace retains latest only."""

import heapq
import itertools
import random
from time import perf_counter_ns
import networkx as nx
from kadapt_v3_anytime import Snapshot
from kadapt_v3_incremental import refine_incremental


def budget(n, m):
    """Soft search limit in ns. Quadratic edge term estimates repeated planarity work."""
    return min(
        250_000_000, 10_100_000 + 180 * max(0, m * m - 180**2) + 15_000 * max(0, n - 60)
    )


def forest(g):
    visited = set()
    for root in g:
        if root in visited:
            continue
        visited.add(root)
        stack = [root]
        while stack:
            u = stack.pop()
            for v in g[u]:
                if v not in visited:
                    visited.add(v)
                    stack.append(v)
                    yield (u, v) if u < v else (v, u)


def solve_instant(
    g,
    budget_ns=None,
    *,
    seed=0,
    limit=100,
    exchange=True,
    observer=None,
    cancelled=lambda: False,
):
    start = perf_counter_ns()
    import rustworkx as rx

    if budget_ns is None:
        budget_ns = budget(len(g), g.number_of_edges())
    if type(budget_ns) != int or budget_ns < 0 or type(limit) != int or limit < 1:
        raise ValueError("Invalid budget")
    if g.is_directed() or g.is_multigraph() or nx.number_of_selfloops(g):
        raise ValueError("Simple undirected graph required")
    deadline = start + budget_ns
    trace = []
    stopped = False

    def publish(es, phase):
        nonlocal stopped
        snap = Snapshot(perf_counter_ns() - start, phase, frozenset(es))
        trace[:] = [snap]
        stopped = observer is not None and observer(snap) is False

    def done():
        return stopped or cancelled() or perf_counter_ns() >= deadline

    best = frozenset(forest(g))
    publish(best, "forest")
    if done() or len(best) == g.size():
        h = nx.Graph()
        h.add_nodes_from(g)
        h.add_edges_from(sorted(best))
        return (
            h,
            tuple(trace),
            dict(
                seed_kept=len(best),
                checks=0,
                rounds=0,
                seed_ns=perf_counter_ns() - start,
            ),
        )
    ordered = sorted((u, v) if u < v else (v, u) for u, v in g.edges)
    graph = rx.PyGraph(multigraph=False)
    ids = dict(zip(g, graph.add_nodes_from(list(g))))

    rng = random.Random(seed)
    checks = rounds = 0
    current = set()

    def probe(group):
        nonlocal checks, best
        for e in group:
            graph.add_edge(ids[e[0]], ids[e[1]], None)
        checks += 1
        if not rx.is_planar(graph):
            for e in group:
                graph.remove_edge(ids[e[0]], ids[e[1]])
            return False
        current.update(group)
        if len(current) > len(best):
            best = frozenset(current)
            publish(best, "delta")
        return True

    order = ordered.copy()
    while len(best) < len(ordered) and checks < limit and not done():
        if rounds:
            graph.clear_edges()
            current.clear()
            order = ordered.copy()
            rng.shuffle(order)
        rounds += 1
        serial = itertools.count()
        q = [(-len(order), next(serial), order)]
        while q and checks < limit and not done():
            _, _, group = heapq.heappop(q)
            if not probe(group) and len(group) > 1:
                mid = len(group) // 2
                for part in (group[:mid], group[mid:]):
                    heapq.heappush(q, (-len(group), next(serial), part))
    if current != best and not done():
        graph.clear_edges()
        current = set(best)
        graph.add_edges_from_no_data([(ids[u], ids[v]) for u, v in best])
    for e in ordered:
        if done():
            break
        if e not in current:
            probe([e])
    del graph, ids, current, order, rng
    seed_ns = perf_counter_ns() - start
    h = nx.Graph()
    h.add_nodes_from(g)
    h.add_edges_from(sorted(best))
    stats = {}
    if exchange and not done() and len(ordered) - len(best) >= 2:

        def forward(s):
            publish(s.edges, "face")
            return not stopped

        h, _, stats = refine_incremental(
            g,
            h,
            start,
            deadline,
            observer=forward,
            cancelled=cancelled,
            clock=perf_counter_ns,
        )
    stats.update(seed_ns=seed_ns, seed_kept=len(best), checks=checks, rounds=rounds)
    return h, tuple(trace), stats
