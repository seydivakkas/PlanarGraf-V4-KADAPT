"""Budgeted hitting set over known, verified Kuratowski certificates.

A cover of the known certificates is a relaxation, not a planar solution.
Only an independently validated planar candidate may replace the incumbent.
"""

import time
from collections import Counter


def _key(w):
    return len(w), tuple(sorted(w))


def _packing(rows):
    used = set()
    count = 0
    for w in sorted(rows, key=_key):
        if not used.intersection(w):
            used.update(w)
            count += 1
    return count


def solve_hitting_set(
    certificates, deadline, incumbent=None, exact=True, max_states=5000
):
    """Return a feasible cover, certified lower bound and proof for this pool.

    The optional incumbent must hit every row. On timeout/state limit only
    the root packing bound is claimed unless the incumbent matches it.
    """
    rows = tuple(sorted({frozenset(w) for w in certificates}, key=_key))
    if any(not w for w in rows):
        raise ValueError("Boş engel vurulamaz")
    universe = frozenset(e for w in rows for e in w)
    if incumbent is None:
        best = set(universe)
    else:
        best = set(incumbent) & universe
        if any(not w.intersection(best) for w in rows):
            raise ValueError("Başlangıç silme kümesi bütün engelleri vurmalı")
    lower = _packing(rows)
    states = 0
    interrupted = False
    stop_reason = None
    greedy = set()
    pending = rows
    while pending and time.monotonic() < deadline:
        counts = Counter(e for w in pending for e in w)
        e = min(counts, key=lambda e: (-counts[e], e))
        greedy.add(e)
        pending = tuple(w for w in pending if e not in w)
    if not pending and len(greedy) < len(best):
        best = greedy
    memo = {}

    def visit(left, chosen):
        nonlocal best, states, interrupted, stop_reason
        if interrupted or len(best) == lower:
            return
        if time.monotonic() >= deadline:
            interrupted = True
            stop_reason = "deadline"
            return
        if states >= max_states:
            interrupted = True
            stop_reason = "state_limit"
            return
        states += 1
        if not left:
            if len(chosen) < len(best):
                best = set(chosen)
            return
        if len(chosen) + _packing(left) >= len(best):
            return
        old = memo.get(left)
        if old is not None and old <= len(chosen):
            return
        memo[left] = len(chosen)
        counts = Counter(e for w in left for e in w)
        pivot = min(left, key=_key)
        for e in sorted(pivot, key=lambda e: (-counts[e], e)):
            visit(tuple(w for w in left if e not in w), chosen | {e})
            if interrupted or len(best) == lower:
                break

    if exact and len(best) > lower:
        visit(rows, set())
    proved = len(best) == lower or (exact and not interrupted)
    if proved:
        lower = len(best)
    elif not exact:
        stop_reason = "greedy_only"
    if any(not w.intersection(best) for w in rows):
        raise RuntimeError("Hitting set doğrulanamadı")
    return {
        "removed": frozenset(best),
        "lower_bound": lower,
        "upper_bound": len(best),
        "optimal": proved,
        "states": states,
        "stop_reason": "optimal" if proved else stop_reason,
        "certificate_count": len(rows),
    }


def repair_with_hitting_set(
    pool,
    original,
    incumbent,
    deadline,
    check,
    exact=True,
    max_rounds=4,
    max_states=5000,
):
    """Constraint generation: cover pool, check planarity, learn new witness.

    The incumbent is a feasible original-edge subset. A pool lower bound
    is also a valid deletion lower bound for the full graph.
    """
    original = frozenset(original)
    best = set(incumbent)
    records = []
    deletion_lower = len(pool.packing())
    for _ in range(max_rounds):
        if time.monotonic() >= deadline or not len(pool):
            break
        t = time.monotonic()
        result = solve_hitting_set(
            pool.certificates(),
            deadline,
            incumbent=original - best,
            exact=exact,
            max_states=max_states,
        )
        deletion_lower = max(deletion_lower, result["lower_bound"])
        candidate = set(original - result["removed"])
        planar = None
        witness_missing = False
        before = len(pool)
        if time.monotonic() < deadline:
            planar, witness = check(candidate, True)
            if planar:
                if len(candidate) > len(best):
                    best = candidate
            elif witness:
                if not frozenset(witness) <= candidate:
                    raise RuntimeError("Sertifika adayın altgrafı değil")
                pool.add(witness, "hitting_set")
            else:
                # Boolean rejection is conclusive even if extraction was deferred.
                # No new cut; retain the valid incumbent and stop this round loop.
                witness_missing = True
        records.append(
            {
                "pool_size": result["certificate_count"],
                "pool_optimal": result["optimal"],
                "deletion_lower_bound": result["lower_bound"],
                "cover_size": result["upper_bound"],
                "removed": [list(e) for e in sorted(result["removed"])],
                "states": result["states"],
                "stop_reason": "no_witness"
                if witness_missing
                else result["stop_reason"],
                "candidate_planar": planar,
                "candidate_kept": len(candidate),
                "incumbent_kept": len(best),
                "new_certificates": len(pool) - before,
                "seconds": round(time.monotonic() - t, 5),
            }
        )
        if planar is True or planar is None or len(pool) == before:
            break
    return best, deletion_lower, records
