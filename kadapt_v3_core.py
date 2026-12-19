"""R15.02 research cores derived from V3-C. No refinement or product dispatch."""

import math
import time

import networkx as nx

from arastirma import delta, ldt

POLICIES = ("ldt_first", "delta_first", "block_adaptive")


def _route(block, policy, until):
    if policy != "block_adaptive":
        return policy, None
    # LDT enumerates one diamond per pair of common neighbours of a base.
    # Stop counting once the experimental threshold is reached.
    count = 0
    for a, b in block.edges:
        if time.monotonic() >= until:
            return "forest", None
        count += math.comb(len(block[a].keys() & block[b].keys()), 2)
        if count >= 6 * len(block.edges):
            return "delta_first", count
    return "ldt_first", count


def solve(g, deadline, policy="block_adaptive", *, seed=0, limit=100):
    """Absolute monotonic deadline in seconds. Unweighted, mutually sortable labels.

    limit applies to each block's search rounds/tests, excluding completion.
    All mandatory validations count towards elapsed time. Deadline is soft.
    """
    if policy not in POLICIES or not math.isfinite(deadline):
        raise ValueError("Unknown core or nonfinite deadline")
    if type(limit) is not int or limit < 1:
        raise ValueError("Expected a positive iteration limit")
    if g.is_directed() or g.is_multigraph() or nx.number_of_selfloops(g):
        raise ValueError("Simple undirected graph required")
    try:
        sorted(g)
    except TypeError as exc:
        raise ValueError("Node labels must be mutually sortable") from exc

    counts = {"classify": 0, "ldt_first": 0, "delta_first": 0, "final": 0}

    def oracle(key):
        def check(graph):
            counts[key] += 1
            return nx.check_planarity(graph)

        return check

    result = nx.Graph()
    result.add_nodes_from(g)
    pending = []
    for group in nx.biconnected_component_edges(g):
        block = nx.Graph()
        block.add_edges_from(sorted(tuple(sorted(e)) for e in group))
        if len(block) <= 4 or oracle("classify")(block)[0]:
            result.add_edges_from(block.edges)
        else:
            pending.append(block)

    pending.sort(key=lambda h: (-len(h.edges), sorted(h)))
    remaining = sum(len(h.edges) for h in pending)
    trace = []
    for block in pending:
        m = len(block.edges)
        now = time.monotonic()
        until = now + max(0, deadline - now) * m / remaining
        remaining -= m
        route, diamonds = _route(block, policy, until)
        if time.monotonic() >= until or route == "forest":
            route = "forest"
            candidate = nx.minimum_spanning_tree(block)
            info = {"iterations": 0}
        elif route == "ldt_first":
            candidate, info = ldt(block, until, limit, planarity_check=oracle(route))
        else:
            candidate, info = delta(
                block, until, limit, seed=seed, planarity_check=oracle(route)
            )
        result.add_edges_from(candidate.edges)
        trace.append(
            {
                "m": m,
                "route": route,
                "diamond_lower_bound": diamonds,
                "iterations": info["iterations"],
                "kept": len(candidate.edges),
            }
        )

    if (
        set(result) != set(g)
        or any(not g.has_edge(*e) for e in result.edges)
        or not oracle("final")(result)[0]
    ):
        raise RuntimeError("Invalid planar subgraph")
    return result, {"counts": counts, "blocks": trace}
