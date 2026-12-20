import unittest
from time import monotonic_ns
from unittest.mock import patch

import networkx as nx

from kadapt_v3_face import edges, refine, solve_face


class FaceTests(unittest.TestCase):
    def setUp(self):
        self.h = nx.cycle_graph(6)
        self.h.add_edge(0, 3)
        self.g = self.h.copy()
        self.g.add_edges_from([(1, 5), (2, 4)])

    def run_case(self, **kw):
        t = monotonic_ns()
        return refine(self.g, self.h, t, t + 10**9, **kw)

    def test_exchange(self):
        old = edges(self.h)
        h, t, s = self.run_case()
        self.assertEqual(edges(self.h), old)
        self.assertEqual(len(t), 1)
        self.assertEqual(len(old - t[0].edges), 1)
        self.assertEqual(len(t[0].edges - old), 2)
        self.assertTrue(nx.check_planarity(h)[0])

    def test_global_limit(self):
        self.g = nx.complete_graph(6)
        for cap in range(6):
            h, t, s = self.run_case(cap=cap)
            self.assertLessEqual(s["calls"], cap)
            self.assertEqual(len(h.edges), 7 + len(t))

    def test_rejection(self):
        old = edges(self.h)
        with patch(
            "kadapt_v3_face.nx.check_planarity",
            side_effect=[nx.check_planarity(self.h), (False, None)],
        ):
            h, t, s = self.run_case(cap=2)
        self.assertEqual(s["rejected"], 1)
        self.assertEqual(edges(h), old)
        self.assertFalse(t)

    def test_cancel(self):
        h, t, s = solve_face(self.g, 10**9, observer=lambda snap: False)
        self.assertEqual(len(t), 1)
        self.assertEqual(s["calls"], 0)
