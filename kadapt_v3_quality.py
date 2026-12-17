"""R15.06-B: preserve the 80/20 split and stop on certified saturation."""

from time import monotonic_ns
import networkx as nx
from kadapt_v3_anytime import solve_anytime, Snapshot
from kadapt_v3_incremental import refine_incremental


def boolean_check(h):
    """Only for construction probes. Face operations require a full embedding."""
    import rustworkx as rx

    graph = rx.PyGraph(multigraph=False)
    ids = dict(zip(h, graph.add_nodes_from(list(h))))
    graph.add_edges_from_no_data([(ids[u], ids[v]) for u, v in h.edges])
    return rx.is_planar(graph), None


def solve_quality(
    g, budget_ns, *, seed=0, native=True, observer=None, cancelled=lambda: False
):
    if type(budget_ns) != int or budget_ns < 0:
        raise ValueError("Invalid budget")
    start = monotonic_ns()
    n = len(g)
    upper = min(len(g.edges), 3 * n - 6 if n >= 3 else n * (n - 1) // 2)
    history = []
    stopped = False

    def publish(s):
        nonlocal stopped
        snap = Snapshot(monotonic_ns() - start, s.phase, s.edges)
        history.append(snap)
        stopped = observer is not None and observer(snap) is False
        # Only stop for a proven bound, never a slow streak.
        stopped = stopped or len(s.edges) == upper
        return not stopped

    h, _ = solve_anytime(
        g,
        budget_ns * 4 // 5,
        seed=seed,
        observer=publish,
        cancelled=cancelled,
        oracle=boolean_check if native else nx.check_planarity,
    )
    core_ns = monotonic_ns() - start
    base = len(h.edges)
    stats = {}
    # A 1-to-2 exchange needs two missing source edges.
    if not stopped and len(g.edges) - base >= 2:
        h, _, stats = refine_incremental(
            g, h, start, start + budget_ns, observer=publish, cancelled=cancelled
        )
    stats.update(core_ns=core_ns, base=base, saturated=len(h.edges) == upper)
    return h, tuple(history), stats
