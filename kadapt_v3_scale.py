"""R15.22: sorted S3 paths, incremental forest certificate, ordered batch rollback."""

import ctypes as ct
from pathlib import Path
import sys
from time import perf_counter_ns as clock
import networkx as nx
import rustworkx as rx
from kadapt_v3_structural import reduce_paths
from kadapt_v3_ablation import subset
from kadapt_v3_anytime import Snapshot, edges

plan = ct.CDLL(
    str(
        Path(__file__).with_name(
            "scale22.dll" if sys.platform == "win32" else "scale22.so"
        )
    )
).plan
plan.argtypes = [ct.c_int, ct.c_int, ct.POINTER(ct.c_int), ct.POINTER(ct.c_int)]
plan.restype = ct.c_int


def solve_scale(
    g, budget_ns=250000000, *, seed=0, observer=None, policy="scale", batch=32
):
    start = clock()
    if (
        policy not in ("scale", "batch", "single")
        or g.is_directed()
        or g.is_multigraph()
        or nx.number_of_selfloops(g)
        or budget_ns < 0
        or batch < 1
    ):
        raise ValueError()
    n, m = len(g), g.size()
    if policy == "scale" and (n > 300 or m > 650):
        h, t, s = subset(
            g,
            mask=3,
            seed=seed,
            observer=observer,
            budget_ns=max(0, budget_ns - (clock() - start)),
        )
        s["route"] = "P3"
        return h, t, s
    end = start + budget_ns - 12000000 - 1700 * n - 2200 * m
    stats = dict(
        route="native",
        checks=0,
        bridges=0,
        rejected=0,
        accepted=0,
        rollback=0,
        winner="forest",
    )
    best = frozenset()
    trace = []
    halt = False

    def publish(sol, phase):
        nonlocal best, halt
        if halt or (trace and len(sol) <= len(best)):
            return
        best = frozenset(sol)
        snap = Snapshot(clock() - start, phase, best)
        trace[:] = [snap]
        stats["winner"] = phase
        halt = observer is not None and observer(snap) is False

    publish({tuple(sorted(e)) for e in nx.dfs_edges(g)}, "forest")
    if not halt and clock() < end and len(best) < m:
        sol, groups, _ = reduce_paths(g)
        keys = sorted(groups)
        ids = {u: i for i, u in enumerate(g)}
        k = len(keys)
        raw = (ct.c_int * (3 * k))(
            *(x for u, v in keys for x in (ids[u], ids[v], len(groups[u, v])))
        )
        out = (ct.c_int * k)()
        if plan(n, k, raw, out):
            raise RuntimeError("native plan failed")
        h = rx.PyGraph(multigraph=False)
        h.add_nodes_from(list(g))
        todo = []
        for i in out:
            e = keys[~i if i < 0 else i]
            a, b = map(ids.get, e)
            if i < 0:
                h.add_edge(a, b, None)
                sol.update(groups[e])
                stats["bridges"] += 1
            else:
                todo.append((a, b, e))
        publish(sol, "backbone")
        stats.update(candidates=len(todo), setup_ns=clock() - start)

        def attempt(part):
            if halt or clock() >= end:
                return
            h.add_edges_from_no_data([(a, b) for a, b, e in part])
            stats["checks"] += 1
            if rx.is_planar(h):
                for a, b, e in part:
                    sol.update(groups[e])
                stats["accepted"] += len(part)
                publish(sol, "insert")
            else:
                for a, b, e in part:
                    h.remove_edge(a, b)
                if len(part) == 1:
                    stats["rejected"] += 1
                else:
                    stats["rollback"] += 1
                    j = len(part) // 2
                    attempt(part[:j])
                    attempt(part[j:])

        i = 0
        size = 1 if policy == "single" else batch
        while i < len(todo) and not halt and clock() < end:
            chunk = todo[i : i + size]
            prior = stats["rejected"]
            attempt(chunk)
            i += len(chunk)
            if policy != "single":
                size = (
                    max(1, size // 2)
                    if stats["rejected"] > prior
                    else min(batch, size * 2)
                )
        stats["complete"] = stats["accepted"] + stats["rejected"] == len(todo)
    h = nx.Graph()
    h.add_nodes_from(g)
    h.add_edges_from(sorted(best))
    return h, tuple(trace), stats
