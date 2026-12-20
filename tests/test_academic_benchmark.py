import json
import tempfile
import unittest
from pathlib import Path

import networkx as nx

from benchmarks.academic_benchmark import (
    canonical,
    datasets,
    digest,
    execute,
    main,
    sign_flip,
    summarize,
    trial,
)


class AcademicBenchmarkTest(unittest.TestCase):
    def test_datasets(self):
        rows = datasets()
        by_name = {r[0]: r for r in rows}
        self.assertEqual(
            (len(by_name["karate"][1]), len(by_name["karate"][1].edges)), (34, 78)
        )
        self.assertEqual(len(by_name["davis"][1]), 32)
        self.assertTrue(all(s and len(digest(g)) == 64 for _, g, _, s in rows))
        self.assertEqual(
            digest(canonical(nx.complete_graph(5))),
            digest(canonical(nx.complete_graph(5))),
        )

    def test_real_trials(self):
        g = canonical(nx.complete_graph(5))
        for mode in ("greedy", "ldt", "delta", "kadapt", "without_hitting_set"):
            r = trial(g, mode, 42, 1, 20)
            self.assertTrue(r["valid"])
            self.assertLessEqual(r["kept"], 9)
            self.assertGreaterEqual(r["kept"], 4)
            self.assertGreaterEqual(r["seconds"], 0)

    def test_pairing_and_statistics(self):
        g = canonical(nx.complete_graph(5))
        rows = []
        execute(
            [("K5", g, "reference", "test")],
            ["kadapt", "greedy"],
            [1, 2],
            [0.2],
            20,
            rows.append,
        )
        self.assertEqual(len(rows), 4)
        self.assertEqual({r["graph_sha256"] for r in rows}, {digest(g)})
        summary = summarize(rows, [1, 2])
        self.assertEqual(len(summary), 2)
        self.assertTrue(
            all(r["graphs"] == 1 and r["p_holm"] >= r["p_raw"] for r in summary)
        )
        incomplete = summarize(rows[:-1], [1, 2])
        self.assertTrue(all(r["graphs"] == 0 for r in incomplete))
        self.assertEqual(sign_flip([1, 1, 1]), 0.25)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            self.assertEqual(
                main(
                    [
                        "--output",
                        str(out),
                        "--graph",
                        "K5",
                        "--seeds",
                        "42",
                        "--budgets",
                        ".25",
                        "--modes",
                        "kadapt,greedy",
                        "--iterations",
                        "20",
                    ]
                ),
                0,
            )
            self.assertEqual(len((out / "runs.jsonl").read_text().splitlines()), 2)
            m = json.loads((out / "manifest.json").read_text())
            self.assertEqual(m["datasets"][0]["name"], "K5")
            self.assertTrue((out / "paired_statistics.json").exists())
            from benchmarks.audit_results import audit

            self.assertEqual(audit(out), 2)
            rows = [
                json.loads(line)
                for line in (out / "runs.jsonl").read_text().splitlines()
            ]
            rows[0]["kept_edges"] = []
            (out / "runs.jsonl").write_text(
                "\n".join(json.dumps(r) for r in rows) + "\n"
            )
            with self.assertRaises(ValueError):
                audit(out)


if __name__ == "__main__":
    unittest.main()
