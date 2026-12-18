"""R15.17 frozen cost-aware selector, simple undirected unweighted graphs."""

import math, json
from pathlib import Path
from time import perf_counter_ns as clock
import networkx as nx
from kadapt_v3_portfolio import complete, delta_start, edge
from kadapt_v3_quality import boolean_check
from kadapt_v3_anytime import Snapshot, edges
from kadapt_v3_router import solve_routed

from kadapt_v3_selective import MODEL, predict, features


def risk(g):
    x = features(g)
    near = sorted([(math.dist(x, f), r) for f, r in MODEL], key=lambda a: a[0])[:5]
    dist = near[0][0]
    ood = dist > 0.75 or x[0] > max(f[0] for f, _ in MODEL)
    result = {}
    for k in ["router", "delta", "dfs"]:
        costs = [r[k + "_cost"] for _, r in near if k + "_cost" in r]
        gains = [r[k + "_gain"] for _, r in near if k + "_gain" in r]
        spread = (max(gains) - min(gains)) if gains else 1
        result[k] = dict(
            uncertainty=min(1, dist + 0.15 * spread + (5 - len(gains)) / 5),
            high=max(costs, default=250),
        )
    return dist, ood, result


def solve_protected(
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
        return stopped or cancelled() or clock() >= limit

    limit = deadline
    if not stop() and m <= max(1, 3 * n - 6) and boolean_check(g)[0]:
        publish(edges(g), "planar")
        stats["winner"] = "planar"
        return g.copy(), tuple(log), stats
    dfs = {edge(u, v) for u, v in nx.dfs_edges(g)}
    publish(dfs, "forest")
    if not stop() and len(best) < m:
        est = predict(g)
        dist, ood, risks = risk(g)
        reserve = min(
            budget_ns // 4, int(1e6 * (min(25, dist * 10) + (15 if ood else 0)))
        )
        deadline -= reserve
        limit = deadline
        stats.update(
            estimates=est, distance=dist, ood=ood, risks=risks, extra_reserve_ns=reserve
        )
        # Positive gain is conditional on choosing this branch over the other one.
        first = "delta" if est["delta_gain"] > est["router_gain"] + 0.15 else "router"
        seq = [first, "router" if first == "delta" else "delta", "dfs"]
        scale = 1.0
        order = None
        for idx, mode in enumerate(seq):
            limit = deadline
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
            u = risks[mode]["uncertainty"]
            if (
                idx == 1
                and reason == "gain"
                and min(cost, est[mode + "_cost"]) <= min(40, 5 + 60 * u + 200 * gain)
                and not ood
            ):
                reason = "probe"
                limit = min(deadline, clock() + int(1e6 * min(45, max(8, 2 * cost))))
            if idx == 0:
                allowance = max(12, 3 * cost, 1.35 * risks[mode]["high"])
                if ood:
                    allowance = min(180, max(allowance, 0.72 * remaining))
                limit = min(deadline, clock() + int(allowance * 1e6))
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
                    max(0, limit - t),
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
