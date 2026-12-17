import unittest
from unittest.mock import patch
import networkx as nx
from kadapt_v3_gain import Cost, reserve, solve_gain
from kadapt_v3_anytime import edges


class TestGain(unittest.TestCase):
    def test_density_and_stall(self):
        self.assertGreater(reserve(20, 90, 0, 0, 0, 100), reserve(20, 25, 0, 0, 0, 100))
        self.assertGreater(
            reserve(20, 50, 0, 30, 1, 100), reserve(20, 50, 1, 0, 1, 100)
        )

    def test_cost(self):
        cost = Cost()
        with patch("kadapt_v3_gain.monotonic_ns", side_effect=[0, 100, 110, 410]):
            cost(nx.Graph())
            cost(nx.Graph())
        self.assertEqual(cost.ns, 150)

    def test_cancel(self):
        for b in (0, 10**9):
            h, t, _ = solve_gain(nx.complete_graph(7), b, observer=lambda s: False)
            self.assertEqual(len(t), 1)
            self.assertTrue(nx.is_tree(h))

    def test_history(self):
        for g in [
            nx.complete_graph(8),
            nx.wheel_graph(9),
            nx.complete_bipartite_graph(5, 6),
        ]:
            h, t, s = solve_gain(nx.freeze(g), 100000000)
            self.assertTrue(nx.check_planarity(h)[0])
            self.assertEqual(edges(h), t[-1].edges)
            self.assertTrue(all(len(a.edges) < len(b.edges) for a, b in zip(t, t[1:])))
            self.assertTrue(0.10 <= s["share"] <= 0.36)
