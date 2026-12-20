import itertools
import time
import unittest

import networkx as nx

from engel_butcesi import WitnessBudget
from engel_hipergrafi import ConflictHypergraph
from kadapt import es, graph, optimize


class WitnessBudgetTest(unittest.TestCase):
    def test_completed_witness(self):
        g = nx.complete_graph(list("abcdef"))
        E = es(g)
        b = WitnessBudget(4)
        w = b.extract(
            E, time.monotonic() + 1, lambda F: nx.check_planarity(graph(g, F))[0]
        )
        self.assertTrue(w <= E)
        self.assertTrue(ConflictHypergraph(E).add(w, "test"))
        self.assertFalse(nx.check_planarity(graph(g, w))[0])
        self.assertTrue(all(nx.check_planarity(graph(g, w - {e}))[0] for e in w))
        self.assertEqual(b.summary()["completed"], 1)

    def test_interruption_never_returns_partial(self):
        g = nx.complete_graph(list("abcdef"))
        clock = [0.0]
        b = WitnessBudget(4, clock=lambda: clock[0])

        def planar(F):
            clock[0] += 0.6
            return nx.check_planarity(graph(g, F))[0]

        self.assertFalse(b.extract(es(g), 1.0, planar))
        self.assertEqual(b.summary()["interrupted"], 1)
        self.assertEqual(b.summary()["completed"], 0)
        self.assertFalse(b.extract(es(g), 2.0, planar))
        self.assertEqual(b.summary()["deferred"], 1)

    def test_zero_budget_and_bounds(self):
        g = nx.complete_graph(list("abcdef"))
        for policy in ("eager", "budgeted"):
            for budget in (-1.0, 0.001, 0.25):
                h, r = optimize(
                    g, time.monotonic() + budget, 20, reuse=False, witness_policy=policy
                )
                self.assertTrue(nx.check_planarity(h)[0])
                self.assertTrue(es(h) <= es(g))
                self.assertLessEqual(len(h.edges), 12)
                self.assertGreaterEqual(r["upper_bound"], 12)
                self.assertEqual(r["witness_policy"], policy)
                for b in r["blocks"]:
                    if policy == "budgeted":
                        w = b["witness_budget"]
                        self.assertEqual(
                            w["attempts"], w["completed"] + w["interrupted"]
                        )
                        self.assertEqual(w["requests"], w["attempts"] + w["deferred"])

    def test_hitting_set_rejects_without_certificate(self):
        from hitting_set import repair_with_hitting_set

        g = nx.complete_graph(list("abcdef"))
        E = es(g)
        pool = ConflictHypergraph(E)
        pool.add(es(g.subgraph(list("abcde"))), "test")
        base = es(nx.minimum_spanning_tree(g))

        def boolean_only(F, witness=False):
            return nx.check_planarity(graph(g, F))[0], frozenset()

        best, lower, records = repair_with_hitting_set(
            pool, E, base, time.monotonic() + 1, boolean_only
        )
        self.assertEqual(best, set(base))
        self.assertEqual(lower, 1)
        self.assertEqual(len(pool), 1)
        self.assertFalse(records[0]["candidate_planar"])
        self.assertEqual(records[0]["stop_reason"], "no_witness")
        self.assertEqual(records[0]["new_certificates"], 0)

    def test_small_graph_bounds(self):
        for g in nx.graph_atlas_g():
            if len(g) > 6 or nx.check_planarity(g)[0]:
                continue
            g = nx.relabel_nodes(g, str)
            E = sorted(es(g))
            optimum = next(
                len(E) - i
                for i in range(len(E) + 1)
                if any(
                    nx.check_planarity(graph(g, set(E) - set(removed)))[0]
                    for removed in itertools.combinations(E, i)
                )
            )
            h, r = optimize(
                g, time.monotonic() + 0.05, 8, reuse=False, witness_policy="budgeted"
            )
            self.assertTrue(nx.check_planarity(h)[0])
            self.assertLessEqual(len(h.edges), optimum)
            self.assertGreaterEqual(r["upper_bound"], optimum)


if __name__ == "__main__":
    unittest.main()
