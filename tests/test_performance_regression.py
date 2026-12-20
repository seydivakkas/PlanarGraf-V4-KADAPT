import time
import unittest

import networkx as nx

from benchmarks.performance_regression import POLICIES, anytime, corpus, pareto, summary
from kadapt import es, graph, optimize


class RegressionTest(unittest.TestCase):
    def test_checkpoint_real_mixed_graph(self):
        g = nx.complete_graph(list("abcdef"))
        g.add_edge("a", "x")
        g.add_edges_from([("x", "y"), ("y", "z"), ("x", "z")])
        points = []
        h, r = optimize(
            g,
            time.monotonic() + 0.3,
            20,
            reuse=False,
            incumbent_observer=lambda t, p, F: points.append((t, p, F)),
        )
        self.assertEqual(points[0][1], "forest")
        self.assertEqual(points[-1][1], "final")
        self.assertEqual(points[-1][2], es(h))
        self.assertEqual(
            [len(F) for _, _, F in points], sorted(len(F) for _, _, F in points)
        )
        self.assertTrue(
            all(F <= es(g) and nx.check_planarity(graph(g, F))[0] for _, _, F in points)
        )
        self.assertEqual([t for t, _, _ in points], sorted(t for t, _, _ in points))

    def test_pareto_and_curves(self):
        base = {
            "graph": "x",
            "family": "heldout_synthetic",
            "seed": 0,
            "budget": 1,
            "valid": True,
        }
        rows = [
            dict(base, mode=m, kept=k, seconds=t, overrun_seconds=0)
            for m, k, t in [
                ("R13_exact", 4, 0.2),
                ("R14.05", 5, 0.2),
                ("delta", 6, 0.4),
            ]
        ]
        self.assertEqual(
            {x["mode"] for x in pareto(rows)[0]["front"]}, {"R14.05", "delta"}
        )
        self.assertEqual(
            next(x for x in summary(rows) if x["mode"] == "R14.05")["mean_edge_gain"], 1
        )
        r = dict(
            rows[1],
            checkpoints=[{"seconds": 0.1, "kept": 4}, {"seconds": 0.2, "kept": 5}],
        )
        self.assertEqual(
            [x["kept"] for x in anytime([r], [0.05, 0.15, 0.2, 0.3])],
            [None, 4, 5, None],
        )

    def test_heldout_and_policies(self):
        data = corpus()
        self.assertEqual(sum(f == "heldout_synthetic" for _, f, _ in data), 4)
        self.assertEqual(len({n for n, _, _ in data}), 6)
        self.assertEqual(len(POLICIES), 5)


if __name__ == "__main__":
    unittest.main()
