"""R15.21 controlled subsets of R15.15 and factorial structural experiment."""

from time import perf_counter_ns as clock
import networkx as nx
import rustworkx as rx
from kadapt_v3_anytime import Snapshot, edges
from kadapt_v3_portfolio import priority, delta_start, complete, solve_routed, edge
from kadapt_v3_structural import reduce_paths
from kadapt_v3_incremental import refine_incremental


def subset(
    g, budget_ns=250000000, *, mask=7, seed=0, observer=None, cancelled=lambda: False
):
    start = clock()
    if (
        type(budget_ns) != int
        or budget_ns < 0
        or g.is_directed()
        or g.is_multigraph()
        or nx.number_of_selfloops(g)
    ):
        raise ValueError("simple graph and nonnegative budget required")
    end = start + budget_ns
    deadline = end - min(12000000, budget_ns // 10) - len(g) * 1700 - g.size() * 2200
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

    def stop():
        return stopped or cancelled() or clock() >= deadline

    dfs = {edge(u, v) for u, v in nx.dfs_edges(g)}
    publish(dfs, "forest")
    density, cv, risk = priority(g)
    small = len(g) <= 60 and g.size() <= 200
    first = small or risk
    stats = dict(
        density=density, cv=cv, risk=risk, first="delta" if first else "router", runs={}
    )
    seq = ["delta", "router", "dfs"] if first else ["router", "delta", "dfs"]
    seq = [k for k in seq if mask & {"delta": 1, "router": 2, "dfs": 4}[k]]
    order = sorted(edges(g))
    for mode in seq:
        if stop() or len(best) == len(order):
            break
        t = clock()
        if mode == "router":

            def forward(s):
                publish(s.edges, "router")
                return not stopped

            h, _, details = solve_routed(
                g,
                min(max(0, deadline - t), 240000000),
                seed=seed,
                observer=forward,
                cancelled=cancelled,
            )
            info = dict(kept=h.size(), route=details["route"])
        else:
            if mode == "delta":
                sol, probes, raw_done = delta_start(g, order, seed, stop)
            else:
                sol, probes, raw_done = dfs.copy(), 0, True
            raw = len(sol)
            publish(sol, mode)
            done, checks = complete(g, order, sol, stop, lambda x: publish(x, mode))
            info = dict(
                raw=raw,
                raw_done=raw_done,
                kept=len(sol),
                checks=checks + probes,
                complete=done and raw_done,
            )
        info["ns"] = clock() - t
        stats["runs"][mode] = info
        if mode == "router" and details.get("upper") == len(best):
            break
        if mode == "delta" and not info["complete"]:
            break
        if mode == "dfs":
            break
        if (
            len(stats["runs"]) == 2
            and "delta" in stats["runs"]
            and deadline - clock() < stats["runs"]["delta"]["ns"] * 0.85
        ):
            break
    h = nx.Graph()
    h.add_nodes_from(g)
    h.add_edges_from(sorted(best))
    stats["winner"] = trace[-1].phase
    return h, tuple(trace), stats


def structural(g, mask, observer=None, budget_ns=250000000):
    """1 conflict order, 2 path compression, 4 biconnected blocks, 8 face exchange."""
    start = clock()
    if (
        not 0 <= mask < 16
        or g.is_directed()
        or g.is_multigraph()
        or nx.number_of_selfloops(g)
        or budget_ns < 0
    ):
        raise ValueError()
    end = start + budget_ns - 12000000 - len(g) * 1700 - g.size() * 2200
    best = frozenset()
    stats = dict(checks=0, blocks=0, winner="forest")
    stop = False

    def publish(sol, phase):
        nonlocal best, stop
        if stop or len(sol) <= len(best):
            return
        best = frozenset(sol)
        stats["winner"] = phase
        if observer:
            stop = observer(Snapshot(clock() - start, phase, best)) is False

    publish({edge(*e) for e in nx.dfs_edges(g)}, "forest")
    sol = set()
    blocks = (
        (nx.Graph(es) for es in nx.biconnected_component_edges(g)) if mask & 4 else [g]
    )
    for block in blocks:
        if stop or clock() >= end:
            break
        stats["blocks"] += 1
        if mask & 2:
            fixed, groups, _ = reduce_paths(
                block
            )  # bipartite upper bound deliberately unused
            sol.update(fixed)
        else:
            groups = {edge(*e): [edge(*e)] for e in block.edges}
        deg = dict.fromkeys(block, 0)
        for u, v in groups:
            deg[u] += 1
            deg[v] += 1
        order = sorted(groups)
        if mask & 1:
            order.sort(key=lambda e: (-len(groups[e]), -deg[e[0]] * deg[e[1]]))
        h = rx.PyGraph(multigraph=False)
        ids = dict(zip(block, h.add_nodes_from(list(block))))
        publish(sol, "fixed")
        for u, v in order:
            if stop or clock() >= end:
                break
            a, b = ids[u], ids[v]
            h.add_edge(a, b, None)
            stats["checks"] += 1
            if rx.is_planar(h):
                sol.update(groups[u, v])
                publish(sol, "structural")
            else:
                h.remove_edge(a, b)
    h = nx.Graph()
    h.add_nodes_from(g)
    h.add_edges_from(sorted(best))
    stats["pre_face"] = len(best)
    if mask & 8 and not stop and clock() < end and g.size() - len(best) >= 2:

        def forward(s):
            publish(s.edges, "face")
            return not stop

        h, _, stats["face"] = refine_incremental(
            g, h, start, end, observer=forward, clock=clock
        )
    assert edges(h) == best
    return h, (), stats
