"""R15.23: sorted S3 paths, incremental forest certificate, ordered batch rollback."""

import ctypes as ct
from time import perf_counter_ns as clock
import networkx as nx
import rustworkx as rx
from kadapt_v3_structural import reduce_paths
from kadapt_v3_ablation import subset
from kadapt_v3_anytime import Snapshot, edges

from kadapt_v3_scale import plan


def contours(h):
    """One boundary walk per nontrivial tree, using consecutive directed arcs."""
    adj = [list(h.neighbors(u)) for u in h.node_indices()]
    walks = []
    seen = set()
    for u, neighbors in enumerate(adj):
        if u in seen or not neighbors:
            continue
        seen.add(u)
        walk = [u]
        stack = [(u, iter(neighbors))]
        while stack:
            a, it = stack[-1]
            b = next(it, None)
            if b is None:
                stack.pop()
                if stack:
                    walk.append(stack[-1][0])
            elif b not in seen:
                seen.add(b)
                walk.append(b)
                stack.append((b, iter(adj[b])))
        walks.append(walk[:-1])
    return walks


def insert_face(faces, a, b):
    for i, w in enumerate(faces):
        if a in w and b in w:
            x, y = sorted((w.index(a), w.index(b)))
            faces[i] = w[x : y + 1]
            faces.append(w[y:] + w[: x + 1])
            return True
    return False


def solve_adaptive(
    g, budget_ns=250000000, *, seed=0, observer=None, policy="adaptive", batch=32
):
    start = clock()
    if (
        policy not in ("adaptive", "no_face", "no_guard")
        or g.is_directed()
        or g.is_multigraph()
        or nx.number_of_selfloops(g)
        or budget_ns < 0
        or batch < 1
    ):
        raise ValueError()
    n, m = len(g), g.size()
    if policy != "no_guard" and n >= 300 and m >= 2 * n and nx.is_bipartite(g):
        h, t, s = subset(
            g,
            mask=3,
            seed=seed,
            observer=observer,
            budget_ns=max(0, budget_ns - (clock() - start)),
        )
        s["route"] = "P3"
        return h, t, s
    end = start + budget_ns - 16000000 - 1700 * n - 2200 * m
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

        faces = contours(h) if policy != "no_face" and todo else []
        stats.update(
            local=0, failed_ns=0, undo_ns=0, groups=0, hits=0, singles=0, switches=0
        )
        unit = 0.0
        penalty = 0.0

        def attempt(part):
            nonlocal faces, unit, penalty
            t = clock()
            if halt or t >= end:
                return
            # Certify a prefix in the current embedding. Invalidate on a re-embedding.
            if faces:
                count = 0
                for a, b, e in part:
                    if not insert_face(faces, a, b):
                        break
                    h.add_edge(a, b, None)
                    sol.update(groups[e])
                    count += 1
                if count:
                    stats["local"] += count
                    stats["accepted"] += count
                    publish(sol, "face")
                    part = part[count:]
                    t = clock()
                    if not part or halt or t >= end:
                        return
            many = len(part) > 1
            if many:
                stats["groups"] += 1
            h.add_edges_from_no_data([(a, b) for a, b, e in part])
            stats["checks"] += 1
            ok = rx.is_planar(h)
            elapsed = clock() - t
            if not many:
                unit = elapsed if not unit else 0.8 * unit + 0.2 * elapsed
            if ok:
                if many:
                    stats["hits"] += 1
                faces = []
                for a, b, e in part:
                    sol.update(groups[e])
                stats["accepted"] += len(part)
                publish(sol, "insert")
                return
            u = clock()
            for a, b, e in part:
                h.remove_edge(a, b)
            undo = clock() - u
            if not many:
                stats["rejected"] += 1
                return
            stats["rollback"] += 1
            stats["undo_ns"] += undo
            stats["failed_ns"] += elapsed + undo
            penalty = (
                elapsed + undo
                if not penalty
                else 0.8 * penalty + 0.2 * (elapsed + undo)
            )
            j = len(part) // 2
            attempt(part[:j])
            attempt(part[j:])

        i = 0
        size = batch
        rate = 1.0
        while i < len(todo) and not halt and clock() < end:
            chunk = todo[i : i + size]
            old = stats["accepted"]
            attempt(chunk)
            i += len(chunk)
            hit = (stats["accepted"] - old) / len(chunk)
            rate = 0.65 * rate + 0.35 * hit
            if size == 1:
                stats["singles"] += 1
            prior = size
            if rate < 0.52 or (unit and penalty > 1.5 * unit and rate < 0.75):
                size = 1
            elif hit == 1 and rate >= 0.72:
                size = min(batch, size * 2)
            elif hit < 1:
                size = max(1, size // 2)
            if size == 1 and prior != 1:
                stats["switches"] += 1
        stats.update(
            group_rate=stats["hits"] / stats["groups"] if stats["groups"] else None,
            rollback_est_ns=int(penalty),
            complete=stats["accepted"] + stats["rejected"] == len(todo),
        )
    h = nx.Graph()
    h.add_nodes_from(g)
    h.add_edges_from(sorted(best))
    return h, tuple(trace), stats
