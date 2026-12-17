import unittest
import networkx as nx
from time import monotonic_ns
from kadapt_v3_incremental import refine_incremental, solve_incremental, edges


class TestIncremental(unittest.TestCase):
    def test_local(self):
        h = nx.cycle_graph(6)
        h.add_edge(0, 3)
        g = h.copy()
        g.add_edges_from([(1, 5), (2, 4)])
        # Use an actual simple disk example via triangulated atlas below.
        before = edges(h)
        t = monotonic_ns()
        result, trace, s = refine_incremental(g, h, t, t + 10**9)
        self.assertEqual(before, edges(h))
        self.assertEqual(len(trace), 1)
        self.assertEqual(s["copies"], 1)

    def test_reference(self):
        local = 0
        for h in nx.graph_atlas_g():
            if len(h) != 6 or not nx.check_planarity(h)[0]:
                continue
            g = nx.complete_graph(len(h))
            runs = []
            for full in (False, True):
                start = monotonic_ns()
                result, t, s = refine_incremental(
                    g, h, start, start + 5 * 10**9, full=full, cap=8
                )
                local += s["local"]
                self.assertTrue(nx.check_planarity(result)[0])
                self.assertLessEqual(s["attempts"], 7)
                runs.append([x.edges for x in t])
            self.assertEqual(*runs)
        self.assertGreater(local, 0)

    def test_cancel(self):
        h, t, s = solve_incremental(
            nx.complete_graph(7), 10**9, observer=lambda x: False
        )
        self.assertEqual(len(t), 1)
        self.assertEqual(s["full_checks"], 0)

    def test_cap(self):
        g = nx.complete_graph(6)
        h = nx.cycle_graph(6)
        t = monotonic_ns()
        for cap in [0, 1]:
            result, trace, s = refine_incremental(g, h, t, t + 10**9, cap=cap)
            self.assertFalse(trace)
            self.assertEqual(s["copies"], 0)
