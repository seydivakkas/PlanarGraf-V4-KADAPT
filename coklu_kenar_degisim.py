"""Bounded conflict-guided k-edge exchange for maximum planar subgraphs.

A trial locks a group of missing edges and branches on removable incumbent
edges of a Kuratowski witness. The incumbent is never degraded.
"""

import itertools
import time


def multi_edge_exchange(
    original,
    incumbent,
    pool,
    deadline,
    check,
    rng,
    bound=None,
    max_requests=80,
    max_trials=12,
    max_width=4,
    branch_width=4,
):
    original = frozenset(original)
    best = set(incumbent)
    if not best <= original or pool.original != original:
        raise ValueError("Engel havuzu veya başlangıç kenarları uyuşmuyor")
    initial = len(best)
    started = time.monotonic()
    requests = trials = branches = learned = improvements = duplicates = 0
    width = 2
    trace = []
    attempted = set()
    reason = "completed"

    def can_continue():
        nonlocal reason
        if bound is not None and len(best) >= bound():
            reason = "bound_reached"
            return False
        if requests >= max_requests:
            reason = "request_limit"
            return False
        if time.monotonic() >= deadline:
            reason = "deadline"
            return False
        return True

    def oracle(candidate):
        nonlocal requests, learned
        before = len(pool)
        ok, witness = check(candidate, True)
        requests += 1
        witness = frozenset(witness)
        if not ok and witness:
            if not witness <= candidate:
                raise RuntimeError("Engel aday grafın altkümesi değil")
            pool.add(witness, "multi_exchange")
        learned += len(pool) - before
        return ok, witness

    while trials < max_trials and can_continue():
        missing = original - best
        if len(missing) < 2 or max_width < 2:
            reason = "no_multi_edge_neighborhood"
            break
        k = min(width, max_width, len(missing))
        # Prefer additions with low pressure against the current solution.
        pressure = {
            e: sum(1 / max(1, len(w - best)) for w in pool.related([e]))
            for e in missing
        }
        order = sorted(missing, key=lambda e: (pressure[e], e))
        window = order[: min(len(order), max(k, 3 * k))]
        # Seeded tie diversification after the first trial. Only bounded groups.
        if trials:
            rng.shuffle(window)
        group = next(
            (
                frozenset(c)
                for c in itertools.combinations(window, k)
                if (frozenset(best), frozenset(c)) not in attempted
            ),
            None,
        )
        if group is None:
            width = 2 if width >= max_width else width + 1
            trials += 1
            continue
        base = frozenset(best)
        attempted.add((base, group))
        trials += 1
        # Only improving moves: k additions may pay for at most k-1 removals.
        # Each branch removes one original incumbent edge, never a locked addition.
        stack = [frozenset()]
        seen = set()
        trial_best = set(base)
        trial_requests = requests
        while stack and can_continue():
            removed = stack.pop()
            if removed in seen:
                duplicates += 1
                continue
            seen.add(removed)
            candidate = (base - removed) | group
            if len(candidate) <= len(trial_best):
                continue
            ok, witness = oracle(candidate)
            if ok:
                trial_best = set(candidate)
                if len(trial_best) > len(best):
                    best = set(trial_best)
                continue
            if len(removed) >= k - 1:
                continue
            removable = (witness & base) - removed
            if not removable:
                # No safe witness-based branch; locked additions cannot be removed.
                continue
            related = pool.related(group)
            ranked = sorted(removable, key=lambda e: (-sum(e in w for w in related), e))
            children = [removed | {e} for e in ranked[: max(0, branch_width)]]
            branches += len(children)
            stack.extend(reversed(children))
        gain = len(best) - len(base)
        if gain:
            improvements += 1
            width = 2
        else:
            width = 2 if width >= max_width else width + 1
        if len(trace) < 50:
            trace.append(
                {
                    "width": k,
                    "added": [list(e) for e in sorted(group)],
                    "removed": [list(e) for e in sorted(base - best)] if gain else [],
                    "gain": gain,
                    "kept": len(best),
                    "requests": requests - trial_requests,
                    "next_width": width,
                }
            )
    if trials >= max_trials and reason == "completed":
        reason = "trial_limit"
    return best, {
        "initial_kept": initial,
        "kept": len(best),
        "gain": len(best) - initial,
        "requests": requests,
        "trials": trials,
        "branches": branches,
        "duplicate_states": duplicates,
        "improvements": improvements,
        "learned_certificates": learned,
        "stop_reason": reason,
        "seconds": round(time.monotonic() - started, 5),
        "trace": trace,
    }
