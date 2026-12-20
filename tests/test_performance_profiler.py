import tempfile
import unittest
from pathlib import Path

import networkx as nx

from benchmarks.performance_profiler import (
    diagnostic,
    isolate_block,
    topology,
    witness_probe,
)
from kadapt import es, graph


class PerformanceProfilerTest(unittest.TestCase):
    def test_probe(self):
        g = graph(list("abcde"), es(nx.complete_graph(list("abcde"))))
        blocks, meta = topology(g)
        self.assertEqual(meta, [{"nodes": 5, "edges": 10, "planar": False}])
        r = witness_probe(blocks[0], 2)
        self.assertEqual(len(r["rows"]), 4)
        self.assertTrue(all(not x["planar"] for x in r["rows"]))
        self.assertTrue(
            all(x["witness_edges"] == 10 for x in r["rows"] if x["counterexample"])
        )

    def test_diagnostic_and_profile(self):
        g = nx.complete_graph(list("abcde"))
        original = nx.check_planarity
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.prof"
            r = diagnostic(g, 0.5, 0, 20, path)
            self.assertTrue(path.is_file())
        self.assertIs(nx.check_planarity, original)
        self.assertTrue(r["valid"])
        self.assertLessEqual(r["kept"], 9)
        self.assertGreaterEqual(r["kept"], 4)
        self.assertTrue(r["functions"])
        self.assertTrue(all(x["seconds"] >= 0 and x["calls"] > 0 for x in r["oracle"]))

    def test_isolated_block(self):
        g = nx.complete_graph(list("abcde"))
        g.add_edge("a", "f")
        blocks, _ = topology(g)
        r = isolate_block(g, blocks[0], 0.5, 0, 20)
        self.assertTrue(r["valid"])
        self.assertEqual(r["exterior_edges"], 1)
        self.assertLessEqual(r["kept"], 10)


if __name__ == "__main__":
    unittest.main()
