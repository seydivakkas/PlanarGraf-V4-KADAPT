import time
import unittest

import networkx as nx

from baslangic_portfoyu import PortfolioScheduler
from benchmarks.portfolio_benchmark import compare_trial, paired_summary
from kadapt import es, optimize


class PortfolioSchedulerTest(unittest.TestCase):
    def test_exploration_and_measured_exploitation(self):
        p = PortfolioScheduler(["ldt", "delta", "multistart", "greedy"], 200, 1)
        seen = []
        for _ in range(4):
            name, seconds, reason = p.choose(1)
            seen.append(name)
            self.assertEqual(reason, "explore")
            self.assertGreater(seconds, 0)
            p.observe(
                name,
                0.01,
                seconds,
                100 if name == "ldt" else 0,
                10 if name == "ldt" else 0,
                True,
            )
        self.assertEqual(set(seen), set(p.names))
        self.assertEqual(p.choose(0.4)[0], "ldt")
        self.assertEqual(p.choose(0.4)[2], "exploit")
        self.assertIsNone(p.choose(0))
        self.assertIsNone(PortfolioScheduler([], 10, 1).choose(1))

    def test_real_portfolio_and_ablation(self):
        g = nx.relabel_nodes(nx.karate_club_graph(), str)
        for policy in ("fixed", "adaptive"):
            h, r = optimize(
                g,
                time.monotonic() + 0.5,
                20,
                reuse=False,
                portfolio_policy=policy,
                disabled=["greedy"],
            )
            self.assertTrue(nx.check_planarity(h)[0])
            self.assertTrue(es(h) <= es(g))
            self.assertEqual(r["portfolio_policy"], policy)
            for b in r["blocks"]:
                records = b["baseline_candidates"]
                self.assertTrue(all(x["name"] != "greedy" for x in records))
                self.assertTrue(
                    all(
                        x["reward"] >= 0 and x["allocated_seconds"] >= 0
                        for x in records
                    )
                )
                self.assertEqual(
                    [x["incumbent_kept"] for x in records],
                    sorted(x["incumbent_kept"] for x in records),
                )
        h, r = optimize(g, time.monotonic() - 1, 0, reuse=False)
        self.assertTrue(nx.check_planarity(h)[0])
        self.assertTrue(all(not b["baseline_candidates"] for b in r["blocks"]))

    def test_pair_and_api(self):
        g = nx.complete_graph(list("abcde"))
        rows = [
            dict(compare_trial(g, p, 0, 0.25, 20), graph="K5", budget=0.25, seed=0)
            for p in ("fixed", "adaptive")
        ]
        self.assertEqual(paired_summary(rows)[0]["pairs"], 1)
        from sunucu import solve

        r = solve(
            {
                "nodes": list(g),
                "edges": list(g.edges),
                "mode": "kadapt",
                "budget": 1,
                "portfolio_policy": "fixed",
            }
        )
        self.assertTrue(r["geometry_verified"])
        self.assertEqual(r["research"]["portfolio_policy"], "fixed")


if __name__ == "__main__":
    unittest.main()
