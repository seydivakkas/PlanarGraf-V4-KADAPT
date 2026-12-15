import json, time, random, itertools, math, webbrowser, threading, sys
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import networkx as nx
from algoritma import *
from arastirma import ldt, delta, balancers
from kadapt import optimize as kadapt_optimize
ROOT=Path(__file__).parent

def solve(data):
    g=graf_olustur(data['nodes'], data['edges'])
    if len(g)>60 or g.number_of_edges()>200: raise ValueError('Bu sürüm en çok 60 düğüm ve 200 kenar kabul eder.')
    mode=data.get('mode','greedy'); start=time.monotonic(); budget=max(1,min(120,int(data.get('budget',10))))
    if mode=='kadapt':
        planar=nx.check_planarity(g)[0]
        r={'nodes':sorted(g),'edges':sorted(kenar(*e) for e in g.edges),'direct':dogrudan_yapilar(g) if not planar else {'K5':None,'K3,3':None},'planar_initial':planar,'removed':[]}
    else: r=analiz(g)
    initial=nx.Graph(); initial.add_nodes_from(g); initial.add_edges_from(r.get('final_edges',[])); h=initial.copy(); status='Geçerli sezgisel çözüm'; bound=None; rounds=0
    rng=random.Random(42); research={}; drawing={}
    if mode not in ('greedy','local','exact','hybrid','ldt','delta','delta_ilp','kadapt'): raise ValueError('Bilinmeyen çözüm motoru')
    if mode=='kadapt':
        h,research=kadapt_optimize(g,start+budget,max(0,min(1000,int(data.get('iterations',100)))),strategy=data.get('strategy','balanced'),seed=int(data.get('seed',42)),reuse=bool(data.get('reuse',True)),disabled=data.get('disabled',[]))
        rounds=sum(x['calls'] for x in research['operators'].values()); bound=research['upper_bound']; status='Optimum kanıtlandı' if research['optimal'] else 'Geçerli çözüm; optimumluk kanıtlanmadı'
    if mode in ('ldt','delta','delta_ilp'):
        deadline=start+budget*(.4 if mode=='delta_ilp' else 1)
        limit=max(1,min(1000,int(data.get('iterations',100))))
        h,research=(ldt(g,deadline,limit) if mode=='ldt' else delta(g,deadline,limit))
        rounds=research['iterations']
        status='Geçerli araştırma sezgiseli'
        if not nx.check_planarity(h)[0]: raise RuntimeError('Araştırma motoru geçersiz graf üretti')
    if mode in ('local','hybrid'):
        # Independent edge-exchange heuristic, not the 2024 paper implementation.
        all_edges=sorted(kenar(*e) for e in g.edges)
        for _ in range(min(1000,max(0,int(data.get('iterations',100))))):
            if time.monotonic()-start>budget: break
            missing=[e for e in all_edges if not h.has_edge(*e)]
            if not missing: break
            e=rng.choice(missing); candidate=h.copy(); candidate.add_edge(*e)
            ok,cert=nx.check_planarity(candidate,counterexample=True)
            if not ok:
                choices=[kenar(*x) for x in cert.edges if kenar(*x)!=e]
                if not choices: continue
                candidate.remove_edge(*rng.choice(choices))
            for f in missing:
                if not candidate.has_edge(*f):
                    candidate.add_edge(*f)
                    if not nx.check_planarity(candidate)[0]: candidate.remove_edge(*f)
            rounds+=1
            if candidate.number_of_edges()>h.number_of_edges(): h=candidate
    if mode in ('exact','hybrid','delta_ilp') and r['removed']:
        import numpy as np
        from scipy.optimize import milp, Bounds, LinearConstraint
        from scipy.sparse import csr_matrix
        es=sorted(kenar(*e) for e in g.edges); idx={e:i for i,e in enumerate(es)}; cuts=[]; upper=[]
        # Maximize kept edges with Kuratowski cuts; each infeasible integer candidate yields a valid cut.
        while time.monotonic()-start<budget:
            remaining=budget-(time.monotonic()-start)
            constraints=LinearConstraint(csr_matrix(np.array(cuts)), -np.inf, np.array(upper)) if cuts else None
            res=milp(-np.ones(len(es)),integrality=np.ones(len(es)),bounds=Bounds(0,1),constraints=constraints,options={'time_limit':max(.01,remaining),'mip_rel_gap':0})
            dual=getattr(res,'mip_dual_bound',None)
            if dual is not None and math.isfinite(dual): bound=min(len(es),math.floor(-dual+1e-6))
            if res.x is None: break
            candidate=nx.Graph(); candidate.add_nodes_from(g); candidate.add_edges_from(e for i,e in enumerate(es) if res.x[i]>.5)
            ok,cert=nx.check_planarity(candidate,counterexample=True); rounds+=1
            if ok:
                if candidate.number_of_edges()>=h.number_of_edges(): h=candidate
                if res.status==0 or bound==h.number_of_edges(): status='Optimum kanıtlandı'; bound=h.number_of_edges()
                break
            row=np.zeros(len(es)); witness=[kenar(*e) for e in cert.edges]
            for e in witness: row[idx[e]]=1
            cuts.append(row); upper.append(len(witness)-1)
        if status!='Optimum kanıtlandı': status='Geçerli çözüm; optimumluk kanıtlanmadı'
    elif mode!='kadapt' and not r['removed']: status='Optimum: tüm kenarlar korundu'; bound=g.number_of_edges()
    # Reconstruct a certificate-backed deletion trace for the actual selected solution.
    final=set(kenar(*e) for e in h.edges); work=g.copy(); steps=[]
    while True:
        ok,cert=nx.check_planarity(work,counterexample=True)
        if ok: break
        kind,branch,paths=sertifika_coz(cert); witness=sorted(kenar(*e) for e in cert.edges); chosen=next(e for e in witness if e not in final)
        steps.append({'tur':kind,'cekirdek':branch,'yollar':paths,'sertifika':witness,'onceki_kenarlar':sorted(kenar(*e) for e in work.edges),'kaldirilan':chosen}); work.remove_edge(*chosen)
    # Any remaining extra edges are explicitly reported (normally none for maximal solutions).
    for e in sorted(set(kenar(*e) for e in work.edges)-final):
        steps.append({'tur':'Optimizasyon','cekirdek':[],'yollar':[],'sertifika':[],'onceki_kenarlar':sorted(kenar(*x) for x in work.edges),'kaldirilan':e}); work.remove_edge(*e)
    pos=duzlem_konum(h); weights=data.get('weights',[80,60,50,70,75]); weights=[max(0,min(100,float(v))) for v in weights]
    def score(p):
        if not p: return 0.
        lens=[math.dist(p[u],p[v]) for u,v in h.edges]; avg=sum(lens)/max(1,len(lens)); distances=[math.dist(p[u],p[v]) for u,v in itertools.combinations(p,2)]
        angles=[]
        for v in h:
            a=sorted(math.atan2(p[u][1]-p[v][1],p[u][0]-p[v][0]) for u in h[v]);
            if len(a)>1: angles.extend((a[(i+1)%len(a)]-x)%(2*math.pi) for i,x in enumerate(a))
        area=(max(x for x,y in p.values())-min(x for x,y in p.values())+1)*(max(y for x,y in p.values())-min(y for x,y in p.values())+1)
        return weights[0]/max(.1,min(distances,default=1))+weights[1]*sum((x-avg)**2 for x in lens)/max(1,len(lens))/(avg*avg+1)+weights[3]/max(.1,min(angles,default=math.pi))+weights[4]*math.log1p(area)/10
    before=score(pos); best=before
    method=data.get('drawing_method','legacy')
    if method not in ('legacy','angle','edge','face','balancer_hybrid'): raise ValueError('Bilinmeyen çizim motoru')
    if data.get('optimize') and method!='legacy':
        pos,drawing=balancers(h,pos,weights,method,time.monotonic()+min(8,budget),max(1,int(data.get('iterations',100))))
        # Barycentric results use normalized metrics; legacy cost is not comparable.
        before=best=0.0
    if data.get('optimize') and method=='legacy' and len(g)<=35:
        deadline=time.monotonic()+min(3,budget)
        for _ in range(220):
            if not pos or time.monotonic()>deadline: break
            v=rng.choice(list(pos)); p=dict(pos); x,y=p[v]; p[v]=(x+rng.choice([-1,0,1]),y+rng.choice([-1,0,1])); s=score(p)
            if s<best and not geometrik_kontrol(h,p): pos=p; best=s
    issues=geometrik_kontrol(h,pos)
    if issues: raise RuntimeError('Geometri doğrulanamadı: '+str(issues[:3]))
    return {**r,'steps':steps,'restored':[],'removed':sorted(set(kenar(*e) for e in g.edges)-final),'final_edges':sorted(final),'positions':pos,'crossings':0,'status':status,'bound':bound,'rounds':rounds,'elapsed':round(time.monotonic()-start,4),'score_before':round(before,3),'score_after':round(best,3),'mode':mode,'geometry_verified':True,'research':research,'drawing_research':drawing}

class Handler(BaseHTTPRequestHandler):
    def send(self,body,typ,status=200):
        self.send_response(status); self.send_header('Content-Type',typ); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path=='/': self.send((ROOT/'index.html').read_bytes(),'text/html; charset=utf-8')
        else: self.send(b'Not found','text/plain',404)
    def do_POST(self):
        try:
            n=int(self.headers.get('Content-Length','0'))
            if n>1000000: raise ValueError('Girdi çok büyük')
            d=json.loads(self.rfile.read(n)); result=solve(d)
            self.send(json.dumps(result,ensure_ascii=False).encode(),'application/json; charset=utf-8')
        except Exception as e: self.send(json.dumps({'error':str(e)},ensure_ascii=False).encode(),'application/json; charset=utf-8',400)
if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',8765),Handler)
    print('PlanarGraf: http://127.0.0.1:8765',flush=True)
    if '--no-browser' not in sys.argv: threading.Timer(.5,lambda:webbrowser.open('http://127.0.0.1:8765')).start()
    server.serve_forever()
