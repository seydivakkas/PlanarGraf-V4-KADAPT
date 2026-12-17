"""Optional post-search certificates for unweighted simple undirected MPS.
Labels must be sortable JSON scalars. Proof generation uses a soft wall budget.
"""

from time import perf_counter_ns
import networkx as nx
from kadapt_v3_quality import solve_quality
from kadapt_v3_anytime import edges


def validate(g, h):
    for graph in (g, h):
        if (
            graph.is_directed()
            or graph.is_multigraph()
            or nx.number_of_selfloops(graph)
        ):
            raise ValueError("Simple undirected graphs required")
    if set(g) != set(h) or not edges(h) <= edges(g) or not nx.check_planarity(h)[0]:
        raise ValueError("Invalid incumbent")


def bound(block):
    n = len(block)
    if n < 3:
        return len(block.edges)
    return min(len(block.edges), (2 * n - 4 if nx.is_bipartite(block) else 3 * n - 6))


def prove(g, h, budget_ns):
    """Build a packing. On timeout discard incomplete blocks, never the solution."""
    if type(budget_ns) != int or budget_ns < 0:
        raise ValueError("Invalid proof budget")
    until = perf_counter_ns() + budget_ns - min(budget_ns // 10, 500_000)
    try:
        import rustworkx
        from kadapt_v3_quality import boolean_check as probe
    except ImportError:
        probe = nx.check_planarity

    def poll():
        if perf_counter_ns() >= until:
            raise TimeoutError

    try:
        poll()
        validate(g, h)
        poll()
        parts = []
        pending = []
        upper = 0
        for group in nx.biconnected_component_edges(g):
            poll()
            block = nx.Graph(group)
            cap = bound(block)
            upper += cap
            witnesses = []
            parts.append(dict(block=sorted(edges(block)), packing=witnesses))
            kept = sum(h.has_edge(*e) for e in block.edges)
            if cap > kept:
                pending.append((block, cap, kept, witnesses))
        solution = sorted(edges(h))
        poll()
    except TimeoutError:
        return dict(status="timeout")

    expired = False
    try:
        for block, cap, kept, witnesses in pending:
            remaining = block.copy()
            while cap > kept:
                poll()
                if probe(remaining)[0]:
                    break
                # Shrink a nonplanar subgraph. Every packing member forces
                # at least one distinct deletion, regardless of minimality.
                w = remaining.copy()
                for e in list(w.edges):
                    if perf_counter_ns() >= until:
                        break
                    w.remove_edge(*e)
                    if probe(w)[0]:
                        w.add_edge(*e)
                witnesses.append(sorted(edges(w)))
                remaining.remove_edges_from(w.edges)
                old = cap
                cap = min(cap, len(block.edges) - len(witnesses))
                upper -= old - cap
        poll()
    except TimeoutError:
        expired = True
    lower = len(solution)
    return dict(
        status="optimal" if upper == lower else "bounded",
        lower=lower,
        upper=upper,
        gap=upper - lower,
        parts=parts,
        solution=solution,
        expired=expired,
    )


def verify(g, h, cert):
    """Replay using an arbitrary partition into edge-disjoint subgraphs."""
    validate(g, h)
    source = edges(g)

    def read(seq):
        es = frozenset(tuple(e) for e in seq)
        if len(seq) != len(es) or not es <= source:
            raise ValueError("Invalid edge list")
        return es

    if read(cert["solution"]) != edges(h):
        raise ValueError("Wrong solution")
    seen = set()
    total = 0
    for part in cert["parts"]:
        es = read(part["block"])
        if not es or seen.intersection(es):
            raise ValueError("Invalid partition")
        seen.update(es)
        b = nx.Graph(list(es))
        used = set()
        for row in part["packing"]:
            w = read(row)
            if (
                not w <= es
                or used.intersection(w)
                or nx.check_planarity(nx.Graph(list(w)))[0]
            ):
                raise ValueError("Invalid nonplanarity witness")
            used.update(w)
        total += min(bound(b), len(es) - len(part["packing"]))
    lower = len(h.edges)
    if (
        seen != source
        or total < lower
        or (cert["lower"], cert["upper"], cert["gap"], cert["status"])
        != (lower, total, total - lower, "optimal" if lower == total else "bounded")
    ):
        raise ValueError("Invalid conclusion")
    return True


def solve_with_proof(g, budget_ns, *, proof_ns=0, **options):
    if type(proof_ns) != int or proof_ns < 0:
        raise ValueError("Invalid proof budget")
    start = perf_counter_ns()
    h, trace, stats = solve_quality(g, budget_ns, **options)
    end = perf_counter_ns()
    cert = prove(g, h, proof_ns) if proof_ns else None
    return (
        h,
        trace,
        dict(
            stats,
            search_ns=end - start,
            proof_ns=perf_counter_ns() - end if proof_ns else 0,
            certificate=cert,
        ),
    )
