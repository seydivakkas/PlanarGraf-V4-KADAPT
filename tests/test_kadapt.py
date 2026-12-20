import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import itertools
import time
import unittest

import networkx as nx

from algoritma import ORNEKLER, duzlem_konum, geometrik_kontrol, ornek
from arastirma import delta, ldt
from engel_hipergrafi import ConflictHypergraph
from kadapt import baseline_portfolio, clear_cache, es, graph, optimize
from sunucu import solve


class KAdaptTest(unittest.TestCase):
    def verify(self, g, h, r):
        self.assertEqual(set(g), set(h))
        self.assertTrue(es(h) <= es(g))
        self.assertTrue(nx.check_planarity(h)[0])
        self.assertLessEqual(len(h.edges), r["upper_bound"])
        self.assertEqual(r["optimal"], len(h.edges) == r["upper_bound"])
        self.assertEqual(r["gap_edges"], r["upper_bound"] - len(h.edges))

    def test_atlas(self):
        for g in nx.graph_atlas_g():
            g = nx.relabel_nodes(g, str)
            h, r = optimize(g, time.monotonic() + 0.15, 4, strategy="fast", reuse=False)
            self.verify(g, h, r)

    def test_exhaustive_small_optimum(self):
        # Independent enumeration of all edge deletion sizes, only nonplanar atlas graphs through six vertices.
        for g in nx.graph_atlas_g():
            if len(g) > 6 or nx.check_planarity(g)[0]:
                continue
            g = nx.relabel_nodes(g, str)
            ee = list(g.edges)
            opt = None
            for k in range(len(ee) + 1):
                for rem in itertools.combinations(ee, k):
                    x = g.copy()
                    x.remove_edges_from(rem)
                    if nx.check_planarity(x)[0]:
                        opt = len(ee) - k
                        break
                if opt is not None:
                    break
            h, r = optimize(g, time.monotonic() + 1, 10, strategy="exact", reuse=False)
            self.verify(g, h, r)
            self.assertLessEqual(len(h.edges), opt)
            self.assertGreaterEqual(r["upper_bound"], opt)
            if r["optimal"]:
                self.assertEqual(len(h.edges), opt)

    def test_api(self):
        for name in ORNEKLER:
            for strategy in ("fast", "balanced", "exact"):
                g = ornek(name)
                r = solve(
                    {
                        "nodes": list(g),
                        "edges": list(g.edges),
                        "mode": "kadapt",
                        "budget": 1,
                        "iterations": 12,
                        "reuse": False,
                        "strategy": strategy,
                    }
                )
                h = nx.Graph()
                h.add_nodes_from(g)
                h.add_edges_from(r["final_edges"])
                self.verify(g, h, r["research"])
                self.assertFalse(geometrik_kontrol(h, r["positions"]))
                self.assertEqual(len(r["removed"]) + len(h.edges), len(g.edges))
                work = set(es(g))
                for step in r["steps"]:
                    e = tuple(step["kaldirilan"])
                    self.assertIn(e, work)
                    if step["sertifika"]:
                        self.assertIn(e, set(map(tuple, step["sertifika"])))
                        self.assertFalse(
                            nx.check_planarity(nx.Graph(step["sertifika"]))[0]
                        )
                    work.remove(e)
                self.assertEqual(work, es(h))

    def test_reuse_and_edit(self):
        clear_cache()
        g = ornek("K5 + K3,3")
        h, r = optimize(g, time.monotonic() + 1, 20)
        h, r = optimize(g, time.monotonic() + 1, 20)
        self.verify(g, h, r)
        self.assertEqual(r["counters"]["block_cache_hits"], 2)
        g.remove_edge("1", "2")
        h, r = optimize(g, time.monotonic() + 1, 20)
        self.verify(g, h, r)
        self.assertGreaterEqual(r["counters"]["block_cache_hits"], 1)
        g.add_edge("1", "2")
        h, r = optimize(g, time.monotonic() + 1, 20)
        self.verify(g, h, r)
        self.assertTrue(r["optimal"])

    def test_random_and_ablation(self):
        for seed in range(8):
            g = nx.relabel_nodes(nx.gnp_random_graph(12, 0.5, seed=seed), str)
            for disabled in ((), ("memory", "cache", "incremental")):
                h, r = optimize(
                    g, time.monotonic() + 0.35, 12, reuse=False, disabled=disabled
                )
                self.verify(g, h, r)
                self.assertFalse(geometrik_kontrol(h, duzlem_konum(h)))

    def test_exhausted_budget(self):
        g = ornek("K6")
        h, r = optimize(g, time.monotonic() - 1, 0, reuse=False)
        self.verify(g, h, r)

    def test_custom_hybrid_stages_and_presets(self):
        for stage1 in ("kadapt_fast", "greedy", "ldt", "delta", "local"):
            for name in ("K5", "K3,3", "K6", "K5 + K3,3", "Küp (planar)"):
                g = ornek(name)
                cfg = {
                    "name": f"Test-{stage1}",
                    "stage1": stage1,
                    "refine_ops": [
                        "memory",
                        "cache",
                        "batch",
                        "exchange",
                        "destroy_repair",
                        "local_ilp",
                    ],
                    "use_global_ilp": True,
                    "ilp_share": 40,
                    "seed": 42,
                }
                r = solve(
                    {
                        "nodes": list(g),
                        "edges": list(g.edges),
                        "mode": "custom_hybrid",
                        "budget": 2,
                        "iterations": 15,
                        "reuse": False,
                        "custom_hybrid": cfg,
                    }
                )
                h = nx.Graph()
                h.add_nodes_from(g)
                h.add_edges_from(r["final_edges"])
                self.assertEqual(set(g), set(h))
                self.assertTrue(es(h) <= es(g))
                self.assertTrue(nx.check_planarity(h)[0])
                self.assertFalse(geometrik_kontrol(h, r["positions"]))
                self.assertEqual(r["crossings"], 0)
                self.assertEqual(len(r["removed"]) + len(h.edges), len(g.edges))
                self.assertEqual(r["research"]["custom_name"], f"Test-{stage1}")
                self.assertGreaterEqual(len(r["research"]["stages"]), 1)
                kept_seq = [s["kept"] for s in r["research"]["stages"]]
                self.assertEqual(kept_seq, sorted(kept_seq))
                if r["research"]["optimal"]:
                    self.assertEqual(len(h.edges), r["research"]["upper_bound"])
        # Stage1-only without refinement or ILP
        g = ornek("K6")
        r = solve(
            {
                "nodes": list(g),
                "edges": list(g.edges),
                "mode": "custom_hybrid",
                "budget": 1,
                "iterations": 10,
                "reuse": False,
                "custom_hybrid": {
                    "name": "Hızlı Özel",
                    "stage1": "delta",
                    "refine_ops": [],
                    "use_global_ilp": False,
                },
            }
        )
        self.assertTrue(r["geometry_verified"])
        self.assertEqual(len(r["research"]["stages"]), 1)
        # Invalid config raises ValueError
        with self.assertRaises(ValueError):
            solve(
                {
                    "nodes": list(g),
                    "edges": list(g.edges),
                    "mode": "custom_hybrid",
                    "custom_hybrid": {"stage1": "unknown"},
                }
            )
        with self.assertRaises(ValueError):
            solve(
                {
                    "nodes": list(g),
                    "edges": list(g.edges),
                    "mode": "custom_hybrid",
                    "custom_hybrid": {"stage1": "delta", "refine_ops": ["bogus"]},
                }
            )

    def test_baseline_portfolio_safety(self):
        import random
        from collections import Counter

        g = ornek("K6")
        fallback = set(es(nx.minimum_spanning_tree(g)))

        def check(edges, witness=False):
            ok, c = nx.check_planarity(graph(g, edges), counterexample=witness)
            return ok, es(c) if not ok and witness else frozenset()

        best, records = baseline_portfolio(
            g,
            fallback,
            time.monotonic() + 4,
            12,
            random.Random(42),
            check,
            lambda: len(g.edges) + 1,
            Counter(),
        )
        self.assertEqual(
            [r["name"] for r in records], ["ldt", "delta", "multistart", "greedy"]
        )
        self.assertTrue(all(r["valid"] for r in records))
        self.assertTrue(check(best)[0])
        self.assertTrue(best <= es(g))
        self.assertGreaterEqual(
            len(best), max([len(fallback)] + [r["kept"] for r in records])
        )
        incumbents = [len(fallback)] + [r["incumbent_kept"] for r in records]
        self.assertEqual(incumbents, sorted(incumbents))

    def test_baseline_no_time_or_disabled(self):
        for disabled in ((), ("baselines",)):
            g = ornek("K6")
            deadline = time.monotonic() - 1 if not disabled else time.monotonic() + 1
            h, r = optimize(
                g, deadline, 10, strategy="fast", reuse=False, disabled=disabled
            )
            self.verify(g, h, r)
            self.assertTrue(all(not b["baseline_candidates"] for b in r["blocks"]))
            self.assertGreaterEqual(len(h.edges), r["baseline_lower_bound"])

    def test_baseline_integration(self):
        for name in ("K5", "K3,3", "K6", "K5 + K3,3", "Küp (planar)"):
            g = ornek(name)
            h, r = optimize(g, time.monotonic() + 2, 20, strategy="fast", reuse=False)
            self.verify(g, h, r)
            self.assertEqual(
                r["baseline_lower_bound"], sum(b["baseline_kept"] for b in r["blocks"])
            )
            self.assertGreaterEqual(len(h.edges), r["baseline_lower_bound"])
            self.assertEqual(
                r["baseline_gain"], len(h.edges) - r["baseline_lower_bound"]
            )
            for b in r["blocks"]:
                self.assertGreaterEqual(b["kept"], b["baseline_kept"])
                for c in b["baseline_candidates"]:
                    if c["valid"]:
                        self.assertGreaterEqual(b["kept"], c["kept"])
            if nx.check_planarity(g)[0]:
                self.assertEqual(len(h.edges), len(g.edges))
                self.assertTrue(all(not b["baseline_candidates"] for b in r["blocks"]))

    def test_conflict_index_and_overlap(self):
        g = ornek("K6")
        pool = ConflictHypergraph(es(g))
        a = es(g.subgraph(["1", "2", "3", "4", "5"]))
        b = es(g.subgraph(["2", "3", "4", "5", "6"]))
        self.assertTrue(pool.add(a, "delta"))
        self.assertTrue(pool.add(b, "ldt"))
        self.assertFalse(pool.add(a, "cache"))
        self.assertEqual(len(pool), 2)
        self.assertEqual(set(pool.related(a & b)), {a, b})
        self.assertEqual(pool.contained(a), a)
        self.assertIsNone(pool.contained(a - {next(iter(a))}))
        self.assertEqual(pool.heat()[next(iter(a & b))], 2)
        self.assertEqual(len(pool.packing()), 1)
        summary = pool.summary()
        self.assertEqual(summary["types"], {"K5": 2})
        self.assertEqual(summary["certificates"][0]["overlap_count"], 1)
        self.assertEqual(summary["certificates"][0]["overlaps"][0]["shared_edges"], 6)
        self.assertEqual(summary["sources"], {"delta": 1, "cache": 1, "ldt": 1})
        with self.assertRaises(ValueError):
            pool.add([("1", "2")])
        with self.assertRaises(ValueError):
            pool.add([("x", "y")])

    def test_conflict_disjoint_packing(self):
        g = ornek("K5 + K3,3")
        pool = ConflictHypergraph(es(g))
        for comp in nx.connected_components(g):
            pool.add(es(g.subgraph(comp)), "test")
        self.assertEqual(len(pool.packing()), 2)
        self.assertEqual(pool.summary()["types"], {"K5": 1, "K3,3": 1})
        self.assertTrue(pool.summary(limit=1)["truncated"])

    def test_research_shared_oracle(self):
        g = ornek("K6")
        pool = ConflictHypergraph(es(g))
        requests = []

        def oracle(h):
            requests.append(es(h))
            ok, c = nx.check_planarity(h, counterexample=True)
            if not ok:
                pool.add(es(c), "research")
            return ok, c

        for f in (delta, ldt):
            before = len(requests)
            h, meta = f(g, time.monotonic() + 2, 20, planarity_check=oracle)
            self.assertEqual(meta["planarity_calls"], len(requests) - before)
            self.assertEqual(meta["planarity_count_kind"], "oracle_requests")
            self.assertTrue(nx.check_planarity(h)[0])
        self.assertGreater(len(pool), 0)

    def test_conflict_summary_integration(self):
        clear_cache()
        g = ornek("K5 + K3,3")
        for _ in range(2):
            h, r = optimize(g, time.monotonic() + 2, 20, reuse=True)
            self.verify(g, h, r)
            for b in r["blocks"]:
                s = b["conflict_hypergraph"]
                self.assertEqual(s["certificate_count"], b["certificates"])
                self.assertGreaterEqual(s["packing_lower_bound"], 1)
                self.assertLessEqual(b["upper"], b["edges"] - s["packing_lower_bound"])
                for cert in s["certificates"]:
                    self.assertFalse(nx.check_planarity(nx.Graph(cert["edges"]))[0])

    def test_hitting_set_exact_and_bruteforce(self):
        from hitting_set import solve_hitting_set

        # Triangle of constraints: packing=1, minimum cover=2.
        a, b, c = ("1", "2"), ("1", "3"), ("2", "3")
        rows = [{a, b}, {b, c}, {a, c}]
        r = solve_hitting_set(rows, time.monotonic() + 2)
        self.assertTrue(r["optimal"])
        self.assertEqual(r["lower_bound"], 2)
        self.assertEqual(r["upper_bound"], 2)
        for seed in range(12):
            import random

            rng = random.Random(seed)
            universe = [("x", str(i)) for i in range(6)]
            rows = [set(rng.sample(universe, rng.randint(1, 4))) for _ in range(8)]
            opt = next(
                k
                for k in range(7)
                if any(
                    all(w.intersection(c) for w in rows)
                    for c in itertools.combinations(universe, k)
                )
            )
            r = solve_hitting_set(rows, time.monotonic() + 2)
            self.assertTrue(r["optimal"])
            self.assertEqual(r["lower_bound"], opt)
            self.assertEqual(r["upper_bound"], opt)
            self.assertTrue(all(w.intersection(r["removed"]) for w in rows))

    def test_hitting_set_budget_and_validation(self):
        from hitting_set import solve_hitting_set

        a, b, c = ("1", "2"), ("1", "3"), ("2", "3")
        rows = [{a, b}, {b, c}, {a, c}]
        for deadline, cap in ((time.monotonic() - 1, 5000), (time.monotonic() + 2, 0)):
            r = solve_hitting_set(rows, deadline, max_states=cap)
            self.assertFalse(r["optimal"])
            self.assertEqual(r["lower_bound"], 1)
            self.assertTrue(all(w.intersection(r["removed"]) for w in rows))
        with self.assertRaises(ValueError):
            solve_hitting_set(rows, time.monotonic() + 1, incumbent={a})
        with self.assertRaises(ValueError):
            solve_hitting_set([set()], time.monotonic() + 1)
        self.assertTrue(solve_hitting_set([], time.monotonic() - 1)["optimal"])

    def test_hitting_set_constraint_generation(self):
        from hitting_set import repair_with_hitting_set

        g = ornek("K6")
        E = es(g)
        pool = ConflictHypergraph(E)
        pool.add(es(g.subgraph(["1", "2", "3", "4", "5"])), "test")
        incumbent = es(nx.minimum_spanning_tree(g))

        def check(F, witness=False):
            ok, c = nx.check_planarity(graph(g, F), counterexample=witness)
            return ok, es(c) if not ok and witness else frozenset()

        best, lower, records = repair_with_hitting_set(
            pool, E, incumbent, time.monotonic() + 4, check, max_rounds=8
        )
        self.assertTrue(records)
        self.assertTrue(records[0]["pool_optimal"])
        self.assertFalse(records[0]["candidate_planar"])  # 14 edges on six vertices
        self.assertGreater(records[0]["new_certificates"], 0)
        self.assertTrue(check(best)[0])
        self.assertGreaterEqual(len(best), len(incumbent))
        self.assertLessEqual(lower, 3)  # K6 optimum deletes exactly 3
        self.assertGreaterEqual(lower, 1)
        self.assertEqual(
            [r["incumbent_kept"] for r in records],
            sorted(r["incumbent_kept"] for r in records),
        )

    def test_hitting_set_disabled_and_bounds(self):
        g = nx.relabel_nodes(nx.gnp_random_graph(12, 0.5, seed=4), str)
        for disabled in ((), ("hitting_set",)):
            h, r = optimize(
                g,
                time.monotonic() + 1,
                12,
                strategy="balanced",
                reuse=False,
                disabled=disabled,
            )
            self.verify(g, h, r)
            for b in r["blocks"]:
                if disabled:
                    self.assertFalse(b["hitting_set"])
                for row in b["hitting_set"]:
                    self.assertLessEqual(
                        b["upper"], b["edges"] - row["deletion_lower_bound"]
                    )
                    self.assertGreaterEqual(b["kept"], row["incumbent_kept"])

    def test_guided_delta_real_conflict_split(self):
        import random

        from engel_delta import guided_delta

        g = ornek("K6")
        E = es(g)
        pool = ConflictHypergraph(E)
        pool.add(es(g.subgraph(["1", "2", "3", "4", "5"])), "test")
        initial = es(nx.minimum_spanning_tree(g))
        actual = []

        def check(F, witness=False):
            self.assertTrue(set(F) <= E)
            actual.append(frozenset(F))
            ok, c = nx.check_planarity(graph(g, F), counterexample=witness)
            return ok, es(c) if not ok and witness else frozenset()

        best, r = guided_delta(
            E,
            initial,
            pool,
            time.monotonic() + 5,
            check,
            random.Random(42),
            max_requests=80,
        )
        self.assertEqual(r["requests"], len(actual))
        self.assertEqual(r["accepted_groups"] + r["rejected_groups"], r["requests"])
        self.assertGreater(r["conflict_splits"], 0)
        self.assertTrue(nx.check_planarity(graph(g, best))[0])
        self.assertGreaterEqual(len(best), len(initial))
        self.assertLessEqual(len(best), 12)
        self.assertEqual(r["gain"], len(best) - len(initial))
        seq = [x["best_kept"] for x in r["trace"]]
        self.assertEqual(seq, sorted(seq))

    def test_guided_delta_limits_and_safe_incumbent(self):
        import random

        from engel_delta import guided_delta

        g = ornek("K6")
        E = es(g)
        initial = es(nx.minimum_spanning_tree(g))
        pool = ConflictHypergraph(E)

        def forbidden(*args):
            self.fail("Oracle should not be called")

        for deadline, cap in ((time.monotonic() - 1, 80), (time.monotonic() + 2, 0)):
            best, r = guided_delta(
                E,
                initial,
                pool,
                deadline,
                forbidden,
                random.Random(42),
                max_requests=cap,
            )
            self.assertEqual(best, set(initial))
            self.assertEqual(r["requests"], 0)
        with self.assertRaises(ValueError):
            guided_delta(
                E,
                {("x", "y")},
                pool,
                time.monotonic() + 1,
                forbidden,
                random.Random(42),
            )

    def test_guided_delta_partition_and_priority(self):
        from engel_delta import _priority, _split

        g = ornek("K6")
        E = es(g)
        pool = ConflictHypergraph(E)
        w = es(g.subgraph(["1", "2", "3", "4", "5"]))
        pool.add(w, "test")
        a, b = sorted(w)[:2]
        current = set(w) - {a, b}
        group = {a, b, ("1", "6")}
        parts, guided = _split(pool, current, group, w)
        self.assertTrue(guided)
        self.assertEqual(set.union(*parts), group)
        self.assertFalse(parts[0] & parts[1])
        self.assertEqual(len(parts[1]), 1)
        self.assertTrue(parts[1] <= w)
        self.assertLess(
            _priority(pool, current, {("1", "6")}, set()),
            _priority(pool, current, {a, b}, set()),
        )

    def test_guided_delta_ablation_and_api(self):
        g = nx.relabel_nodes(nx.gnp_random_graph(12, 0.5, seed=4), str)
        for disabled in ((), ("guided_delta",)):
            h, r = optimize(
                g,
                time.monotonic() + 1,
                12,
                strategy="balanced",
                reuse=False,
                disabled=disabled,
            )
            self.verify(g, h, r)
            for b in r["blocks"]:
                if disabled:
                    self.assertFalse(b["guided_delta"])
                for row in b["guided_delta"]:
                    self.assertGreaterEqual(row["kept"], row["initial_kept"])
                    self.assertGreaterEqual(b["kept"], row["kept"])
                    self.assertLessEqual(row["planarity_calls"], row["requests"])
        k = ornek("K6")
        r = solve(
            {
                "nodes": list(k),
                "edges": list(k.edges),
                "mode": "custom_hybrid",
                "budget": 2,
                "iterations": 15,
                "reuse": False,
                "custom_hybrid": {
                    "stage1": "greedy",
                    "refine_ops": ["guided_delta"],
                    "use_global_ilp": False,
                },
            }
        )
        self.assertTrue(r["geometry_verified"])
        self.assertIn("guided_delta", r["research"]["config"]["refine_ops"])

    def test_multi_exchange_real_k5(self):
        import random

        from coklu_kenar_degisim import multi_edge_exchange

        g = ornek("K5")
        E = es(g)
        pool = ConflictHypergraph(E)
        pool.add(E, "test")
        # Eight-edge planar subgraph: adding both missing edges creates K5.
        initial = set(E) - {("1", "2"), ("1", "3")}
        self.assertTrue(nx.check_planarity(graph(g, initial))[0])
        calls = []

        def check(F, witness=False):
            calls.append(frozenset(F))
            ok, c = nx.check_planarity(graph(g, F), counterexample=witness)
            return ok, es(c) if not ok and witness else frozenset()

        best, r = multi_edge_exchange(
            E,
            initial,
            pool,
            time.monotonic() + 3,
            check,
            random.Random(42),
            bound=lambda: 9,
        )
        self.assertEqual(len(best), 9)
        self.assertTrue(nx.check_planarity(graph(g, best))[0])
        self.assertEqual(r["gain"], 1)
        self.assertGreater(r["branches"], 0)
        self.assertEqual(r["requests"], len(calls))
        self.assertEqual(len(r["trace"][0]["added"]), 2)
        self.assertEqual(len(r["trace"][0]["removed"]), 1)
        self.assertEqual(r["trace"][0]["gain"], 1)

    def test_multi_exchange_limits_and_adaptation(self):
        import random

        from coklu_kenar_degisim import multi_edge_exchange

        g = ornek("K6")
        E = es(g)
        pool = ConflictHypergraph(E)
        initial = set(es(nx.minimum_spanning_tree(g)))

        def forbidden(*args):
            self.fail("Unexpected oracle call")

        for deadline, cap in ((time.monotonic() - 1, 80), (time.monotonic() + 1, 0)):
            best, r = multi_edge_exchange(
                E,
                initial,
                pool,
                deadline,
                forbidden,
                random.Random(42),
                max_requests=cap,
            )
            self.assertEqual(best, initial)
            self.assertEqual(r["requests"], 0)

        def check(F, witness=False):
            ok, c = nx.check_planarity(graph(g, F), counterexample=witness)
            return ok, es(c) if not ok and witness else frozenset()

        best, r = multi_edge_exchange(
            E,
            initial,
            pool,
            time.monotonic() + 3,
            check,
            random.Random(42),
            max_requests=20,
        )
        self.assertTrue(nx.check_planarity(graph(g, best))[0])
        self.assertGreaterEqual(len(best), len(initial))
        self.assertLessEqual(r["requests"], 20)
        self.assertEqual(
            [x["kept"] for x in r["trace"]], sorted(x["kept"] for x in r["trace"])
        )
        for x in r["trace"]:
            self.assertGreaterEqual(x["width"], 2)
            self.assertLessEqual(x["width"], 4)
            if x["gain"]:
                self.assertLess(len(x["removed"]), len(x["added"]))
                self.assertEqual(x["next_width"], 2)

    def test_multi_exchange_ablation_and_api(self):
        g = nx.relabel_nodes(nx.gnp_random_graph(12, 0.5, seed=4), str)
        for disabled in ((), ("multi_exchange",)):
            h, r = optimize(
                g,
                time.monotonic() + 1,
                12,
                strategy="balanced",
                reuse=False,
                disabled=disabled,
            )
            self.verify(g, h, r)
            for b in r["blocks"]:
                if disabled:
                    self.assertFalse(b["multi_exchange"])
                for row in b["multi_exchange"]:
                    self.assertGreaterEqual(row["kept"], row["initial_kept"])
                    self.assertGreaterEqual(b["kept"], row["kept"])
                    self.assertLessEqual(row["planarity_calls"], row["requests"])
        k = ornek("K6")
        r = solve(
            {
                "nodes": list(k),
                "edges": list(k.edges),
                "mode": "custom_hybrid",
                "budget": 2,
                "iterations": 15,
                "reuse": False,
                "custom_hybrid": {
                    "stage1": "greedy",
                    "refine_ops": ["multi_exchange"],
                    "use_global_ilp": False,
                },
            }
        )
        self.assertTrue(r["geometry_verified"])
        self.assertIn("multi_exchange", r["research"]["config"]["refine_ops"])

    def test_conflict_ilp_region_selection(self):
        from engel_ilp import select_region

        g = ornek("K6")
        E = es(g)
        pool = ConflictHypergraph(E)
        w1 = es(g.subgraph(["1", "2", "3", "4", "5"]))
        w2 = es(g.subgraph(["1", "2", "3", "4", "6"]))
        pool.add(w1, "test")
        pool.add(w2, "test")
        base = E - {("1", "2"), ("1", "3"), ("5", "6")}
        region = select_region(E, base, pool, max_edges=5)
        self.assertEqual(len(region), 5)
        self.assertIn(("1", "2"), region)
        self.assertTrue(region <= E)
        self.assertEqual(region, select_region(E, base, pool, max_edges=5))
        self.assertEqual(
            select_region(E, base, pool, max_edges=1, offset=1), frozenset({("1", "3")})
        )
        self.assertFalse(select_region(E, E, pool))

    def test_conflict_ilp_real_k5_and_fixed_edges(self):
        from engel_ilp import repair_region

        g = ornek("K5")
        E = es(g)
        pool = ConflictHypergraph(E)
        pool.add(E, "test")
        base = E - {("1", "2"), ("1", "3")}
        calls = []

        def check(F, witness=False):
            calls.append(frozenset(F))
            ok, c = nx.check_planarity(graph(g, F), counterexample=witness)
            return ok, es(c) if not ok and witness else frozenset()

        best, r = repair_region(
            E, base, pool, time.monotonic() + 5, check, 9, max_edges=10
        )
        self.assertEqual(len(best), 9)
        self.assertEqual(r["gain"], 1)
        self.assertEqual(r["requests"], len(calls))
        self.assertTrue(nx.check_planarity(graph(g, best))[0])
        # Restricted case: outside region is fixed for every candidate.
        calls.clear()
        best, r = repair_region(
            E, base, pool, time.monotonic() + 5, check, 9, max_edges=3
        )
        region = frozenset(map(tuple, r["region"]))
        self.assertEqual(best - region, base - region)
        self.assertTrue(all(c - region == base - region for c in calls))
        self.assertLessEqual(r["region_edges"], 3)

    def test_conflict_ilp_new_cuts_and_timeout(self):
        from engel_ilp import repair_region

        g = ornek("K6")
        E = es(g)
        pool = ConflictHypergraph(E)
        pool.add(es(g.subgraph(["1", "2", "3", "4", "5"])), "test")
        base = es(nx.minimum_spanning_tree(g))

        def check(F, witness=False):
            ok, c = nx.check_planarity(graph(g, F), counterexample=witness)
            return ok, es(c) if not ok and witness else frozenset()

        best, r = repair_region(
            E, base, pool, time.monotonic() + 5, check, 15, max_rounds=4
        )
        self.assertTrue(r["rounds"])
        self.assertFalse(r["rounds"][0]["candidate_planar"])
        self.assertGreater(r["new_certificates"], 0)
        self.assertTrue(nx.check_planarity(graph(g, best))[0])
        self.assertGreaterEqual(len(best), len(base))

        def forbidden(*args):
            self.fail("Unexpected oracle call")

        best, r = repair_region(E, base, pool, time.monotonic() - 1, forbidden, 15)
        self.assertEqual(best, set(base))
        self.assertEqual(r["milp_calls"], 0)
        self.assertEqual(r["stop_reason"], "deadline")

    def test_conflict_ilp_api_and_ablation(self):
        g = nx.relabel_nodes(nx.gnp_random_graph(12, 0.5, seed=4), str)
        for disabled in ((), ("local_ilp",)):
            h, r = optimize(
                g,
                time.monotonic() + 1,
                12,
                strategy="balanced",
                reuse=False,
                disabled=disabled,
            )
            self.verify(g, h, r)
            for b in r["blocks"]:
                if disabled:
                    self.assertFalse(b["local_ilp"])
                for row in b["local_ilp"]:
                    self.assertGreaterEqual(b["kept"], row["kept"])
                    self.assertGreaterEqual(row["kept"], row["initial_kept"])
                    self.assertLessEqual(row["region_edges"], 30)
                    self.assertLessEqual(row["planarity_calls"], row["requests"])
        k = ornek("K6")
        r = solve(
            {
                "nodes": list(k),
                "edges": list(k.edges),
                "mode": "custom_hybrid",
                "budget": 2,
                "iterations": 15,
                "reuse": False,
                "custom_hybrid": {
                    "stage1": "greedy",
                    "refine_ops": ["local_ilp"],
                    "use_global_ilp": False,
                },
            }
        )
        self.assertTrue(r["geometry_verified"])
        self.assertIn("local_ilp", r["research"]["config"]["refine_ops"])

    def test_controller_exploration_reward_and_budget(self):
        from adaptif_kontrolcu import AdaptiveController

        c = AdaptiveController(["batch", "local_ilp"])
        a = c.choose(1, 5, 4, 2)
        self.assertEqual(a[0], "batch")
        self.assertEqual(a[2], "explore")
        self.assertGreater(a[1], 0)
        self.assertLessEqual(a[1], 1)
        zero = c.observe("batch", a[1], 0.01, 0, 0, 0, 1, 1, 0)
        self.assertEqual(zero, 0)
        b = c.choose(1, 5, 4, 2)
        self.assertEqual(b[0], "local_ilp")
        positive = c.observe("local_ilp", b[1], 0.01, 0, 1, 2, 1, 1, 1)
        self.assertGreater(positive, 0)
        decision = c.choose(1, 5, 4, 2)
        self.assertEqual(decision[0], "local_ilp")
        self.assertEqual(decision[2], "adaptive")
        self.assertGreater(decision[1], b[1])
        self.assertIsNone(c.choose(0, 5, 4, 2))
        self.assertIsNone(c.choose(1, 0, 4, 2))
        self.assertEqual(c.summary()["selections"], 2)

    def test_controller_eligibility_and_cost(self):
        from adaptif_kontrolcu import AdaptiveController

        c = AdaptiveController(["hitting_set", "multi_exchange", "global_ilp"], "exact")
        self.assertEqual(c.choose(1, 2, 1, 0)[0], "global_ilp")
        d = AdaptiveController(["multi_exchange", "hitting_set"])
        self.assertIsNone(d.choose(1, 2, 1, 0))
        a = d.observe("multi_exchange", 0.1, 0.01, 1, 0, 0, 1, 1, 0)
        b = d.observe("multi_exchange", 0.1, 0.2, 1, 0, 0, 20, 20, 1)
        self.assertGreater(a, b)
        self.assertEqual(d.summary()["operators"]["multi_exchange"]["overruns"], 1)

    def test_controller_integration(self):
        g = nx.relabel_nodes(nx.gnp_random_graph(12, 0.5, seed=4), str)
        h, r = optimize(
            g,
            time.monotonic() + 2,
            20,
            strategy="balanced",
            reuse=False,
            disabled=("local_ilp", "global_ilp"),
        )
        self.verify(g, h, r)
        for b in r["blocks"]:
            c = b["controller"]
            self.assertNotIn("local_ilp", c["operators"])
            self.assertNotIn("global_ilp", c["operators"])
            self.assertEqual(
                c["selections"], sum(x["calls"] for x in c["operators"].values())
            )
        self.assertEqual(
            sum(x["calls"] for x in r["operators"].values()),
            sum(b["controller"]["selections"] for b in r["blocks"]),
        )
        for row in r["trace"]:
            self.assertGreater(row["allocated_seconds"], 0)
            self.assertGreaterEqual(row["reward"], 0)
            self.assertLessEqual(row["planarity_calls"], row["oracle_requests"])
            self.assertGreaterEqual(row["bound_gain"], 0)

    def test_optimality_fractional_packing(self):
        from optimalite import fractional_packing

        a, b, c = ("1", "2"), ("1", "3"), ("2", "3")
        rows = [{a, b}, {a, c}, {b, c}]
        result = fractional_packing(rows)
        self.assertEqual(result["lower_bound"], 2)
        usage = {}
        for row in result["weights"]:
            for e in map(tuple, row["edges"]):
                usage[e] = usage.get(e, 0) + row["units"]
        self.assertTrue(all(x <= result["scale"] for x in usage.values()))
        self.assertEqual(sum(r["units"] for r in result["weights"]), result["units"])
        self.assertEqual(fractional_packing([])["lower_bound"], 0)

    def test_optimality_ledger_sources_and_scope(self):
        from optimalite import BoundLedger, aggregate

        ledger = BoundLedger(6, 15)
        ledger.feasible(10)
        self.assertEqual(ledger.upper, 12)
        self.assertFalse(ledger.global_dual(-10, 0, scope="local"))
        self.assertFalse(ledger.global_dual(float("nan"), 0))
        self.assertFalse(ledger.global_dual(-9, 0))
        self.assertEqual(ledger.upper, 12)
        self.assertTrue(ledger.global_dual(-10.2, 1))
        self.assertEqual(ledger.upper, 11)
        ledger.hitting_set(4)
        ledger.feasible(11)
        result = ledger.summary()
        self.assertTrue(result["optimal"])
        self.assertEqual(result["proof_kind"], "combinatorial")
        self.assertEqual(result["gap_edges"], 0)
        with self.assertRaises(RuntimeError):
            ledger.feasible(12)
        self.assertEqual(aggregate([result, result])["upper_bound"], 22)
        self.assertTrue(aggregate([])["optimal"])
        self.assertEqual(BoundLedger(7, 15, triangle_free=True).upper, 10)

    def test_optimality_real_blocks_and_cache(self):
        clear_cache()
        g = ornek("K5 + K3,3")
        for _ in range(2):
            h, r = optimize(g, time.monotonic() + 2, 20, reuse=True)
            self.verify(g, h, r)
            self.assertEqual(r["optimality"]["upper_bound"], r["upper_bound"])
            self.assertEqual(r["optimality"]["lower_bound"], len(h.edges))
            self.assertEqual(r["optimality"]["optimal"], r["optimal"])
            for b in r["blocks"]:
                o = b["optimality"]
                self.assertEqual(o["lower_bound"], b["kept"])
                self.assertEqual(o["upper_bound"], min(o["sources"].values()))
                self.assertEqual(o["upper_bound"], b["upper"])
                for step in o["history"]:
                    self.assertLess(step["upper"], step["previous"])
                if b["cache_hit"]:
                    self.assertIn("identical_block_cache", o["sources"])
        self.assertEqual(len(h.edges), 17)

    def test_optimality_bounds_on_small_real_graphs(self):
        # Independent optimum enumeration, check every reported upper bound.
        for g in nx.graph_atlas_g():
            if len(g) > 6 or nx.check_planarity(g)[0]:
                continue
            g = nx.relabel_nodes(g, str)
            E = sorted(es(g))
            opt = next(
                len(E) - k
                for k in range(len(E) + 1)
                if any(
                    nx.check_planarity(graph(g, set(E) - set(r)))[0]
                    for r in itertools.combinations(E, k)
                )
            )
            h, r = optimize(g, time.monotonic() + 0.5, 6, reuse=False, strategy="fast")
            self.verify(g, h, r)
            self.assertGreaterEqual(r["optimality"]["upper_bound"], opt)
            if r["optimality"]["optimal"]:
                self.assertEqual(len(h.edges), opt)

    def test_incremental_exact_skip_and_cold(self):
        clear_cache()
        g = ornek("K5 + K3,3")
        h, r = optimize(g, time.monotonic() + 3, 20, reuse=True)
        self.verify(g, h, r)
        self.assertTrue(r["optimal"])
        h2, r2 = optimize(g, time.monotonic() - 1, 0, reuse=True)
        self.verify(g, h2, r2)
        self.assertEqual(es(h), es(h2))
        self.assertEqual(r2["incremental"]["skipped_optimal_blocks"], 2)
        self.assertEqual(r2["counters"].get("oracle_requests", 0), 0)
        self.assertEqual(r2["counters"]["planarity_calls"], 1)
        for kwargs in ({"reuse": False}, {"reuse": True, "disabled": ["incremental"]}):
            h3, r3 = optimize(g, time.monotonic() - 1, 0, **kwargs)
            self.verify(g, h3, r3)
            self.assertFalse(r3["incremental"]["enabled"])
            self.assertEqual(r3["incremental"]["identical_blocks"], 0)

    def test_incremental_merge_split_and_deleted_certificates(self):
        clear_cache()
        g = nx.Graph()
        g.add_edges_from(nx.complete_graph(["a", "b", "c", "d", "e"]).edges)
        g.add_edges_from(nx.complete_graph(["f", "g", "h", "i", "j"]).edges)
        g.add_edge("a", "f")
        h, r = optimize(g, time.monotonic() + 3, 20, reuse=True)
        self.verify(g, h, r)
        self.assertTrue(r["optimal"])
        g.add_edge("b", "g")  # two blocks + bridge now form one biconnected block
        h, r = optimize(g, time.monotonic() + 3, 20, reuse=True)
        self.verify(g, h, r)
        self.assertEqual(len(r["blocks"]), 1)
        i = r["blocks"][0]["incremental"]
        self.assertEqual(i["kind"], "overlap")
        self.assertGreaterEqual(i["matched_blocks"], 3)
        self.assertGreaterEqual(i["reused_certificates"], 2)
        self.assertNotIn(
            "identical_block_cache", r["blocks"][0]["optimality"]["sources"]
        )
        g.remove_edge("b", "g")
        g.remove_edge("a", "b")
        h, r = optimize(g, time.monotonic() + 3, 20, reuse=True)
        self.verify(g, h, r)
        self.assertGreaterEqual(r["incremental"]["identical_blocks"], 1)
        self.assertTrue(
            any(b["incremental"]["discarded_certificates"] > 0 for b in r["blocks"])
        )
        self.assertTrue(
            all(
                tuple(e) in es(g)
                for b in r["blocks"]
                for w in b["conflict_hypergraph"]["certificates"]
                for e in w["edges"]
            )
        )

    def test_incremental_cache_capacity_and_safe_union(self):
        from artimli_optimizasyon import IncrementalCache, restore_candidate, reuse_plan

        g = ornek("K5")
        E = es(g)
        a, b = sorted(E)[:2]
        # Two distinct planar subsets have a nonplanar union.
        f1 = E - {a}
        f2 = E - {b}
        cache = IncrementalCache(2)
        for f in (f1, f2):
            cache.store((tuple(sorted(g)), tuple(sorted(f))), f, len(f), [])
        key = (tuple(sorted(g)), tuple(sorted(E)))
        exact, parts, ws, info = reuse_plan(key, cache.snapshot())
        self.assertIsNone(exact)
        self.assertEqual(len(parts), 2)
        self.assertEqual(info["surviving_edges"], 10)
        best = restore_candidate(
            es(nx.minimum_spanning_tree(g)),
            parts,
            E,
            lambda F: (nx.check_planarity(graph(g, F))[0], None),
            time.monotonic() + 2,
            time.monotonic,
        )
        self.assertEqual(len(best), 9)
        self.assertTrue(nx.check_planarity(graph(g, best))[0])
        cache.store(key, best, 9, [E])
        self.assertEqual(len(cache.snapshot()), 2)
        cache.store(key, E - {a, b}, 10, [E])
        self.assertEqual(len(cache.snapshot()[key].kept), 9)
        self.assertEqual(cache.snapshot()[key].upper, 9)
        cache.clear()
        self.assertFalse(cache.snapshot())

    def test_v5_baseline_before_witness_extraction(self):
        from unittest.mock import patch

        g = ornek("K5")
        real = nx.check_planarity
        events = []

        def oracle(h, *args, **kwargs):
            events.append((len(h.edges), kwargs.get("counterexample", False)))
            return real(h, *args, **kwargs)

        with patch("kadapt.nx.check_planarity", side_effect=oracle):
            h, r = optimize(
                g,
                time.monotonic() + 3,
                20,
                reuse=False,
                witness_policy="eager",
                portfolio_policy="fixed",
            )
        self.verify(g, h, r)
        self.assertEqual(events[0], (10, False))
        self.assertTrue(any(n == 10 and witness for n, witness in events))
        self.assertEqual(r["blocks"][0]["baseline_candidates"][0]["name"], "ldt")
        self.assertEqual(r["algorithm"], "K-ADAPT V2")
        self.assertEqual(len(h.edges), 9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
