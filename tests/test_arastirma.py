from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import unittest,time
import networkx as nx
from algoritma import ornek,ORNEKLER,graf_olustur,geometrik_kontrol
from sunucu import solve
from arastirma import ldt,delta
class ArastirmaTest(unittest.TestCase):
    def check_result(self,g,r):
        h=graf_olustur(r['nodes'],r['final_edges']); self.assertEqual(set(h),set(g)); self.assertTrue(nx.check_planarity(h)[0]); self.assertFalse(geometrik_kontrol(h,r['positions'])); self.assertEqual(len(r['final_edges'])+len(r['removed']),g.number_of_edges())
        self.assertEqual(set(map(frozenset,r['final_edges']))|set(map(frozenset,r['removed'])),set(map(frozenset,g.edges)))
    def test_modes(self):
        for name in ORNEKLER:
            g=ornek(name)
            for m in ['greedy','local','exact','hybrid','ldt','delta','delta_ilp']:
                with self.subTest(name=name,mode=m):
                    r=solve(dict(nodes=list(g),edges=list(g.edges),mode=m,budget=1,iterations=40)); self.check_result(g,r)
    def test_drawings(self):
        for name in ORNEKLER:
            g=ornek(name)
            for m in ['angle','edge','face','balancer_hybrid']:
                with self.subTest(name=name,method=m):
                    r=solve(dict(nodes=list(g),edges=list(g.edges),mode='delta',budget=1,iterations=8,optimize=True,drawing_method=m)); self.check_result(g,r); self.assertEqual(r['drawing_research']['method'],m)
    def test_atlas(self):
        for g in nx.graph_atlas_g():
            g=nx.relabel_nodes(g,str)
            for f in [ldt,delta]:
                h,meta=f(g,time.monotonic()+1,10); self.assertEqual(set(h),set(g)); self.assertTrue(nx.check_planarity(h)[0]); self.assertTrue(all(g.has_edge(*e) for e in h.edges))
if __name__=='__main__': unittest.main()
