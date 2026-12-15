from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import unittest
from sunucu import solve
from algoritma import ornek, ORNEKLER, graf_olustur, geometrik_kontrol
class MotorTest(unittest.TestCase):
    def test_examples(self):
        for name in ORNEKLER:
            g=ornek(name)
            for mode in ['greedy','local','exact','hybrid']:
                with self.subTest(name=name,mode=mode):
                    r=solve({'nodes':list(g),'edges':list(g.edges),'mode':mode,'budget':2,'iterations':5,'optimize':True})
                    self.assertTrue(r['geometry_verified'])
                    self.assertEqual(len(r['final_edges'])+len(r['removed']),g.number_of_edges())
                    self.assertFalse(geometrik_kontrol(graf_olustur(r['nodes'],r['final_edges']),r['positions']))
    def test_invalid_graph_input(self):
        for nodes,edges in [(['a','a','b'],[['a','b']]),(['a','b'],['ab']),(['a','b'],[['a',1]]),(['a','b'],[['a','b'],['b','a']])]:
            with self.subTest(nodes=nodes,edges=edges):
                with self.assertRaises(ValueError):
                    solve({'nodes':nodes,'edges':edges})
    def test_invalid_weights(self):
        for weights in ([],[1,2,3,4],[1,2,3,4,float('nan')],[1,2,3,4,'5']):
            with self.subTest(weights=weights):
                with self.assertRaises(ValueError):
                    solve({'nodes':['a'],'edges':[],'weights':weights})
if __name__=='__main__': unittest.main()
