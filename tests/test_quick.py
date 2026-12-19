import time
import unittest
from unittest.mock import patch

import networkx as nx

import sunucu
from src.planargraf import multistart_ldt
from src.planargraf.native import native


class QuickTest(unittest.TestCase):
    def test_native_against_atlas(self):
        for g in nx.graph_atlas_g():
            self.assertEqual(native(g)[0], nx.is_planar(g))

    def test_forest_on_expiry(self):
        g = nx.disjoint_union(nx.complete_graph(6), nx.path_graph(3))
        h, r = multistart_ldt(g, 0)
        self.assertEqual(r["iterations"], 0)
        self.assertTrue(nx.is_forest(h))
        self.assertEqual(nx.number_connected_components(h), 2)

    def test_both_backends_without_v2(self):
        g = nx.complete_graph(list("abcde"))
        for fn in (native, None):
            with (
                patch("sunucu.native", fn),
                patch("sunucu.kadapt_optimize", side_effect=AssertionError),
            ):
                r = sunucu.solve(
                    {"mode": "quick", "nodes": list(g), "edges": list(g.edges)}
                )
            self.assertEqual(len(r["final_edges"]), 9)
            self.assertTrue(r["geometry_verified"])
            self.assertEqual(r["research"]["oracle"], "rustworkx" if fn else "networkx")
            self.assertTrue(all(not step["sertifika"] for step in r["steps"]))

    def test_restarts_preserve_components(self):
        g = nx.disjoint_union(nx.complete_graph(5), nx.cycle_graph(5))
        h, _ = multistart_ldt(g, time.monotonic() + 0.08, planarity_check=native)
        self.assertTrue(nx.is_planar(h))
        self.assertTrue(set(h.edges) <= set(g.edges))
        self.assertEqual(nx.number_connected_components(h), 2)
