"""R15.16 frozen cost-aware selector, simple undirected unweighted graphs."""

import math, json
from pathlib import Path
from time import perf_counter_ns as clock
import networkx as nx
from kadapt_v3_portfolio import complete, delta_start, edge
from kadapt_v3_quality import boolean_check
from kadapt_v3_anytime import Snapshot, edges
from kadapt_v3_router import solve_routed

MODEL = json.loads(Path(__file__).with_name("r1516_model.json").read_text())


def features(g):
    n, m = len(g), g.size()
    mean = 2 * m / n
    cv = math.sqrt(sum((d - mean) ** 2 for _, d in g.degree()) / n) / mean
    return [
        math.log(n),
        math.log(m),
        math.log1p(cv),
        sum(d <= 2 for _, d in g.degree()) / n,
        1.5 * int(nx.is_bipartite(g)),
    ]


def predict(g):
    x = features(g)
    rows = sorted(((math.dist(x, f), r) for f, r in MODEL), key=lambda p: p[0])
    estimates = {}
    for mode in ["router", "delta", "dfs"]:
        for suffix in ["gain", "cost"]:
            k = mode + "_" + suffix
            nearest = [(1 / (0.02 + d * d), r[k]) for d, r in rows if k in r][:5]
            if suffix == "cost":
                estimates[k] = math.exp(
                    sum(w * math.log(max(0.001, v)) for w, v in nearest)
                    / sum(w for w, v in nearest)
                )
            else:
                estimates[k] = sum(w * v for w, v in nearest) / sum(
                    w for w, v in nearest
                )
    return estimates


def solve_selective(
    g, budget_ns=250000000, *, seed=0, observer=None, cancelled=lambda: False
):
    start = clock()
    if (
        type(budget_ns) != int
        or budget_ns < 0
        or g.is_directed()
        or g.is_multigraph()
        or nx.number_of_selfloops(g)
    ):
        raise ValueError("invalid input")
    n, m = len(g), g.size()
    deadline = start + budget_ns - min(budget_ns // 10, 10000000) - 1700 * n - 2200 * m
    stats = {"runs": {}, "decisions": []}
    log = []
    best = frozenset()
    stopped = False

    def publish(sol, source):
        nonlocal best, stopped
        if log and len(sol) <= len(best):
            return
        best = frozenset(sol)
        snap = Snapshot(clock() - start, source, best)
        log[:] = [snap]
        stopped = observer is not None and observer(snap) is False

    def stop():
        return stopped or cancelled() or clock() >= deadline

    if not stop() and m <= max(1, 3 * n - 6) and boolean_check(g)[0]:
        publish(edges(g), "planar")
        stats["winner"] = "planar"
        return g.copy(), tuple(log), stats
    dfs = {edge(u, v) for u, v in nx.dfs_edges(g)}
    publish(dfs, "forest")
    if not stop() and len(best) < m:
        est = predict(g)
        stats["estimates"] = est
        # Positive gain is conditional on choosing this branch over the other one.
        first = "delta" if est["delta_gain"] > est["router_gain"] + 0.15 else "router"
        seq = [first, "router" if first == "delta" else "delta", "dfs"]
        scale = 1.0
        order = None
        for idx, mode in enumerate(seq):
            if stop() or len(best) == m:
                break
            gain = est[mode + "_gain"]
            cost = est[mode + "_cost"] * scale
            remaining = (deadline - clock()) / 1e6
            reason = (
                "primary"
                if idx == 0
                else (
                    "time"
                    if remaining < 1.35 * cost
                    else "gain" if gain < max(0.14, 0.025 * cost) else "run"
                )
            )
            stats["decisions"].append([mode, reason, gain, cost, remaining])
            if reason in ("time", "gain"):
                continue
            t = clock()
            before = len(best)
            upper = None
            if mode == "router":

                def forward(s):
                    publish(s.edges, "router")
                    return not stopped

                h, _, meta = solve_routed(
                    g,
                    max(0, deadline - t),
                    seed=seed,
                    observer=forward,
                    cancelled=cancelled,
                )
                upper = meta.get("upper")
                kept = h.size()
            else:
                if order is None:
                    order = sorted(edges(g))
                sol = (
                    dfs.copy()
                    if mode == "dfs"
                    else delta_start(g, order, seed, stop)[0]
                )
                publish(sol, mode)
                complete(g, order, sol, stop, lambda x: publish(x, mode))
                kept = len(sol)
            elapsed = clock() - t
            stats["runs"][mode] = dict(ns=elapsed, kept=kept, gain=len(best) - before)
            if idx == 0:
                scale = min(3.0, max(0.65, elapsed / 1e6 / cost))
            if upper is not None and len(best) >= upper:
                break
    h = nx.Graph()
    h.add_nodes_from(g)
    h.add_edges_from(sorted(best))
    stats["winner"] = log[-1].phase
    return h, tuple(log), stats
