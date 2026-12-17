import unittest
import importlib.util
import networkx as nx
from kadapt_v3_quality import solve_quality, boolean_check


class TestQuality(unittest.TestCase):
    @unittest.skipUnless(
        importlib.util.find_spec("rustworkx"), "optional research dependency"
    )
    def test_atlas(self):
        for g in nx.graph_atlas_g():
            self.assertEqual(boolean_check(g)[0], nx.check_planarity(g)[0])

    def test_bound(self):
        for g in [nx.Graph(), nx.path_graph(2), nx.complete_graph(4)]:
            h, t, s = solve_quality(g, 10**9, native=False)
            self.assertTrue(s["saturated"])
            self.assertEqual(len(g.edges), len(h.edges))

    def test_cancel(self):
        h, t, s = solve_quality(nx.complete_graph(8), 10**9, observer=lambda s: False)
        self.assertTrue(nx.is_tree(h))
        self.assertEqual(len(t), 1)

    @unittest.skipUnless(
        importlib.util.find_spec("rustworkx"), "optional research dependency"
    )
    def test_same_work(self):
        for g in [nx.complete_graph(7), nx.complete_bipartite_graph(5, 5)]:
            traces = []
            for native in [True, False]:
                h, t, s = solve_quality(g, 3 * 10**9, native=native)
                self.assertTrue(nx.check_planarity(h)[0])
                traces.append([x.edges for x in t])
            self.assertEqual(*traces)
