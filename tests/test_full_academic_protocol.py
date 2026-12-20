import tempfile
import unittest
from pathlib import Path

from benchmarks.academic_benchmark import MODES, datasets, digest
from benchmarks.full_academic_protocol import (
    BUDGETS,
    SEEDS,
    fresh_datasets,
    require_complete,
    run_cohort,
    scientific_report,
)


class FullAcademicProtocolTest(unittest.TestCase):
    def test_frozen_matrix(self):
        original = datasets()
        fresh = fresh_datasets()
        self.assertEqual(len(original) * len(SEEDS) * len(BUDGETS) * len(MODES), 3825)
        self.assertEqual(len(fresh) * len(SEEDS) * len(BUDGETS) * len(MODES), 1020)
        self.assertFalse(
            {digest(g) for _, g, _, _ in original} & {digest(g) for _, g, _, _ in fresh}
        )
        self.assertEqual(
            [digest(g) for _, g, _, _ in fresh],
            [digest(g) for _, g, _, _ in fresh_datasets()],
        )

    def test_real_small_cohort(self):
        data = [r for r in datasets() if r[0] == "K5"]
        with tempfile.TemporaryDirectory() as d:
            result = run_cohort(
                Path(d) / "test",
                data,
                (0,),
                (0.25,),
                ("kadapt", "ldt", "delta"),
                "test",
                "test",
                "smoke",
            )
            self.assertEqual(result["runs"], 3)
            self.assertEqual(len(result["tests"]), 4)
            self.assertIn("SMOKE ONLY", scientific_report([result], True))
            self.assertTrue((Path(d) / "test" / "graph_differences.csv").exists())
        with self.assertRaises(ValueError):
            require_complete(data, [], (0,), (0.25,), ("kadapt",))


if __name__ == "__main__":
    unittest.main()
