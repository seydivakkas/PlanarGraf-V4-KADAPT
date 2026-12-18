"""R15.20 unweighted simple graphs with comparable labels. Soft wall clock."""

from time import perf_counter_ns as clock
import heapq, random, math
import networkx as nx
import rustworkx as rx
from kadapt_v3_anytime import edges, Snapshot
from kadapt_v3_router import minor, solve_routed
from kadapt_v3_structural import edge


from kadapt_v3_quality import boolean_check


def groups(g, order, seed, publish):
    # Reproduce the 100 group tests of the reference before single-edge completion.
    best = set(edges(nx.minimum_spanning_tree(g)))
    rng = random.Random(seed)
    ids = {v: i for i, v in enumerate(g)}
    checks = rounds = 0
    while checks < 100 and len(best) < len(order):
        items = order.copy()
        if rounds:
            rng.shuffle(items)
        rounds += 1
        h = rx.PyGraph(multigraph=False)
        h.add_nodes_from(list(g))
        current = set()
        serial = 0
        q = [(-len(items), 0, items)]
        while q and checks < 100:
            _, _, chunk = heapq.heappop(q)
            for u, v in chunk:
                h.add_edge(ids[u], ids[v], None)
            checks += 1
            if rx.is_planar(h):
                current.update(chunk)
            else:
                for u, v in chunk:
                    h.remove_edge(ids[u], ids[v])
                if len(chunk) > 1:
                    mid = len(chunk) // 2
                    for part in (chunk[:mid], chunk[mid:]):
                        serial += 1
                        heapq.heappush(q, (-len(chunk), serial, part))
            if len(current) > len(best):
                publish(current)
            yield None
        if len(current) > len(best):
            best = current
    return best


def search(g, order, base, seed, mode, publish):
    sol = base.copy() if mode == "dfs" else (yield from groups(g, order, seed, publish))
    publish(sol)
    yield None
    ids = {u: i for i, u in enumerate(g)}
    adj = [set() for _ in g]
    for u, v in sol:
        a, b = ids[u], ids[v]
        adj[a].add(b)
        adj[b].add(a)
    todo = [e for e in order if e not in sol]
    checks = 0
    for i in range(0, len(todo), 48):

        chunk = todo[i : i + 48]
        h, index = minor(adj, {ids[v] for e in chunk for v in e})
        for e in chunk:
            yield None
            u, v = map(ids.get, e)
            a, b = index[u], index[v]
            if not h.has_edge(a, b):
                h.add_edge(a, b, None)
                checks += 1
                if not rx.is_planar(h):
                    h.remove_edge(a, b)
                    continue
            adj[u].add(v)
            adj[v].add(u)
            sol.add(e)
            publish(sol)
    return


def solve_race(
    g,
    budget_ns=250000000,
    *,
    seed=0,
    observer=None,
    cancelled=lambda: False,
    policy="race"
):
    start = clock()
    if (
        type(budget_ns) != int
        or budget_ns < 0
        or policy not in ("race", "dfs", "seeded")
        or g.is_directed()
        or g.is_multigraph()
        or nx.number_of_selfloops(g)
    ):
        raise ValueError("invalid input")
    n, m = len(g), g.size()
    end = start + budget_ns - min(budget_ns, 10000000 + 2200 * m + 1500 * n)
    log = []
    stats = {"runs": {}}
    stopped = False
    best = frozenset()

    def publish(sol, mode):
        nonlocal best, stopped
        if stopped or (log and len(sol) <= len(best)):
            return
        best = frozenset(sol)
        snap = Snapshot(clock() - start, mode, best)
        log[:] = [snap]
        stopped = observer is not None and observer(snap) is False

    if (
        clock() < end
        and not cancelled()
        and m <= max(1, 3 * n - 6)
        and boolean_check(g)[0]
    ):
        publish(edges(g), "planar")
        stats["winner"] = "planar"
        return g.copy(), tuple(log), stats
    base = {edge(a, b) for a, b in nx.dfs_edges(g)}
    publish(base, "forest")
    if not stopped and not cancelled() and clock() < end and len(best) < m:
        order = sorted(edges(g))
        modes = ["dfs", "seeded"] if policy == "race" else [policy]
        if seed % 2:
            modes.reverse()

        def stream(mode):
            info = stats["runs"][mode]

            def save(sol):
                info["kept"] = max(info["kept"], len(sol))
                publish(sol, mode)

            return search(g, order, base, seed, mode, save)

        streams = {}
        for k in modes:
            stats["runs"][k] = dict(kept=len(base), steps=0, ns=0, done=False)
            streams[k] = stream(k)

        def advance(k, until):
            info = stats["runs"][k]
            t = clock()
            while (
                not info["done"] and not stopped and not cancelled() and clock() < until
            ):
                try:
                    next(streams[k])
                except StopIteration:
                    info["done"] = True
                info["steps"] += 1
            info["ns"] += clock() - t

        allowance = max(0, min((end - clock()) // 6, 35000000, 1000000 + 16000 * m))
        stats["slice_ns"] = allowance
        if policy == "race":
            for k in modes:
                advance(k, min(end, clock() + allowance))
                info = stats["runs"][k]
                info.update(
                    trial_ns=info["ns"],
                    trial_kept=info["kept"],
                    trial_steps=info["steps"],
                )
                info["rate"] = (info["kept"] - len(base)) * 1e6 / max(1, info["ns"])

        def score(k):
            v = stats["runs"][k]
            return v["kept"], v.get("rate", 0), k == "seeded"

        chosen = max(modes, key=score)
        stats["selected"] = chosen
        advance(chosen, end)
        other = [k for k in modes if k != chosen]
        if (
            other
            and not stats["runs"][other[0]]["done"]
            and stats["runs"][chosen]["done"]
            and stats["runs"][other[0]]["kept"] >= len(best) - 2
        ):
            advance(other[0], end)
        streams.clear()
    h = nx.Graph()
    h.add_nodes_from(g)
    h.add_edges_from(sorted(best))
    stats["winner"] = log[-1].phase
    return h, tuple(log), stats
