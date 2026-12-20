import time
import unittest

import networkx as nx

from adaptif_kontrolcu import ContextController
from benchmarks.controller_benchmark import compare_trial, paired_summary
from kadapt import es, optimize


class ContextControllerTest(unittest.TestCase):
    def test_gate_and_reward(self):
        c = ContextController(["batch", "global_ilp"], "balanced", 100, 1.0)
        self.assertEqual(c.choose(0.01, 10, 20, 0)[0], "batch")
        self.assertGreater(c.gate_skips, 0)
        n, a, _, _ = c.choose(0.1, 10, 20, 1)
        self.assertLessEqual(a, 0.1)
        reward = c.observe(n, a, 0.01, 1, 0, 0, 1, 1, 0)
        self.assertGreater(reward, 0)
        self.assertLessEqual(reward, 1)
        self.assertEqual(c.summary()["selections"], 1)
        self.assertIsNone(
            ContextController(["global_ilp"], "fast", 100, 1).choose(1, 10, 20, 10)
        )
        self.assertIsNone(
            ContextController(["global_ilp"], "balanced", 100, 0.01).choose(
                1, 10, 20, 10
            )
        )

    def test_cooldown_and_exact(self):
        c = ContextController(["batch", "exchange"], "balanced", 100, 1.0)
        for _ in range(2):
            c.choose(1, 5, 10, 1)
            c.observe("batch", 0.01, 0.01, 0, 0, 0, 1, 1, 0)
        self.assertEqual(c.choose(1, 5, 10, 1)[0], "exchange")
        self.assertGreater(c.cooldown_skips, 0)
        d = ContextController(["global_ilp"], "exact", 100, 1.0)
        n, a, _, _ = d.choose(1, 5, 10, 2)
        self.assertLessEqual(a, 0.55)
        d.observe(n, a, 0.56, 0, 0, 0, 1, 1, 1)
        self.assertIsNone(d.choose(0.5, 5, 10, 2))

    def test_real_integration_and_pairs(self):
        g = nx.complete_graph(list("abcdef"))
        for policy in ("legacy", "contextual"):
            h, r = optimize(
                g, time.monotonic() + 0.25, 20, reuse=False, controller_policy=policy
            )
            self.assertTrue(nx.check_planarity(h)[0])
            self.assertTrue(es(h) <= es(g))
            self.assertLessEqual(len(h.edges), 12)
            self.assertGreaterEqual(r["upper_bound"], 12)
            self.assertEqual(r["controller_policy"], policy)
        rows = [
            dict(compare_trial(g, p, 0, 0.25, 20), graph="K6", budget=0.25, seed=0)
            for p in ("legacy", "contextual")
        ]
        self.assertEqual(paired_summary(rows)[0]["pairs"], 1)
        from sunucu import solve

        r = solve(
            {
                "nodes": list(g),
                "edges": list(g.edges),
                "mode": "kadapt",
                "budget": 1,
                "controller_policy": "legacy",
            }
        )
        self.assertTrue(r["geometry_verified"])
        self.assertEqual(r["research"]["controller_policy"], "legacy")


if __name__ == "__main__":
    unittest.main()
