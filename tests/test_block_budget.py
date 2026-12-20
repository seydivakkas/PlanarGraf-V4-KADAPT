import time
import unittest
from collections import Counter

import networkx as nx

from benchmarks.block_budget_benchmark import compare_trial, paired_summary
from blok_butcesi import allocation, prepare_budget
from kadapt import clear_cache, es, optimize


class BlockBudgetTest(unittest.TestCase):
    def test_schedule(self):
        a = nx.complete_graph(list("abcde"))
        b = nx.complete_graph(list("fghi"))
        c = nx.complete_graph(list("jklmno"))
        bridge = nx.Graph([("a", "f")])
        blocks = [a, b, c, bridge]
        keys = [(tuple(sorted(g)), tuple(sorted(es(g)))) for g in blocks]
        stats = Counter()
        rows, _ = prepare_budget(blocks, keys, {}, "weighted", stats)
        self.assertEqual(
            [r["classification"] for r in rows],
            ["nonplanar", "planar", "nonplanar", "planar"],
        )
        self.assertEqual([r["weight"] for r in rows], [12, 0, 21, 0])
        self.assertEqual(stats["preclassification_calls"], 2)
        self.assertEqual(stats["planarity_calls"], 2)
        self.assertAlmostEqual(allocation(1, 12, 33), 12 / 33)
        self.assertEqual(allocation(-1, 21, 21), 0)
        self.assertEqual(allocation(1, 0, 0), 0)
        old, _ = prepare_budget(blocks, keys, {}, "equal", Counter())
        self.assertEqual([r["weight"] for r in old], [1, 1, 1, 1])

    def test_mixed_blocks_and_expired(self):
        g = nx.complete_graph(list("abcde"))
        g.add_edges_from([("a", "x"), ("x", "y"), ("y", "z"), ("z", "x")])
        for policy in ("equal", "weighted"):
            h, r = optimize(
                g, time.monotonic() - 1, 0, reuse=False, block_budget=policy
            )
            self.assertTrue(nx.check_planarity(h)[0])
            self.assertTrue(es(h) <= es(g))
            self.assertTrue({("a", "x"), ("x", "y"), ("x", "z"), ("y", "z")} <= es(h))
            self.assertEqual(r["block_budget"]["policy"], policy)
            self.assertTrue(
                all(b["budget"]["allocated_seconds"] == 0 for b in r["blocks"])
            )
            self.assertGreaterEqual(r["upper_bound"], len(h.edges))
        h, r = optimize(g, time.monotonic() + 1, 20, reuse=False)
        self.assertEqual(r["block_budget"]["preclassified_planar"], 2)
        self.assertEqual(r["block_budget"]["preclassified_nonplanar"], 1)
        for b in r["blocks"]:
            if b["budget"]["classification"] == "planar":
                self.assertEqual(b["kept"], b["edges"])
                self.assertEqual(b["budget"]["allocated_seconds"], 0)
                self.assertFalse(b["baseline_candidates"])

    def test_cached_and_pairs(self):
        clear_cache()
        g = nx.complete_graph(list("abcde"))
        h, r = optimize(g, time.monotonic() + 2, 20, reuse=True)
        self.assertTrue(r["optimal"])
        h, r = optimize(g, time.monotonic() - 1, 0, reuse=True)
        self.assertEqual(r["block_budget"]["cached_optimal"], 1)
        self.assertEqual(r["counters"].get("oracle_requests", 0), 0)
        self.assertEqual(r["counters"]["planarity_calls"], 1)
        rows = [
            dict(compare_trial(g, p, 0, 0.25, 20), graph="K5", budget=0.25, seed=0)
            for p in ("equal", "weighted")
        ]
        self.assertEqual(paired_summary(rows)[0]["pairs"], 1)
        with self.assertRaises(ValueError):
            paired_summary(rows[:1])

    def test_api(self):
        from sunucu import solve

        g = nx.complete_graph(list("abcde"))
        r = solve(
            {
                "nodes": list(g),
                "edges": list(g.edges),
                "mode": "kadapt",
                "budget": 1,
                "block_budget": "equal",
            }
        )
        self.assertTrue(r["geometry_verified"])
        self.assertEqual(r["research"]["block_budget"]["policy"], "equal")


if __name__ == "__main__":
    unittest.main()
