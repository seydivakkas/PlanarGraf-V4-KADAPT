import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import time
import unittest

import networkx as nx

from algoritma import ORNEKLER, geometrik_kontrol, graf_olustur, ornek
from arastirma import delta, ldt
from sunucu import solve


class ArastirmaTest(unittest.TestCase):
    def check_result(self, g, r):
        h = graf_olustur(r["nodes"], r["final_edges"])
        self.assertEqual(set(h), set(g))
        self.assertTrue(nx.check_planarity(h)[0])
        self.assertFalse(geometrik_kontrol(h, r["positions"]))
        self.assertEqual(len(r["final_edges"]) + len(r["removed"]), g.number_of_edges())
        self.assertEqual(
            set(map(frozenset, r["final_edges"])) | set(map(frozenset, r["removed"])),
            set(map(frozenset, g.edges)),
        )

    def test_modes(self):
        for name in ORNEKLER:
            g = ornek(name)
            for m in [
                "greedy",
                "local",
                "exact",
                "hybrid",
                "ldt",
                "delta",
                "delta_ilp",
            ]:
                with self.subTest(name=name, mode=m):
                    r = solve(
                        {
                            "nodes": list(g),
                            "edges": list(g.edges),
                            "mode": m,
                            "budget": 1,
                            "iterations": 40,
                        }
                    )
                    self.check_result(g, r)

    def test_drawings(self):
        for name in ORNEKLER:
            g = ornek(name)
            for m in ["angle", "edge", "face", "balancer_hybrid"]:
                with self.subTest(name=name, method=m):
                    r = solve(
                        {
                            "nodes": list(g),
                            "edges": list(g.edges),
                            "mode": "delta",
                            "budget": 1,
                            "iterations": 8,
                            "optimize": True,
                            "drawing_method": m,
                        }
                    )
                    self.check_result(g, r)
                    self.assertEqual(r["drawing_research"]["method"], m)

    def test_atlas(self):
        for g in nx.graph_atlas_g():
            g = nx.relabel_nodes(g, str)
            for f in [ldt, delta]:
                h, meta = f(g, time.monotonic() + 1, 10)
                self.assertEqual(set(h), set(g))
                self.assertTrue(nx.check_planarity(h)[0])
                self.assertTrue(all(g.has_edge(*e) for e in h.edges))

    def test_expired_budget(self):
        from unittest.mock import patch

        g = nx.relabel_nodes(nx.gnp_random_graph(60, 0.2, seed=42), str)
        for f in (ldt, delta):
            with self.subTest(engine=f.__name__):
                with patch(
                    "arastirma.nx.check_planarity", wraps=nx.check_planarity
                ) as check:
                    h, meta = f(g, time.monotonic() - 1, 100)
                    self.assertEqual(
                        check.call_count, 1
                    )  # final safety validation only
                    self.assertEqual(meta["planarity_calls"], check.call_count)
                self.assertEqual(set(g), set(h))
                self.assertEqual(
                    nx.number_connected_components(g), nx.number_connected_components(h)
                )
                self.assertTrue(nx.check_planarity(h)[0])
                self.assertTrue(meta["budget_exceeded"])

    def test_planarity_counter_includes_completion(self):
        from unittest.mock import patch

        g = ornek("K6")
        for f in (ldt, delta):
            with self.subTest(engine=f.__name__):
                with patch(
                    "arastirma.nx.check_planarity", wraps=nx.check_planarity
                ) as check:
                    h, meta = f(g, time.monotonic() + 2, 1)
                    self.assertEqual(meta["planarity_calls"], check.call_count)
                self.assertTrue(nx.check_planarity(h)[0])


if __name__ == "__main__":
    unittest.main()
