"""Auditable edge-count bounds for a simple undirected MPS block.

Combinatorial bounds use integer arithmetic. Global MILP dual bounds are
solver-reported numerical evidence, not independently checkable formal proofs.
Restricted MILP results are deliberately excluded.
"""

import math
from collections import Counter


def fractional_packing(certificates, limit=128):
    """Construct feasible fractional certificate packings with integer capacities.

    A removed edge can hit certificates of total weight at most one.
    The ceiling of the total packing weight is a valid deletion lower bound.
    Limiting certificates or using a heuristic order can only weaken the bound.
    """
    rows = tuple(
        sorted(
            {frozenset(w) for w in certificates},
            key=lambda w: (len(w), tuple(sorted(w))),
        )
    )[:limit]
    if any(not w for w in rows):
        raise ValueError("Boş sertifika")
    freq = Counter(e for w in rows for e in w)
    best = (0, 1, [])
    for scale in (2, 3, 4):
        capacities = dict.fromkeys(freq, scale)
        weights = Counter()
        order = sorted(
            rows, key=lambda w: (sum(freq[e] for e in w), len(w), tuple(sorted(w)))
        )
        # Each pass gives at most one unit to a certificate, encouraging overlap.
        for _ in range(scale):
            for w in order:
                if all(capacities[e] > 0 for e in w):
                    weights[w] += 1
                    for e in w:
                        capacities[e] -= 1
        total = sum(weights.values())
        if total * best[1] > best[0] * scale:
            best = (total, scale, [(w, k) for w, k in weights.items()])
    total, scale, weights = best
    # Audit the exact dual feasibility using integer arithmetic.
    usage = Counter()
    for w, k in weights:
        for e in w:
            usage[e] += k
    if any(k > scale for k in usage.values()):
        raise RuntimeError("Geçersiz kesirli paketleme")
    return {
        "lower_bound": (total + scale - 1) // scale,
        "units": total,
        "scale": scale,
        "certificates_used": len(weights),
        "weights": [
            {"edges": [list(e) for e in sorted(w)], "units": k} for w, k in weights
        ],
    }


class BoundLedger:
    """Monotone global block bounds; feasible counts must be caller-validated."""

    def __init__(self, nodes, edges, triangle_free=False, bipartite=False):
        self.edges = edges
        self.lower = 0
        self.upper = edges
        self.sources = {"edge_count": edges}
        self.history = []
        self._conflict_count = -1
        self.fractional = None
        if nodes >= 3:
            self._offer("euler", 3 * nodes - 6)
            if triangle_free or bipartite:
                self._offer(
                    "bipartite" if bipartite else "triangle_free", 2 * nodes - 4
                )

    def _offer(self, source, upper):
        if not isinstance(upper, int) or upper < 0:
            raise ValueError("Üst sınır negatif olmayan tamsayı olmalı")
        if upper < self.lower:
            raise RuntimeError("Üst sınır doğrulanmış çözümden küçük")
        upper = min(self.edges, upper)
        self.sources[source] = min(self.sources.get(source, self.edges), upper)
        if upper < self.upper:
            self.history.append(
                {"source": source, "previous": self.upper, "upper": upper}
            )
            self.upper = upper
        return self.upper

    def feasible(self, kept):
        if not isinstance(kept, int) or not 0 <= kept <= self.upper:
            raise RuntimeError("Geçersiz veya tutarsız doğrulanmış çözüm boyutu")
        self.lower = max(self.lower, kept)

    def planar_original(self):
        self.feasible(self.edges)

    def cached(self, upper):
        # Only call with the exact same original block, never an edited block.
        return self._offer("identical_block_cache", upper)

    def hitting_set(self, deletion_lower):
        if not isinstance(deletion_lower, int) or not 0 <= deletion_lower <= self.edges:
            raise ValueError("Geçersiz hitting set alt sınırı")
        return self._offer("hitting_set", self.edges - deletion_lower)

    def conflicts(self, pool):
        if len(pool.original) != self.edges:
            raise ValueError("Engel havuzu blokla uyuşmuyor")
        if len(pool) == self._conflict_count:
            return self.upper
        self._offer("disjoint_packing", self.edges - len(pool.packing()))
        f = fractional_packing(pool.certificates())
        self._offer("fractional_packing", self.edges - f["lower_bound"])
        if self.fractional is None or f["lower_bound"] > self.fractional["lower_bound"]:
            self.fractional = f
        self._conflict_count = len(pool)
        return self.upper

    def global_dual(self, dual, status, scope="global"):
        """Conservatively round a solver-reported max-edge upper bound upward.

        Ignore unavailable, inconsistent, or non-global evidence. Floating-point
        solver reliability is an assumption, explicitly surfaced in the report.
        """
        if scope != "global" or status not in (0, 1) or dual is None:
            return False
        try:
            if not math.isfinite(dual):
                return False
            upper = math.ceil(-dual)
        except (TypeError, ValueError, OverflowError):
            return False
        if upper < self.lower or upper < 0:
            return False
        self._offer("global_milp_dual", upper)
        return True

    def summary(self):
        binding = sorted(k for k, v in self.sources.items() if v == self.upper)
        # A tight combinatorial bound is independent of a numerical solver.
        combinatorial = any(
            k not in ("global_milp_dual", "identical_block_cache") for k in binding
        )
        return {
            "lower_bound": self.lower,
            "upper_bound": self.upper,
            "gap_edges": self.upper - self.lower,
            "optimal": self.lower == self.upper,
            "proof_kind": ("combinatorial" if combinatorial else "solver_or_cache")
            if self.lower == self.upper
            else "not_proven",
            "binding_sources": binding,
            "sources": dict(self.sources),
            "history": list(self.history),
            "fractional_packing": self.fractional,
        }


def aggregate(blocks):
    """MPS optimum is additive across edge-disjoint biconnected blocks."""
    lower = sum(b["lower_bound"] for b in blocks)
    upper = sum(b["upper_bound"] for b in blocks)
    return {
        "lower_bound": lower,
        "upper_bound": upper,
        "gap_edges": upper - lower,
        "optimal": lower == upper,
        "blocks": len(blocks),
        "proof_kind": (
            "combinatorial"
            if all(b["proof_kind"] == "combinatorial" for b in blocks)
            else "solver_or_cache"
        )
        if lower == upper
        else "not_proven",
    }
