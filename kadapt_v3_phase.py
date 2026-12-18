"""R15.19 frozen cost-aware selector, simple undirected unweighted graphs."""

import math, json
from pathlib import Path
from time import perf_counter_ns as clock
import networkx as nx
from kadapt_v3_portfolio import delta_start, edge, minor
import rustworkx as rx
from kadapt_v3_quality import boolean_check
from kadapt_v3_anytime import Snapshot, edges
from kadapt_v3_router import solve_routed

from kadapt_v3_selective import MODEL, predict, features


from kadapt_v3_protected import risk


def finish(g, order, sol, limit, cancel, publish, info):
    ids = {u: i for i, u in enumerate(g)}
    adj = [set() for _ in g]
    for u, v in sol:
        a, b = ids[u], ids[v]
        adj[a].add(b)
        adj[b].add(a)
    todo = [e for e in order if e not in sol]
    info.update(candidates=len(todo), processed=0, checks=0, polls=0)
    unit = 100000
    peak = 0
    i = 0
    last_gain = clock()
    initial = len(sol)
    while i < len(todo):
        now = clock()
        remaining = limit - now
        if cancel() or remaining < max(500000, 3 * unit, 2 * peak):
            break
        if (
            len(sol) > initial
            and now - last_gain > 35000000
            and (len(todo) - i) * unit > remaining
        ):
            break
        chunk = todo[i : i + 48]
        h, index = minor(adj, {ids[v] for e in chunk for v in e})
        end = i + len(chunk)
        while i < end:
            t = clock()
            info["polls"] += 1
            left = limit - t
            if cancel() or left < max(250000, 2 * peak, 3 * unit):
                info["remaining_ns"] = int((len(todo) - i) * unit)
                return
            batch = min(end - i, max(1, min(12, int(min(1200000, left / 8) / unit))))
            gain = False
            for e in todo[i : i + batch]:
                if cancel():
                    return
                i += 1
                u, v = map(ids.get, e)
                a, b = index[u], index[v]
                if not h.has_edge(a, b):
                    h.add_edge(a, b, None)
                    info["checks"] += 1
                    if not rx.is_planar(h):
                        h.remove_edge(a, b)
                        continue
                adj[u].add(v)
                adj[v].add(u)
                sol.add(e)
                publish(sol)
                gain = True
            now = clock()
            if gain:
                last_gain = now
            unit = max(1, 0.7 * unit + 0.3 * (now - t) / batch)
            peak = max(peak * 0.85, (now - t) / batch)
            info.update(
                processed=i, unit_ns=int(unit), remaining_ns=int((len(todo) - i) * unit)
            )


def solve_phase(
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
        if log and "first_gain_ns" not in stats:
            stats["first_gain_ns"] = clock() - start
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
    stats["setup_ns"] = clock() - start

    if not stop() and len(best) < m:
        est = predict(g)
        dist, ood, risks = risk(g)
        reserve = min(
            budget_ns // 4, int(1e6 * (min(12, dist * 6) + (14 if ood else 0)))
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
            if (
                idx == 1
                and mode == "delta"
                and not nx.is_bipartite(g)
                and n > 60
                and n <= 900
            ):
                reason = "duplicate"
            u = risks[mode]["uncertainty"]
            if (
                idx == 1
                and reason == "gain"
                and min(cost, est[mode + "_cost"]) <= min(40, 5 + 60 * u + 200 * gain)
                and not ood
                and (
                    (mode == "router" and est["delta_gain"] > 0.25 and n <= 100)
                    or (gain >= 0.08 and u >= 0.4)
                )
            ):
                reason = "probe"
                limit = min(deadline, clock() + int(1e6 * min(45, max(13, 2 * cost))))
            stats["decisions"].append([mode, reason, gain, cost, remaining])
            if reason in ("time", "gain", "duplicate"):
                continue
            t = clock()
            before = len(best)
            upper = None
            info = {}
            small = n <= 60 and m <= 200
            if mode == "router" and (small or nx.is_bipartite(g)):

                def forward(s):
                    publish(s.edges, "router")
                    return not stopped

                h, _, meta = solve_routed(
                    g,
                    max(0, limit - t),
                    seed=seed,
                    observer=forward,
                    cancelled=stop,
                )
                upper = meta.get("upper")
                kept = h.size()
                info.update(
                    route=meta["route"],
                    checks=meta.get("checks"),
                    processed_groups=meta.get("processed"),
                )
            else:
                if order is None:
                    order = sorted(edges(g))
                if mode == "dfs" or (mode == "router" and n > 900):
                    sol = dfs.copy()
                else:
                    sol, checks, _ = delta_start(g, order, seed, stop)
                    info["seed_checks"] = checks
                    if len(sol) <= len(dfs) and mode == "router":
                        sol = dfs.copy()
                info["seed_ns"] = clock() - t
                publish(sol, mode)
                if not stop():
                    finish(
                        g,
                        order,
                        sol,
                        limit,
                        lambda: stopped or cancelled(),
                        lambda x: publish(x, mode),
                        info,
                    )
                kept = len(sol)
            elapsed = clock() - t
            stats["runs"][mode] = dict(
                **info, ns=elapsed, kept=kept, gain=len(best) - before
            )
            if idx == 0:
                scale = min(3.0, max(0.65, elapsed / 1e6 / cost))
            if upper is not None and len(best) >= upper:
                break
    h = nx.Graph()
    h.add_nodes_from(g)
    h.add_edges_from(sorted(best))
    stats["winner"] = log[-1].phase
    return h, tuple(log), stats
