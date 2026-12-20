"""R15.04 optional refinement, sharing R15.03's monotonic timeline."""

from itertools import combinations
from time import monotonic_ns

import networkx as nx

from kadapt_v3_anytime import Snapshot, edges, solve_anytime


def proposals(embedding, missing, stop):
    """Only consider pairs inside the union of two incident faces."""
    marked, faces, side = set(), [], {}
    for u, v in embedding.edges:
        if stop():
            return
        if (u, v) in marked:
            continue
        walk = embedding.traverse_face(u, v, marked)
        for arc in zip(walk, walk[1:] + walk[:1], strict=False):
            side[arc] = len(faces)
        faces.append(set(walk))
    for u, v in sorted(side):
        if stop():
            return
        if u >= v or side[u, v] == side[v, u]:
            continue
        region = faces[side[u, v]] | faces[side[v, u]]
        choices = []
        for a, b in missing:
            if stop():
                return
            if a in region and b in region:
                choices.append((a, b))
        for pair in combinations(choices, 2):
            if stop():
                return
            yield (u, v), pair


def refine(g, h, start, deadline, *, cap=32, cancelled=lambda: False, observer=None):
    """Trusted R15.03 incumbent. Global cap includes initial embedding and failed tests."""
    if type(cap) is not int or cap < 0:
        raise ValueError("Invalid oracle budget")
    stats = {"calls": 0, "rejected": 0, "accepted": 0}
    trace = []

    def stop():
        return cancelled() or monotonic_ns() >= deadline or stats["calls"] >= cap

    if stop():
        return h, trace, stats
    source = edges(g)
    kept = edges(h)
    if not kept <= source or set(g) != set(h):
        raise ValueError("Invalid incumbent")
    if stop():
        return h, trace, stats
    stats["calls"] += 1
    valid, embedding = nx.check_planarity(h)
    if not valid:
        raise ValueError("Nonplanar incumbent")
    while not stop() and len(source) - len(kept) >= 2:
        for cut, pair in proposals(embedding, sorted(source - kept), stop):
            trial = h.copy()
            trial.remove_edge(*cut)
            trial.add_edges_from(pair)
            if stop():
                break
            stats["calls"] += 1
            ok, new_embedding = nx.check_planarity(trial)
            if not ok:
                stats["rejected"] += 1
                continue
            updated = edges(trial)
            if len(updated) != len(kept) + 1 or not updated <= source:
                raise RuntimeError("Invalid exchange")
            if cancelled() or monotonic_ns() >= deadline:
                return h, trace, stats
            h, kept, embedding = trial, updated, new_embedding
            stats["accepted"] += 1
            snap = Snapshot(monotonic_ns() - start, "face", kept)
            trace.append(snap)
            if observer is not None and observer(snap) is False:
                return h, trace, stats
            break
        else:
            break
    return h, trace, stats


def solve_face(
    g,
    budget_ns,
    *,
    seed=0,
    policy="block_adaptive",
    cap=32,
    observer=None,
    cancelled=lambda: False,
):
    """Use only remaining wall time. No reserved slice or secondary solver."""
    start = monotonic_ns()
    trace = []
    stopped = False

    def publish(s):
        nonlocal stopped
        snap = Snapshot(monotonic_ns() - start, s.phase, s.edges)
        trace.append(snap)
        stopped = observer is not None and observer(snap) is False
        return not stopped

    h, _ = solve_anytime(
        g, budget_ns, policy, seed=seed, observer=publish, cancelled=cancelled
    )
    h, _, stats = refine(
        g,
        h,
        start,
        start + budget_ns,
        cap=cap,
        observer=publish,
        cancelled=lambda: stopped or cancelled(),
    )
    return h, tuple(trace), stats
