import json
import random
import threading
import time
import tomllib
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import networkx as nx
import numpy as np

import sunucu
from algoritma import analiz, duzlem_konum, ornek
from arastirma import balancers
from kadapt import block_checker, optimize
from surum import VERSION


class ContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = sunucu.LocalServer(("127.0.0.1", 0), sunucu.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def post(self, expected, headers=None, **args):
        conn = HTTPConnection(*self.server.server_address, timeout=5)
        try:
            conn.request(
                "POST",
                "/api/solve",
                json.dumps({"nodes": ["a"], "edges": [], **args}),
                {"Content-Type": "application/json", **(headers or {})},
            )
            response = conn.getresponse()
            self.assertEqual(
                response.getheader("Content-Type"), "application/json; charset=utf-8"
            )
            raw = response.read()
            payload = json.loads(raw)
            if expected in (200, 400):
                self.assertNotIn(b"\\u00", raw)

            self.assertEqual(response.status, expected, payload)
            return payload
        finally:
            conn.close()

    def test_validation(self):
        for value in ("memory", None, {}, [[]], ["typo"]):
            self.post(400, mode="kadapt", disabled=value)
        for key, value in (
            ("budget", True),
            ("iterations", None),
            ("strategy", "bogus"),
            ("edges", ["ab"]),
        ):
            self.post(400, **{key: value})
        with self.assertRaises(ValueError):
            optimize(ornek("K5"), time.monotonic() + 1, disabled="memory")
        self.post(200, mode="kadapt", disabled=["memory"])

    def test_origin(self):
        self.post(403, {"Origin": "null"})
        self.post(403, {"Origin": "https://example.org"})
        self.post(403, {"Host": "example.org"})
        self.post(403, {"Sec-Fetch-Site": "cross-site"})
        self.post(415, {"Content-Type": "text/plain"})
        self.post(200, {"Origin": f"http://127.0.0.1:{self.server.server_port}"})

    def test_busy_and_serial_lab(self):
        with self.server.solver:
            self.post(429)
        for _ in range(72):
            self.post(200, nodes=["Gümüş"])

    def test_server_error_is_private_and_releases_lock(self):
        for error in (RuntimeError, ValueError):
            with patch("sunucu.solve", side_effect=error("private detail")):
                self.assertNotIn("private detail", self.post(500)["error"])
        self.post(200)

    def test_trace_on_expired_budget(self):
        g = ornek("K5")
        h = g.copy()
        h.remove_edge(*next(iter(g.edges)))
        with (
            patch("sunucu.delta", return_value=(h, {"iterations": 0})),
            patch("sunucu.analiz", side_effect=AssertionError),
            patch("sunucu.time.monotonic", side_effect=[0] + [2] * 100),
        ):
            r = sunucu.solve(
                {"nodes": list(g), "edges": list(g.edges), "mode": "delta", "budget": 1}
            )
        self.assertTrue(r["trace_truncated"] and r["budget_exceeded"])
        self.assertEqual(len(r["steps"]), 1)
        self.assertEqual(r["steps"][0]["sertifika"], [])
        self.assertEqual(len(r["final_edges"]), 9)

    def test_expired_greedy(self):
        g = ornek("K6")
        result = analiz(g, deadline=0)
        self.assertFalse(result["planar_initial"])
        self.assertTrue(nx.is_tree(nx.Graph(result["final_edges"])))

    def test_singular_layout(self):
        g = nx.complete_graph(4)
        pos = duzlem_konum(g)
        with patch("numpy.linalg.solve", side_effect=np.linalg.LinAlgError):
            actual, info = balancers(g, pos, [1] * 5, "edge", time.monotonic() + 10, 1)
        self.assertEqual(pos, actual)
        self.assertIn("Tekil", info["note"])

    def test_block_mutations(self):
        g = nx.complete_graph(8)
        oracle = block_checker(g)
        rng = random.Random(17)
        for i in range(150):
            edges = rng.sample(list(g.edges), i % 29)
            self.assertEqual(oracle(edges), nx.is_planar(nx.Graph(edges)))
            with patch("kadapt.edge_checker", None):
                self.assertEqual(block_checker(g)(edges), oracle(edges))

    def test_version(self):
        with (Path(__file__).resolve().parents[1] / "pyproject.toml").open("rb") as f:
            self.assertEqual(tomllib.load(f)["project"]["version"], VERSION)

    def test_budget_ms(self):
        for invalid in (True, 0, 120001, "250", None):
            self.post(400, budget_ms=invalid)
        self.post(400, budget=1, budget_ms=250)
        for mode in ("quick", "greedy", "kadapt", "delta"):
            self.assertEqual(self.post(200, budget_ms=250, mode=mode)["budget_ms"], 250)
        self.assertEqual(self.post(200, budget_ms=500, mode="quick")["budget_ms"], 250)
