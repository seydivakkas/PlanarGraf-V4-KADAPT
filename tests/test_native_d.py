import unittest, importlib.util, time
import networkx as nx
from kadapt_v3_native import solve_d, edges
from kadapt_v3_quality import boolean_check
from arastirma import delta


@unittest.skipUnless(importlib.util.find_spec("rustworkx"), "optional native backend")
class NativeTests(unittest.TestCase):
    def test_seed(self):
        for g in (
            nx.complete_graph(8),
            nx.complete_bipartite_graph(5, 6),
            nx.gnp_random_graph(30, 0.25, seed=4),
        ):
            ref, _ = delta(
                g, time.monotonic() + 5, 100, seed=1, planarity_check=boolean_check
            )
            h, _, _ = solve_d(g, 5 * 10**9, seed=1, exchange=False)
            self.assertEqual(edges(h), edges(ref))

    def test_stop(self):
        h, t, s = solve_d(nx.complete_graph(8), observer=lambda s: False)
        self.assertEqual(len(t), 1)
        self.assertTrue(nx.is_tree(h))

    def test_history(self):
        g = nx.freeze(nx.gnp_random_graph(30, 0.3, seed=2))
        h, t, s = solve_d(g, 10**9)
        self.assertEqual(edges(h), t[-1].edges)
        for a, b in zip(t, t[1:]):
            self.assertLess(len(a.edges), len(b.edges))
            self.assertTrue(b.edges <= edges(g))
            self.assertTrue(nx.check_planarity(nx.Graph(list(b.edges)))[0])

    def test_inputs(self):
        for g in (nx.MultiGraph(), nx.DiGraph(), nx.Graph([(1, 1)])):
            with self.assertRaises(ValueError):
                solve_d(g)
