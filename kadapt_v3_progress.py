"""R15.18 frozen cost-aware selector, simple undirected unweighted graphs."""

import math, json
from pathlib import Path
from time import perf_counter_ns as clock
import networkx as nx
from kadapt_v3_portfolio import complete, delta_start, edge
from kadapt_v3_quality import boolean_check
from kadapt_v3_anytime import Snapshot, edges
from kadapt_v3_router import solve_routed

from kadapt_v3_selective import MODEL, predict, features


from kadapt_v3_protected import risk


def solve_progress(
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
        reserve = min(budget_ns // 4, int(1e6 * (min(9, dist * 4) + (6 if ood else 0))))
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
                and (
                    (mode == "router" and est["delta_gain"] > 0.25 and n <= 100)
                    or (gain >= 0.06 and u >= 0.4)
                )
            ):
                reason = "probe"
                limit = min(deadline, clock() + int(1e6 * min(45, max(8, 2 * cost))))
            stats["decisions"].append([mode, reason, gain, cost, remaining])
            if reason in ("time", "gain"):
                continue
            t = clock()
            before = len(best)
            upper = None
            # Sample the incumbent at soft checkpoints. The hard limit always wins.
            checkpoint = t + int(max(15, min(100, 1.5 * cost)) * 1e6)
            last = t
            score = before

            def exhausted():
                nonlocal checkpoint, last, score
                if stop():
                    return True
                now = clock()
                if idx or now < checkpoint:
                    return False
                rate = (len(best) - score) * 1e6 / max(1, now - last)
                gap = max(0, min(m, max(1, 3 * n - 6)) - len(best))
                eta = gap / rate if rate else None
                available = max(0, (deadline - now) / 1e6)
                extend = min(available, max(12, min(50, eta))) if rate and gap else 0
                stats.setdefault("windows", []).append(
                    [round((now - start) / 1e6, 3), rate, gap, eta, extend]
                )
                score, last = len(best), now
                checkpoint = now + int(extend * 1e6)
                return not extend

            if mode == "router":

                def forward(s):
                    publish(s.edges, "router")
                    return not stopped

                h, _, meta = solve_routed(
                    g,
                    max(0, limit - t),
                    seed=seed,
                    observer=forward,
                    cancelled=exhausted,
                )
                upper = meta.get("upper")
                kept = h.size()
            else:
                if order is None:
                    order = sorted(edges(g))
                sol = (
                    dfs.copy()
                    if mode == "dfs"
                    else delta_start(g, order, seed, exhausted)[0]
                )
                publish(sol, mode)
                complete(g, order, sol, exhausted, lambda x: publish(x, mode))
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
