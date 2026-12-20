import time
import unittest
from unittest.mock import patch

import networkx as nx

import sunucu
from src.planargraf import multistart_ldt
from src.planargraf.native import native


class QuickTest(unittest.TestCase):
    def test_native_against_atlas(self):
        for g in nx.graph_atlas_g():
            self.assertEqual(native(g)[0], nx.is_planar(g))

    def test_forest_on_expiry(self):
        g = nx.disjoint_union(nx.complete_graph(6), nx.path_graph(3))
        h, r = multistart_ldt(g, 0)
        self.assertEqual(r["iterations"], 0)
        self.assertTrue(nx.is_forest(h))
        self.assertEqual(nx.number_connected_components(h), 2)

    def test_both_backends_without_v2(self):
        g = nx.complete_graph(list("abcde"))
        for fn in (native, None):
            with (
                patch("sunucu.native", fn),
                patch("sunucu.kadapt_optimize", side_effect=AssertionError),
            ):
                r = sunucu.solve(
                    {"mode": "quick", "nodes": list(g), "edges": list(g.edges)}
                )
            self.assertEqual(len(r["final_edges"]), 9)
            self.assertTrue(r["geometry_verified"])
            self.assertEqual(r["research"]["oracle"], "rustworkx" if fn else "networkx")
            self.assertTrue(all(not step["sertifika"] for step in r["steps"]))

    def test_restarts_preserve_components(self):
        g = nx.disjoint_union(nx.complete_graph(5), nx.cycle_graph(5))
        h, _ = multistart_ldt(g, time.monotonic() + 0.08, planarity_check=native)
        self.assertTrue(nx.is_planar(h))
        self.assertTrue(set(h.edges) <= set(g.edges))
        self.assertEqual(nx.number_connected_components(h), 2)


class ConnectivityTest(unittest.TestCase):
    def test_interrupted_delta_joins_only_input_components(self):
        from arastirma import delta

        g = nx.complete_graph(8)
        g.remove_edges_from([(2, 3), (2, 4), (2, 5), (2, 6)])
        g.add_edges_from([(7, 8), (8, 9)])
        g.add_node(10)
        # The first half of the 26 edges is planar but omits the tail.
        with patch("arastirma.tamamla"):
            h, meta = delta(g, time.monotonic() + 2, 2)
        self.assertEqual(meta["iterations"], 2)
        self.assertEqual(h.size(), 15)
        self.assertTrue(nx.is_planar(h))
        self.assertEqual(
            list(nx.connected_components(g)), list(nx.connected_components(h))
        )

    def test_checkpoint_repairs_disconnected_portfolio(self):
        from kadapt import graph, optimize

        g = nx.complete_graph(6)
        edges = set(nx.complete_graph(4).edges)
        snapshots = []
        with patch("kadapt.baseline_portfolio", return_value=(edges, [])):
            h, meta = optimize(
                g,
                time.monotonic() + 1,
                0,
                reuse=False,
                incumbent_observer=lambda t, phase, kept: snapshots.append(
                    (phase, graph(g, kept))
                ),
            )
        self.assertIn("baseline", [name for name, _ in snapshots])
        self.assertTrue(
            all(nx.is_connected(s) and nx.is_planar(s) for _, s in snapshots)
        )
        self.assertEqual(meta["lower_bound"], h.size())

    def test_reserve_bounds(self):
        from src.planargraf.core import validation_reserve

        self.assertEqual(
            [round(validation_reserve(n), 6) for n in (50, 250, 500, 1000)],
            [0.012, 0.030, 0.060, 0.060],
        )
        for value in (-1, float("nan")):
            with self.assertRaises(ValueError):
                multistart_ldt(nx.path_graph(3), 0, reserve=value)

    def test_planar_input_cannot_regress_to_a_forest(self):
        g = nx.relabel_nodes(nx.wheel_graph(30), str)
        for mode in ("quick", "ldt", "delta", "delta_ilp"):
            with self.subTest(mode=mode):
                r = sunucu.solve(
                    {
                        "nodes": list(g),
                        "edges": list(g.edges),
                        "budget_ms": 1,
                        "mode": mode,
                    }
                )
                self.assertEqual(r["removed"], [])
                self.assertEqual(r["bound"], 58)
                self.assertTrue(r["geometry_verified"])

    def test_clean_quick_process_does_not_load_v2(self):
        import subprocess
        import sys
        from pathlib import Path

        subprocess.run(
            [
                sys.executable,
                "-c",
                """
import sys
import sunucu
import networkx as nx
g = nx.complete_graph(list("abcde"))
out = sunucu.solve({"nodes":list(g),"edges":list(g.edges),"mode":"quick"})
assert len(out["final_edges"]) == 9
assert not {"kadapt","engel_ilp","hitting_set","scipy"} & set(sys.modules)
""",
            ],
            cwd=Path(__file__).resolve().parents[1],
            check=True,
        )
