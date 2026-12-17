"""R15.12 experimental deadline-aware solver, same input contract as R15.11."""

from kadapt_v3_instant import budget, forest
import heapq
import itertools
import random
from time import perf_counter_ns
import networkx as nx
from kadapt_v3_anytime import Snapshot
from kadapt_v3_incremental import refine_incremental


def solve_deadline(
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
    end = start + budget_ns
    deadline = end
    reserve = 0
    probe_ns = 0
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
    forest_ns = perf_counter_ns() - start
    publish(best, "forest")
    # Estimate the cost of reconstructing the returned graph before probing.
    unit = max(1550, min(4000, forest_ns // max(1, len(g))))
    reserve = 120000 + len(g) * 950 + unit * len(best)
    deadline = end - reserve
    if done() or len(best) == g.size():
        h = nx.Graph()
        h.add_nodes_from(g)
        h.add_edges_from(sorted(best))
        return (
            h,
            tuple(trace),
            dict(
                seed_kept=len(best),
                reserve_ns=reserve,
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
        nonlocal checks, best, probe_ns, reserve, deadline
        t0 = perf_counter_ns()
        for e in group:
            graph.add_edge(ids[e[0]], ids[e[1]], None)
        checks += 1
        ok = rx.is_planar(graph)
        sample = perf_counter_ns() - t0
        probe_ns = max(sample, (probe_ns * 7 + sample) // 8)
        reserve = (
            120000
            + len(g) * 950
            + unit * max(len(best), len(current) + len(group) if ok else 0)
            + probe_ns * 2
        )
        deadline = end - reserve
        if not ok:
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
    built = perf_counter_ns()
    build_ns = built - start - seed_ns
    # Embedding is not interruptible. Guard its entry and reserve time for rollback.
    embed_estimate = max(100000, len(best) * 14500 + len(g) * 8000, build_ns * 5)
    deadline = end - max(180000, build_ns // 2, probe_ns)
    full_ns = 0
    declined = False

    def timed_oracle(work):
        nonlocal full_ns
        before = perf_counter_ns()
        result = nx.check_planarity(work)
        full_ns = max(full_ns, perf_counter_ns() - before)
        return result

    def allow():
        nonlocal declined
        declined = perf_counter_ns() + full_ns * 11 // 10 >= deadline
        return not declined

    if (
        exchange
        and deadline - built > embed_estimate
        and not done()
        and len(ordered) - len(best) >= 2
    ):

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
            oracle=timed_oracle,
            allow_recheck=allow,
        )
    stats.update(
        full_ns=full_ns,
        declined=declined,
        build_ns=build_ns,
        face_ns=perf_counter_ns() - built,
        reserve_ns=reserve,
        probe_ns=probe_ns,
        embed_estimate=embed_estimate,
        seed_ns=seed_ns,
        seed_kept=len(best),
        checks=checks,
        rounds=rounds,
    )
    return h, tuple(trace), stats
