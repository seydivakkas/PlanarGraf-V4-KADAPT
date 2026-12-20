import unittest
from threading import Event
from unittest.mock import patch

import networkx as nx

from benchmarks.r15_anytime import at
from kadapt_v3_anytime import POLICIES, edges, solve_anytime


class AnytimeTests(unittest.TestCase):
    def test_zero_and_precancel(self):
        for g in (
            nx.Graph(),
            nx.empty_graph(5),
            nx.disjoint_union(nx.complete_graph(6), nx.path_graph(4)),
        ):
            for ms, stop in ((0, False), (1000, True)):
                h, trace = solve_anytime(g, ms * 10**6, cancelled=lambda: stop)
                self.assertEqual(len(trace), 1)
                self.assertEqual(trace[0].phase, "forest")
                self.assertEqual(set(h), set(g))
                self.assertEqual(
                    len(h.edges), len(g) - nx.number_connected_components(g)
                )
                self.assertEqual(edges(h), trace[0].edges)

    def test_stop_and_replay(self):
        g = nx.freeze(nx.complete_graph(8))
        for mode in POLICIES:
            for use_event in (True, False):
                stop = Event()
                seen = []

                def observe(s):
                    seen.append(s)
                    if len(seen) == 2:
                        if use_event:
                            stop.set()
                        else:
                            return False

                h, trace = solve_anytime(
                    g, 2 * 10**9, mode, observer=observe, cancelled=stop.is_set
                )
                self.assertEqual(tuple(seen), trace)
                self.assertEqual(len(trace), 2)
                self.assertEqual(edges(h), trace[-1].edges)
                h.clear()
                self.assertGreater(len(trace[-1].edges), len(trace[0].edges))

    def test_nonplanar_rollback_and_lower_score(self):
        g = nx.complete_graph(5)

        def attempts(block, *args, planarity_check, **kwargs):
            candidate = block.copy()
            candidate.remove_edge(0, 1)
            self.assertTrue(planarity_check(candidate)[0])
            candidate.add_edge(0, 1)
            self.assertFalse(planarity_check(candidate)[0])
            candidate.remove_edges_from([(0, 1), (0, 2)])
            self.assertTrue(planarity_check(candidate)[0])

        with patch("kadapt_v3_anytime.delta", attempts):
            h, t = solve_anytime(g, 10**9, "delta_first")
        self.assertEqual([len(s.edges) for s in t], [4, 9])
        self.assertTrue(nx.check_planarity(h)[0])
        self.assertEqual(len(g.edges), 10)

    def test_blocks(self):
        g = nx.disjoint_union(nx.complete_graph(8), nx.complete_bipartite_graph(4, 5))
        g.add_edge(0, 8)
        g.add_node(42)
        h, t = solve_anytime(g, 2 * 10**9)
        self.assertEqual({s.phase for s in t}, {"forest", "ldt_first", "delta_first"})
        self.assertEqual(set(h), set(g))
        for a, b in zip(t, t[1:], strict=False):
            self.assertLess(len(a.edges), len(b.edges))
            self.assertLessEqual(a.ns, b.ns)
            self.assertIn((0, 8), b.edges)
            self.assertTrue(b.edges <= edges(g))
            self.assertTrue(nx.check_planarity(nx.Graph(list(b.edges)))[0])

    def test_boundary(self):
        trace = [{"ns": 100, "edges": [1]}, {"ns": 101, "edges": [1, 2]}]
        self.assertIsNone(at(trace, 99))
        self.assertEqual(at(trace, 100), 1)
        self.assertEqual(at(trace, 101), 2)
