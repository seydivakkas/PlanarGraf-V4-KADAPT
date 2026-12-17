import unittest, json
from sunucu import solve


class ProductTests(unittest.TestCase):
    def setUp(self):
        nodes = list("123456")
        self.data = dict(
            nodes=nodes,
            edges=[[x, y] for x in nodes for y in nodes if x < y],
            mode="v3d",
            search_ms=500,
        )

    def test_proof(self):
        r = json.loads(json.dumps(solve(dict(self.data, proof_ms=250))))
        self.assertEqual(len(r["final_edges"]), 12)
        self.assertEqual(r["bound"], 12)
        self.assertTrue(r["geometry_verified"])
        self.assertTrue(r["research"]["verified"])
        self.assertEqual(r["research"]["certificate"]["gap"], 0)

    def test_native_modes(self):
        for mode in ["v3d", "native_delta"]:
            r = solve(dict(self.data, mode=mode))
            self.assertEqual(r["crossings"], 0)
            self.assertIsNone(r["research"]["certificate"])
            self.assertIsNone(r["bound"])
            self.assertGreater(r["research"]["search_ms"], 0)

    def test_limits(self):
        for option in [
            dict(search_ms=0),
            dict(proof_ms=-1),
            dict(search_ms=True),
            dict(proof_ms=float("nan")),
        ]:
            with self.assertRaises(ValueError):
                solve(dict(self.data, **option))
