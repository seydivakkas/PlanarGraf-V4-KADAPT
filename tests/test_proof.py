import json, unittest
from unittest.mock import patch
import networkx as nx
from kadapt_v3_proof import prove, verify, solve_with_proof


class TestProof(unittest.TestCase):
    def test_disabled(self):
        with patch("kadapt_v3_proof.prove", side_effect=AssertionError):
            h, t, s = solve_with_proof(nx.complete_graph(5), 10**9, native=False)
        self.assertIsNone(s["certificate"])
        self.assertEqual(s["proof_ns"], 0)

    def test_blocks(self):
        g = nx.disjoint_union(nx.complete_graph(5), nx.complete_bipartite_graph(3, 3))
        g.add_edge(0, 5)
        g.add_node(20)
        h = g.copy()
        h.remove_edges_from([(0, 1), (5, 8)])
        c = json.loads(json.dumps(prove(g, h, 10**9)))
        self.assertEqual(c["status"], "optimal")
        self.assertTrue(verify(g, h, c))
        c["upper"] += 1
        with self.assertRaises(ValueError):
            verify(g, h, c)

    def test_packing(self):
        g = nx.complete_graph(5)
        g.remove_edge(0, 1)
        g.add_edges_from([(0, 5), (5, 1)])
        h = g.copy()
        h.remove_edge(0, 2)
        c = prove(g, h, 10**9)
        self.assertTrue(verify(g, h, c))
        self.assertEqual(c["status"], "optimal")
        rows = c["parts"][0]["packing"]
        rows.append(rows[0])
        with self.assertRaises(ValueError):
            verify(g, h, c)

    def test_limits(self):
        g = nx.complete_graph(5)
        with self.assertRaises(ValueError):
            prove(g, g, 10**9)
        h = nx.minimum_spanning_tree(g)
        self.assertEqual(prove(g, h, 0), {"status": "timeout"})
        self.assertEqual(prove(g, h, 10**9)["status"], "bounded")
        self.assertTrue(
            verify(nx.Graph(), nx.Graph(), prove(nx.Graph(), nx.Graph(), 10**9))
        )
