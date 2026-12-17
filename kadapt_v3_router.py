"""R15.14 experimental router for unweighted simple graphs with comparable labels."""

from time import perf_counter_ns as clock
import networkx as nx
import rustworkx as rx
from kadapt_v3_structural import reduce_paths
from kadapt_v3_instant import solve_instant, forest, budget
from kadapt_v3_anytime import Snapshot


def minor(adjacency, terminals):
    # Only nonterminals may be peeled or suppressed. Parallel edges reduce to one.
    adj = {i: v.copy() for i, v in enumerate(adjacency) if v or i in terminals}
    stack = [i for i, v in adj.items() if len(v) < 3 and i not in terminals]
    while stack:
        i = stack.pop()
        if i not in adj:
            continue
        links = adj.pop(i)
        for u in links:
            adj[u].remove(i)
        if len(links) == 2:
            a, b = links
            adj[a].add(b)
            adj[b].add(a)
        for u in links:
            if len(adj[u]) < 3 and u not in terminals:
                stack.append(u)
    graph = rx.PyGraph(multigraph=False)
    ids = dict(zip(adj, graph.add_nodes_from(list(adj))))
    graph.add_edges_from_no_data(
        [(ids[u], ids[v]) for u in adj for v in adj[u] if u < v]
    )
    return graph, ids


def solve_routed(g, budget_ns=None, *, seed=0, observer=None, cancelled=lambda: False):
    start = clock()
    n = len(g)
    m = g.size()
    if budget_ns is None:
        budget_ns = budget(n, m)
    if type(budget_ns) != int or budget_ns < 0:
        raise ValueError("Invalid budget")
    if g.is_directed() or g.is_multigraph() or nx.number_of_selfloops(g):
        raise ValueError("Simple undirected graph required")
    end = start + budget_ns
    small = n <= 60 and m <= 200
    if small or not nx.is_bipartite(g):
        h, t, d = solve_instant(
            g, max(0, end - clock()), seed=seed, observer=observer, cancelled=cancelled
        )
        d["route"] = "small" if small else "general"
        return h, t, d
    stats = dict(
        route="structural", checks=0, bridges=0, implied=0, batches=0, complete=False
    )
    trace = []
    stopped = False
    best = frozenset()

    def publish(sol, phase):
        nonlocal stopped, best
        if trace and len(sol) <= len(best):
            return
        best = frozenset(sol)
        snap = Snapshot(clock() - start, phase, best)
        trace[:] = [snap]
        stopped = observer is not None and observer(snap) is False

    reserve = 220000 + n * 1500 + m * 1650

    def done():
        return stopped or cancelled() or clock() >= end - reserve

    publish(forest(g), "forest")
    if not done():
        fixed, groups, upper = reduce_paths(g)
        stats.update(upper=upper, fixed=len(fixed), bundles=len(groups))
        sol = set(fixed)
        publish(sol, "fixed")
        t0 = clock()
        nodes = sorted({v for e in groups for v in e})
        ix = {u: i for i, u in enumerate(nodes)}
        degree = [0] * len(nodes)
        items = []
        for (a, b), es in groups.items():
            u, v = ix[a], ix[b]
            degree[u] += 1
            degree[v] += 1
            items.append((u, v, es))
        order = sorted(
            (-len(es), -degree[u] * degree[v], u, v, es) for u, v, es in items
        )
        stats["order_ns"] = clock() - t0
        par = list(range(len(nodes)))

        def root(u):
            while par[u] != u:
                par[u] = par[par[u]]
                u = par[u]
            return u

        adj = [set() for _ in nodes]
        count = 0
        for i in range(0, len(order), 48):
            if done() or len(best) >= upper:
                break
            chunk = order[i : i + 48]
            graph, ids = minor(adj, {x for _, _, u, v, _ in chunk for x in (u, v)})
            stats["batches"] += 1
            for _, _, u, v, es in chunk:
                if done() or len(best) >= upper:
                    break
                count += 1
                a, b = ids[u], ids[v]
                ru, rv = root(u), root(v)
                if graph.has_edge(a, b):
                    stats["implied"] += 1
                else:
                    graph.add_edge(a, b, None)
                    if ru != rv:
                        par[ru] = rv
                        stats["bridges"] += 1
                    else:
                        stats["checks"] += 1
                        if not rx.is_planar(graph):
                            graph.remove_edge(a, b)
                            continue
                adj[u].add(v)
                adj[v].add(u)
                sol.update(es)
                publish(sol, "conflict")
        stats.update(
            complete=count == len(order) or len(best) >= upper, processed=count
        )
    h = nx.Graph()
    h.add_nodes_from(g)
    h.add_edges_from(sorted(best))
    return h, tuple(trace), stats
