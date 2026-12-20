"""Conflict-guided restricted MILP repair for maximum planar subgraph.

Only regional variables are free; exterior edges stay at their incumbent values.
Restricted infeasibility or a restricted dual bound is NEVER a global MPS bound.
"""

import time
from collections import Counter


def select_region(original, incumbent, pool, max_edges=30, offset=0):
    original, incumbent = frozenset(original), frozenset(incumbent)
    if pool.original != original or not incumbent <= original:
        raise ValueError("Engel havuzu veya başlangıç kenarları uyuşmuyor")
    missing = original - incumbent
    if not missing or max_edges <= 0:
        return frozenset()
    heat = pool.heat()
    ranked = sorted(missing, key=lambda e: (-heat[e], e))
    seed = ranked[offset % len(ranked)]
    region = {seed}
    # Grow through overlapping hyperedges; prioritize certificates almost
    # completed by the incumbent, then edges shared by several active conflicts.
    while len(region) < min(max_edges, len(original)):
        related = pool.related(region)
        scores = Counter()
        for w in related:
            weight = len(w & region) / max(1, len(w - incumbent))
            for e in w - region:
                scores[e] += weight
        if scores:
            e = min(scores, key=lambda e: (-scores[e], -heat[e], e))
        else:
            vertices = {v for e in region for v in e}
            adjacent = [e for e in original - region if vertices.intersection(e)]
            candidates = adjacent or list(original - region)
            e = min(candidates, key=lambda e: (e in incumbent, -heat[e], e))
        region.add(e)
    return frozenset(region)


def repair_region(
    original,
    incumbent,
    pool,
    deadline,
    check,
    upper_bound,
    max_edges=30,
    offset=0,
    max_rounds=8,
):
    """Search for a strict improvement in a fixed, conflict-guided region.

    The caller supplies a validated incumbent and a sound global edge cap.
    The regional MILP uses an incumbent+1 cutoff and residual certificate cuts.
    Only a validated planar candidate can replace the incumbent.
    """
    original, base = frozenset(original), frozenset(incumbent)
    region = select_region(original, base, pool, max_edges, offset)
    started = time.monotonic()
    fixed = base - region
    best = set(base)
    records = []
    requests = 0
    reason = "round_limit"
    if not region:
        reason = "empty_region"
    elif len(base) >= upper_bound:
        reason = "bound_reached"
    elif time.monotonic() >= deadline:
        reason = "deadline"
    else:
        import numpy as np
        from scipy.optimize import Bounds, LinearConstraint, milp
        from scipy.sparse import coo_matrix

        edges = sorted(region)
        index = {e: i for i, e in enumerate(edges)}
        n = len(edges)
        for _ in range(max_rounds):
            if time.monotonic() >= deadline:
                reason = "deadline"
                break
            t = time.monotonic()
            # Any certificate with a fixed absent edge is already hit.
            # For remaining certificates only the regional variables matter.
            rr, cc, data = [], [], []
            lower = [len(best) + 1 - len(fixed)]
            upper = [upper_bound - len(fixed)]
            for j in range(n):
                rr.append(0)
                cc.append(j)
                data.append(1.0)
            cuts = 0
            for w in pool.certificates():
                if not (w - region) <= fixed:
                    continue
                local = w & region
                if not local:
                    raise RuntimeError("Geçerli başlangıç çözümünde sabit engel")
                cuts += 1
                for e in sorted(local):
                    rr.append(cuts)
                    cc.append(index[e])
                    data.append(1.0)
                lower.append(-np.inf)
                upper.append(len(local) - 1)
            if lower[0] > min(n, upper[0]):
                reason = "regional_cutoff_impossible"
                break
            matrix = coo_matrix((data, (rr, cc)), shape=(cuts + 1, n)).tocsr()
            if time.monotonic() >= deadline:
                reason = "deadline"
                break
            r = milp(
                -np.ones(n),
                integrality=np.ones(n),
                bounds=Bounds(np.zeros(n), np.ones(n)),
                constraints=LinearConstraint(matrix, np.array(lower), np.array(upper)),
                options={
                    "time_limit": max(0.001, deadline - time.monotonic()),
                    "mip_rel_gap": 0,
                },
            )
            row = {
                "region_edges": n,
                "active_cuts": cuts,
                "solver_status": int(r.status),
                "candidate_planar": None,
                "candidate_kept": None,
                "new_certificates": 0,
                "incumbent_kept": len(best),
            }
            if r.x is None:
                reason = (
                    "regional_infeasible" if r.status == 2 else "solver_no_candidate"
                )
            else:
                candidate = set(fixed) | {
                    e for i, e in enumerate(edges) if r.x[i] > 0.5
                }
                row["candidate_kept"] = len(candidate)
                if len(candidate) <= len(best) or len(candidate) > upper_bound:
                    reason = "invalid_solver_candidate"
                elif time.monotonic() >= deadline:
                    reason = "deadline"
                else:
                    before = len(pool)
                    ok, w = check(candidate, True)
                    requests += 1
                    row["candidate_planar"] = bool(ok)
                    if ok:
                        best = candidate
                        reason = (
                            "bound_reached" if len(best) == upper_bound else "improved"
                        )
                    elif w:
                        if not frozenset(w) <= candidate:
                            raise RuntimeError("Engel aday grafın altkümesi değil")
                        pool.add(w, "local_ilp")
                        reason = "continue" if len(pool) > before else "no_new_cut"
                    else:
                        reason = "no_witness"
                    row["new_certificates"] = len(pool) - before
            row["incumbent_kept"] = len(best)
            row["seconds"] = round(time.monotonic() - t, 5)
            records.append(row)
            if reason not in ("continue", "improved"):
                break
        else:
            reason = "round_limit"
    return best, {
        "region": [list(e) for e in sorted(region)],
        "region_edges": len(region),
        "fixed_kept": len(fixed),
        "fixed_removed": len(original - region - fixed),
        "initial_kept": len(base),
        "kept": len(best),
        "gain": len(best) - len(base),
        "requests": requests,
        "milp_calls": len(records),
        "new_certificates": sum(r["new_certificates"] for r in records),
        "stop_reason": reason,
        "seconds": round(time.monotonic() - started, 5),
        "rounds": records,
    }
