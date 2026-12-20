import time
import unittest
from unittest.mock import patch

import networkx as nx

from kadapt_v3_core import POLICIES, solve


class CoreTests(unittest.TestCase):
    def test_policies(self):
        g = nx.disjoint_union(nx.complete_graph(9), nx.complete_bipartite_graph(5, 6))
        g.add_edge(0, 9)
        g.add_node(40)
        for policy in POLICIES:
            with (
                self.subTest(policy=policy),
                patch("networkx.check_planarity", wraps=nx.check_planarity) as check,
            ):
                h, meta = solve(nx.freeze(g), time.monotonic() + 5, policy, limit=10)
                self.assertEqual(sum(meta["counts"].values()), check.call_count)
                self.assertEqual(meta["counts"]["final"], 1)
                self.assertEqual(set(h), set(g))
                self.assertTrue(h.has_edge(0, 9))
                self.assertTrue(all(g.has_edge(*e) for e in h.edges))
                self.assertTrue(nx.check_planarity(h)[0])
                self.assertEqual(
                    {b["route"] for b in meta["blocks"]},
                    set(POLICIES[:2]) if policy == "block_adaptive" else {policy},
                )
                self.assertTrue(all(b["iterations"] <= 10 for b in meta["blocks"]))

    def test_expired(self):
        h, meta = solve(nx.complete_graph(6), 0)
        self.assertTrue(nx.is_tree(h))
        self.assertEqual(meta["blocks"][0]["route"], "forest")

    def test_preserve_planar(self):
        for g in [
            nx.Graph(),
            nx.empty_graph(5),
            nx.complete_graph(4),
            nx.wheel_graph(10),
        ]:
            h, _ = solve(g, 0)
            self.assertTrue(nx.utils.graphs_equal(g, h))

    def test_inputs(self):
        for g in (
            nx.MultiGraph(),
            nx.DiGraph(),
            nx.Graph([(1, 1)]),
            nx.Graph([(1, "a")]),
        ):
            with self.assertRaises(ValueError):
                solve(g, 0)
        for options in [{"policy": "bad"}, {"limit": 0}]:
            with self.assertRaises(ValueError):
                solve(nx.Graph(), 0, **options)
