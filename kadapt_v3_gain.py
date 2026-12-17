"""R15.06 experimental per-run gain controller. No shared model state."""

from time import monotonic_ns
import networkx as nx
from kadapt_v3_anytime import Snapshot, solve_anytime
from kadapt_v3_incremental import refine_incremental


class Cost:
    def __init__(self):
        self.ns = 0
        self.calls = 0

    def __call__(self, g):
        t = monotonic_ns()
        result = nx.check_planarity(g)
        elapsed = monotonic_ns() - t
        self.ns = (3 * self.ns + elapsed) // 4 if self.calls else elapsed
        self.calls += 1
        return result


def reserve(n, m, rate, age, cost, budget):
    """Estimate face share from edge density and recent marginal progress."""
    base = min(0.26, 0.10 + 0.017 * m / max(1, n))
    if age > max(4 * cost, budget * 0.08):
        return min(0.30, base + 0.06)
    if rate * cost > 800000:
        return max(0.10, base - 0.05)
    return base


def solve_gain(g, budget_ns, *, seed=0, observer=None, cancelled=lambda: False):
    if type(budget_ns) != int or budget_ns < 0:
        raise ValueError("Invalid budget")
    start = monotonic_ns()
    deadline = start + budget_ns
    n, m = len(g), len(g.edges)
    upper = min(m, max(1, 3 * n - 6))
    history = []
    core, face = Cost(), Cost()
    last = start
    rate = 0
    stop = False
    share = reserve(n, m, 0, 0, 0, budget_ns)
    reason = "complete"

    def publish(s):
        nonlocal stop, last, rate
        now = monotonic_ns()
        snap = Snapshot(now - start, s.phase, s.edges)
        if history:
            marginal = (
                (len(s.edges) - len(history[-1].edges)) * 1e6 / max(1, now - last)
            )
            rate = 0.5 * rate + 0.5 * marginal
        history.append(snap)
        last = now
        stop = (observer is not None and observer(snap) is False) or len(
            s.edges
        ) >= upper
        return not stop

    def switch():
        nonlocal share, reason
        if stop or cancelled():
            return True
        now = monotonic_ns()
        if now - start < budget_ns * 0.55:
            return False
        share = reserve(n, m, rate, now - last, core.ns, budget_ns)
        if deadline - now <= budget_ns * share + min(core.ns, budget_ns * 0.02):
            reason = "reserve"
            return True
        return False

    h, _ = solve_anytime(
        g, budget_ns, seed=seed, observer=publish, cancelled=switch, oracle=core
    )
    boundary = monotonic_ns()
    base = len(h.edges)
    core_rate = rate
    last = boundary
    rate = 0
    end_reason = "complete"

    def finish():
        nonlocal end_reason
        if stop or cancelled():
            return True
        now = monotonic_ns()
        if deadline - now <= max(100_000, face.ns // 2):
            end_reason = "guard"
            return True
        if face.calls >= 4 and now - last > max(4 * face.ns, budget_ns * 0.10):
            end_reason = "plateau"
            return True
        return False

    h, _, stats = refine_incremental(
        g, h, start, deadline, observer=publish, cancelled=finish, oracle=face
    )
    stats.update(
        share=share,
        core_end=reason,
        face_end=end_reason,
        core_ns=boundary - start,
        base=base,
        core_rate=core_rate,
        face_rate=rate,
        core_check_ns=core.ns,
        face_check_ns=face.ns,
        core_calls=core.calls,
        face_calls=face.calls,
    )
    return h, tuple(history), stats
