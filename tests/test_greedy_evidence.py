"""Audit stored evidence independently of the optimization code."""

import csv
import itertools
import json
import unittest
from pathlib import Path

import networkx as nx

from algoritma import ornek


class GreedyEvidenceTest(unittest.TestCase):
    def test_frozen_pairs(self):
        root = Path(__file__).resolve().parents[1] / "benchmarks/evidence/greedy"
        graphs = {n: ornek(n) for n in ["K5", "K3,3", "K6", "K5 + K3,3"]}
        for s in range(3):
            graphs[f"ER12-{s}"] = nx.relabel_nodes(
                nx.gnp_random_graph(12, 0.5, seed=s), str
            )
        for filename in ["before.csv", "after.csv"]:
            expected = set(
                itertools.product(graphs, range(42, 47), ["greedy", "kadapt"])
            )
            totals = {"greedy": 0, "kadapt": 0}
            with (root / filename).open(encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    name, mode = row["graph"], row["mode"]
                    expected.remove((name, int(row["seed"]), mode))
                    g = graphs[name]
                    h = nx.Graph()
                    h.add_nodes_from(g)
                    edges = json.loads(row["edges"])
                    h.add_edges_from(edges)
                    self.assertEqual(len(edges), h.size())
                    self.assertEqual(h.size(), int(row["kept"]))
                    self.assertTrue(all(g.has_edge(*e) for e in edges))
                    self.assertEqual(
                        nx.number_connected_components(g),
                        nx.number_connected_components(h),
                    )
                    self.assertTrue(nx.is_planar(h))
                    self.assertGreater(int(row["elapsed_ns"]), 0)
                    totals[mode] += h.size()
            self.assertFalse(expected)
            self.assertEqual(totals, {"greedy": 610, "kadapt": 613})

    def test_er12_2_optimum(self):
        # A planar 25-edge witness, then rule out all 26, 27 and 28-edge solutions.
        g = nx.gnp_random_graph(12, 0.5, seed=2)
        self.assertEqual(g.size(), 28)
        witness = g.copy()
        witness.remove_edges_from([(0, 8), (4, 9), (5, 11)])
        self.assertEqual(witness.size(), 25)
        self.assertTrue(nx.is_planar(witness))
        for k in range(3):
            for removed in itertools.combinations(g.edges, k):
                h = g.copy()
                h.remove_edges_from(removed)
                self.assertFalse(nx.is_planar(h), removed)
