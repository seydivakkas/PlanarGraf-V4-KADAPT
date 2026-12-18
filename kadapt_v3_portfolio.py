"""R15.15 unweighted simple graphs with comparable labels. Soft wall clock."""

from time import perf_counter_ns as clock
import heapq, random, math
import networkx as nx
import rustworkx as rx
from kadapt_v3_anytime import edges, Snapshot
from kadapt_v3_router import minor, solve_routed
from kadapt_v3_structural import edge


def priority(g):
    n = len(g)
    density = nx.density(g)
    mean = density * (n - 1)
    cv = (
        math.sqrt(sum((d - mean) ** 2 for _, d in g.degree()) / n) / mean
        if mean
        else 0.0
    )
    return density, cv, density >= 0.03 and cv <= 1.65


def delta_start(g, order, seed, stop):
    # Reproduce the 100 group tests of the reference before single-edge completion.
    best = set(edges(nx.minimum_spanning_tree(g)))
    rng = random.Random(seed)
    ids = {v: i for i, v in enumerate(g)}
    checks = rounds = 0
    while checks < 100 and len(best) < len(order) and not stop():
        items = order.copy()
        if rounds:
            rng.shuffle(items)
        rounds += 1
        h = rx.PyGraph(multigraph=False)
        h.add_nodes_from(list(g))
        current = set()
        serial = 0
        q = [(-len(items), 0, items)]
        while q and checks < 100 and not stop():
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
            best = current
    return best, checks, checks == 100 or len(best) == len(order)


def complete(g, order, sol, stop, publish):
    ids = {u: i for i, u in enumerate(g)}
    adj = [set() for _ in g]
    for u, v in sol:
        a, b = ids[u], ids[v]
        adj[a].add(b)
        adj[b].add(a)
    todo = [e for e in order if e not in sol]
    checks = 0
    for i in range(0, len(todo), 48):
        if stop():
            return False, checks
        chunk = todo[i : i + 48]
        h, index = minor(adj, {ids[v] for e in chunk for v in e})
        for e in chunk:
            if stop():
                return False, checks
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
    return True, checks


def solve_portfolio(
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
            and deadline - clock() < stats["runs"]["delta"]["ns"] * 0.85
        ):
            break
    h = nx.Graph()
    h.add_nodes_from(g)
    h.add_edges_from(sorted(best))
    stats["winner"] = trace[-1].phase
    return h, tuple(trace), stats
