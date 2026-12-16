import itertools
import time
import unittest
import networkx as nx
from kadapt import es,graph,optimize
from engel_butcesi import WitnessBudget
from engel_hipergrafi import ConflictHypergraph


class WitnessBudgetTest(unittest.TestCase):
    def test_completed_witness(self):
        g=nx.complete_graph(list('abcdef'))
        E=es(g); b=WitnessBudget(4)
        w=b.extract(E,time.monotonic()+1,lambda F:nx.check_planarity(graph(g,F))[0])
        self.assertTrue(w<=E)
        self.assertTrue(ConflictHypergraph(E).add(w,'test'))
        self.assertFalse(nx.check_planarity(graph(g,w))[0])
        self.assertTrue(all(nx.check_planarity(graph(g,w-{e}))[0] for e in w))
        self.assertEqual(b.summary()['completed'],1)

    def test_interruption_never_returns_partial(self):
        g=nx.complete_graph(list('abcdef'))
        clock=[0.]
        b=WitnessBudget(4,clock=lambda:clock[0])
        def planar(F):
            clock[0]+=.6
            return nx.check_planarity(graph(g,F))[0]
        self.assertFalse(b.extract(es(g),1.,planar))
        self.assertEqual(b.summary()['interrupted'],1)
        self.assertEqual(b.summary()['completed'],0)
        self.assertFalse(b.extract(es(g),2.,planar))
        self.assertEqual(b.summary()['deferred'],1)

    def test_zero_budget_and_bounds(self):
        g=nx.complete_graph(list('abcdef'))
        for policy in ('eager','budgeted'):
            for budget in (-1.,.001,.25):
                h,r=optimize(g,time.monotonic()+budget,20,reuse=False,witness_policy=policy)
                self.assertTrue(nx.check_planarity(h)[0])
                self.assertTrue(es(h)<=es(g))
                self.assertLessEqual(len(h.edges),12)
                self.assertGreaterEqual(r['upper_bound'],12)
                self.assertEqual(r['witness_policy'],policy)
                for b in r['blocks']:
                    if policy=='budgeted':
                        w=b['witness_budget']
                        self.assertEqual(w['attempts'],w['completed']+w['interrupted'])
                        self.assertEqual(w['requests'],w['attempts']+w['deferred'])

    def test_small_graph_bounds(self):
        for g in nx.graph_atlas_g():
            if len(g)>6 or nx.check_planarity(g)[0]: continue
            g=nx.relabel_nodes(g,str)
            E=sorted(es(g))
            optimum=next(len(E)-i for i in range(len(E)+1)
                         if any(nx.check_planarity(graph(g,set(E)-set(removed)))[0]
                                for removed in itertools.combinations(E,i)))
            h,r=optimize(g,time.monotonic()+.05,8,reuse=False,witness_policy='budgeted')
            self.assertTrue(nx.check_planarity(h)[0])
            self.assertLessEqual(len(h.edges),optimum)
            self.assertGreaterEqual(r['upper_bound'],optimum)


if __name__=='__main__': unittest.main()
