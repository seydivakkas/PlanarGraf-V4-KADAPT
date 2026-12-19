"""MPS-specific, conflict-guided delta search.

Independent group-addition/restart heuristic inspired by DeltaSearch, not a
reproduction of the publication. Each accepted addition must pass the oracle.
"""

import time


def _pressure(pool, current, edge):
    # A nearly complete certificate is more relevant than a distant one.
    return sum(1.0 / max(1, len(w - current)) for w in pool.related([edge]))


def _priority(pool, current, group, deferred):
    # Recompute after each decision: newly learned witnesses affect the queue.
    related = pool.related(group)
    blocked = sum(1 for w in related if w <= current | group)
    risk = sum(len(w & group) / max(1, len(w - current)) for w in related)
    return (
        bool(group <= deferred),
        blocked,
        risk / len(group),
        -len(group),
        tuple(sorted(group)),
    )


def _split(pool, current, group, witness):
    # Current is planar; a contained witness must use at least one new edge.
    blocked = group & witness
    if blocked and witness <= current | group:
        pivot = min(blocked, key=lambda e: (-_pressure(pool, current, e), e))
        return (group - {pivot}, {pivot}), True
    order = sorted(group, key=lambda e: (_pressure(pool, current, e), e))
    mid = len(order) // 2
    return (set(order[:mid]), set(order[mid:])), False


def guided_delta(
    original,
    incumbent,
    pool,
    deadline,
    check,
    rng,
    bound=None,
    max_requests=80,
    max_restarts=2,
):
    """Return the best validated edge subset and auditable search statistics.

    The caller supplies a planar incumbent, the shared verified conflict pool,
    and an oracle returning (planar, witness). The oracle may cache valid facts.
    Time limits are soft. max_requests counts only candidate oracle requests.
    """
    original = frozenset(original)
    best = set(incumbent)
    if not best <= original or pool.original != original:
        raise ValueError("Engel havuzu veya başlangıç kenarları uyuşmuyor")
    initial = len(best)
    started = time.monotonic()
    requests = accepted = rejected = conflict_splits = fallback_splits = 0
    learned = restarts = 0
    trace = []
    stop_reason = "completed"

    def can_continue():
        nonlocal stop_reason
        if bound is not None and len(best) >= bound():
            stop_reason = "bound_reached"
            return False
        if requests >= max_requests:
            stop_reason = "request_limit"
            return False
        if time.monotonic() >= deadline:
            stop_reason = "deadline"
            return False
        return True

    for run in range(max(0, max_restarts) + 1):
        if not can_continue() or best == original:
            break
        current = set(best)
        missing = set(original - current)
        deferred = set()
        if run:
            # Perturb only a working copy; keep the verified incumbent intact.
            related = pool.related(missing)
            pressure = {e: sum(e in w for w in related) for e in current}
            ranked = sorted(current, key=lambda e: (-pressure[e], e))
            if not ranked:
                break
            width = min(len(ranked), max(1, min(3, run)))
            top = ranked[: min(len(ranked), max(width, width * 3))]
            deferred = set(rng.sample(top, width))
            current.difference_update(deferred)
            restarts += 1
        queue = [s for s in (missing, deferred) if s]
        while queue and can_continue():
            queue = [g - current for g in queue if g - current]
            if not queue:
                break
            group = min(queue, key=lambda g: _priority(pool, current, g, deferred))
            queue.remove(group)
            if not can_continue():
                break
            candidate = current | group
            before = len(pool)
            ok, witness = check(candidate, True)
            requests += 1
            split = None
            if ok:
                accepted += 1
                current = candidate
                if len(current) > len(best):
                    best = set(current)
            else:
                rejected += 1
                witness = frozenset(witness)
                if witness:
                    if not witness <= candidate:
                        raise RuntimeError("Engel aday grafın altkümesi değil")
                    pool.add(witness, "guided_delta")
                if len(group) > 1:
                    parts, guided = _split(pool, current, group, witness)
                    queue.extend(p for p in parts if p)
                    if guided:
                        conflict_splits += 1
                        split = "conflict"
                    else:
                        fallback_splits += 1
                        split = "balanced"
            learned += len(pool) - before
            if len(trace) < 30:
                trace.append(
                    {
                        "run": run,
                        "group_size": len(group),
                        "accepted": bool(ok),
                        "split": split,
                        "kept": len(current),
                        "best_kept": len(best),
                        "pool_size": len(pool),
                    }
                )
    return best, {
        "initial_kept": initial,
        "kept": len(best),
        "gain": len(best) - initial,
        "requests": requests,
        "accepted_groups": accepted,
        "rejected_groups": rejected,
        "conflict_splits": conflict_splits,
        "fallback_splits": fallback_splits,
        "learned_certificates": learned,
        "restarts": restarts,
        "stop_reason": stop_reason,
        "seconds": round(time.monotonic() - started, 5),
        "trace": trace,
    }
