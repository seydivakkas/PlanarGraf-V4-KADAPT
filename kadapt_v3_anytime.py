"""R15.03. Single writer, immutable snapshots. Times use monotonic nanoseconds."""

from dataclasses import dataclass
from itertools import combinations
from time import monotonic_ns

import networkx as nx

from arastirma import delta
from kadapt_v3_core import POLICIES, _route


@dataclass(frozen=True)
class Snapshot:
    ns: int
    phase: str
    edges: frozenset


def edges(g):
    return frozenset(tuple(sorted(e)) for e in g.edges)


class _SliceExpired(Exception):
    pass


class _Stop(Exception):
    pass


def _ldt(block, limit, poll, consider, check):
    """V3 variant of arastirma.ldt. Publish completed forests during phase I."""
    ordered = sorted(edges(block))
    triangles, diamonds = [], []
    for a, b in ordered:
        poll()
        common = sorted(set(block[a]) & set(block[b]))
        triangles.extend((a, b, c) for c in common if b < c)
        for c, d in combinations(common, 2):
            poll()
            diamonds.append((a, b, c, d))
    h = nx.Graph()
    h.add_nodes_from(block)
    for _ in range(limit):
        poll()
        parts = {v: i for i, c in enumerate(nx.connected_components(h)) for v in c}
        tri = next((t for t in triangles if len({parts[x] for x in t}) == 3), None)
        if tri:
            h.add_edges_from(combinations(tri, 2))
        elif not _exchange(h, diamonds, poll):
            break
        # Triangle/diamond blocks meet only at cut vertices.
        consider(h)
    complete = _connect(h, ordered)
    for e in ordered:
        poll()
        if not complete.has_edge(*e):
            complete.add_edge(*e)
            if not check(complete)[0]:
                complete.remove_edge(*e)


def _exchange(h, diamonds, poll):
    # As in LDT phase I, represent each triangle or diamond by a tree.
    tree = nx.Graph()
    tree.add_nodes_from(h)
    moves = []
    for component in nx.biconnected_components(h):
        nodes = sorted(component)
        if len(nodes) == 3:
            a, x, y = nodes
            for tip in (x, y):
                tree.add_edge(a, tip)
                moves.append(((a, tip), list(combinations(nodes, 2))))
        else:
            sub = h.subgraph(nodes)
            a, x = [v for v in nodes if sub.degree(v) == 3]
            tree.add_edge(a, x)
            for tip in sorted(component - {a, x}):
                tree.add_edge(a, tip)
                moves.append(((a, tip), [(a, tip), (x, tip)]))
    for cut, remove in moves:
        poll()
        tree.remove_edge(*cut)
        parts = {v: i for i, c in enumerate(nx.connected_components(tree)) for v in c}
        tree.add_edge(*cut)
        for i, (a, b, c, d) in enumerate(diamonds):
            if i % 64 == 0:
                poll()
            if len({parts[a], parts[b], parts[c], parts[d]}) == 4:
                h.remove_edges_from(remove)
                h.add_edges_from([(a, b), (a, c), (b, c), (a, d), (b, d)])
                return True
    return False


def _connect(h, ordered):
    """Add only bridges. A planar partial solution remains planar."""
    groups = nx.utils.UnionFind(h)
    for u, v in h.edges:
        groups.union(u, v)
    result = h.copy()
    for a, b in ordered:
        if groups[a] != groups[b]:
            result.add_edge(a, b)
            groups.union(a, b)
    return result


def solve_anytime(
    g,
    budget_ns,
    policy="block_adaptive",
    *,
    seed=0,
    limit=100,
    cancelled=lambda: False,
    observer=None, oracle=None
):
    """Return (graph, tuple of snapshots). Observer may return False to stop.

    First forest is mandatory even at zero budget. Cancellation is cooperative.
    Only input topology is retained. Node labels must be mutually sortable.
    """
    start = monotonic_ns()
    if (
        policy not in POLICIES
        or type(limit) != int
        or limit <= 0
        or type(budget_ns) != int
        or budget_ns < 0
    ):
        raise ValueError("Invalid policy, limit or budget")
    if g.is_directed() or g.is_multigraph() or nx.number_of_selfloops(g):
        raise ValueError("Expected simple undirected graph")
    try:
        sorted(g)
    except TypeError as exc:
        raise ValueError("Expected sortable labels") from exc
    deadline = start + budget_ns
    forest = nx.Graph()
    forest.add_nodes_from(g)
    forest = _connect(forest, sorted(edges(g)))
    history = []

    def publish(candidate, phase):
        if history:
            if len(candidate) <= len(history[-1].edges):
                return
            if cancelled():
                raise _Stop
        snap = Snapshot(monotonic_ns() - start, phase, candidate)
        history.append(snap)
        if observer is not None and observer(snap) is False:
            raise _Stop

    def poll():
        if cancelled():
            raise _Stop
        if monotonic_ns() >= until:
            raise _SliceExpired

    def search(block, route):
        # Block edge sets partition G. A union of planar block subgraphs
        # is planar since blocks share at most an articulation vertex.
        local = edges(block)
        outside = history[-1].edges - local
        ordered = sorted(local)

        def consider(h):
            # Only constructed triangle/diamond forests or checked candidates
            # enter here. Connect components without introducing cycles.
            if len(h.edges) < len(block) - 1 or not nx.is_connected(h):
                h = _connect(h, ordered)
            if len(outside) + len(h.edges) > len(history[-1].edges):
                proposal = edges(h)
                if proposal <= local and set(h) == set(block):
                    publish(outside | proposal, route)

        def check(h):
            poll()
            verdict = (oracle or nx.check_planarity)(h)
            if verdict[0]:
                consider(h)
            return verdict

        if route == "ldt_first":
            _ldt(block, limit, poll, consider, check)
        elif route == "delta_first":
            delta(block, until / 1e9, limit, seed=seed, planarity_check=check)

    until = deadline
    try:
        publish(edges(forest), "forest")
        pending = []
        for group in nx.biconnected_component_edges(g):
            poll()
            block = nx.Graph()
            block.add_edges_from(sorted(tuple(sorted(e)) for e in group))
            if len(block) <= 4 or nx.check_planarity(block)[0]:
                publish(history[-1].edges | edges(block), "planar")
            else:
                pending.append(block)
        pending.sort(key=lambda b: (-len(b.edges), sorted(b)))
        left = sum(len(b.edges) for b in pending)
        for block in pending:
            now = monotonic_ns()
            until = now + max(0, deadline - now) * len(block.edges) // left
            left -= len(block.edges)
            try:
                poll()
                route, _ = _route(block, policy, until / 1e9)
                search(block, route)
            except _SliceExpired:
                if monotonic_ns() >= deadline:
                    break
    except (_Stop, _SliceExpired):
        pass
    result = nx.Graph()
    result.add_nodes_from(g)
    result.add_edges_from(history[-1].edges)
    return result, tuple(history)
