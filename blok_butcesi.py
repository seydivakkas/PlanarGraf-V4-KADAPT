"""Deterministic rolling allocation for independent MPS blocks.

No hard deadline guarantee: classification, an in-flight oracle/solver and
mandatory final verification can overrun. Weights are heuristic, not bounds.
"""

import time

import networkx as nx


def prepare_budget(blocks, keys, snapshot, policy, stats):
    if policy not in ("equal", "weighted"):
        raise ValueError("Geçersiz blok bütçe politikası")
    started = time.monotonic()
    rows = []
    for b, key in zip(blocks, keys, strict=False):
        cached = snapshot.get(key)
        if cached is not None and len(cached.kept) == cached.upper:
            kind = "cached_optimal"
            weight = 0
        elif policy == "equal":
            # Exact historical scheduling: no preclassification.
            kind = "unclassified"
            weight = 1
        else:
            # A bridge (or any simple graph with at most four vertices)
            # is planar. Count only actual public oracle invocations.
            if len(b) <= 4:
                planar = True
                stats["trivial_planar_blocks"] += 1
            else:
                stats["planarity_calls"] += 1
                stats["oracle_requests"] += 1
                stats["preclassification_calls"] += 1
                planar = nx.check_planarity(b, counterexample=False)[0]
            kind = "planar" if planar else "nonplanar"
            # Every unresolved block has positive weight. Size is the main
            # factor; Euler excess is a cheap additional density signal.
            m = len(b.edges)
            n = len(b)
            weight = 0 if planar else max(1, m + 2 * max(0, m - (3 * n - 6)))
        rows.append({"classification": kind, "weight": weight})
    return rows, time.monotonic() - started


def allocation(remaining, weight, pending_weight):
    if weight < 0 or pending_weight < weight:
        raise ValueError("Geçersiz bütçe ağırlığı")
    return max(0.0, remaining) * weight / pending_weight if pending_weight else 0.0
