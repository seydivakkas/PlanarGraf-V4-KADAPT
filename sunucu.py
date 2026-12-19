import json, time, random, itertools, math, webbrowser, threading, sys
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import networkx as nx
from algoritma import *
from arastirma import ldt, delta, balancers
from kadapt import optimize as kadapt_optimize
from surum import VERSION

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))

CUSTOM_STAGE1 = ("kadapt_fast", "greedy", "ldt", "delta", "local")
CUSTOM_REFINE_OPS = (
    "memory",
    "cache",
    "incremental",
    "batch",
    "exchange",
    "destroy_repair",
    "ldt",
    "local_ilp",
    "hitting_set",
    "guided_delta",
    "multi_exchange",
)


def _local_exchange(g, start_graph, deadline, iterations, seed):
    rng = random.Random(seed)
    h = start_graph.copy()
    all_edges = sorted(kenar(*e) for e in g.edges)
    rounds = 0
    for _ in range(min(1000, max(0, iterations))):
        if time.monotonic() >= deadline:
            break
        missing = [e for e in all_edges if not h.has_edge(*e)]
        if not missing:
            break
        e = rng.choice(missing)
        candidate = h.copy()
        candidate.add_edge(*e)
        ok, cert = nx.check_planarity(candidate, counterexample=True)
        if not ok:
            choices = [kenar(*x) for x in cert.edges if kenar(*x) != e]
            if not choices:
                continue
            candidate.remove_edge(*rng.choice(choices))
        for f in missing:
            if time.monotonic() >= deadline:
                break
            if not candidate.has_edge(*f):
                candidate.add_edge(*f)
                if not nx.check_planarity(candidate)[0]:
                    candidate.remove_edge(*f)
        rounds += 1
        if candidate.number_of_edges() > h.number_of_edges():
            h = candidate
    return h, rounds


def run_custom_hybrid(g, start, budget, iterations, cfg, reuse_default=True):
    cfg = cfg if isinstance(cfg, dict) else {}
    custom_name = (
        str(cfg.get("name") or "Özel Hibrit Yöntemim").strip()[:60]
        or "Özel Hibrit Yöntemim"
    )
    stage1 = cfg.get("stage1", "delta")
    if stage1 not in CUSTOM_STAGE1:
        raise ValueError(f"Geçersiz başlangıç motoru: {stage1}")
    raw_ops = cfg.get(
        "refine_ops",
        [
            "memory",
            "cache",
            "incremental",
            "batch",
            "exchange",
            "destroy_repair",
            "local_ilp",
        ],
    )
    if not isinstance(raw_ops, list) or any(
        op not in CUSTOM_REFINE_OPS for op in raw_ops
    ):
        raise ValueError("Geçersiz özel hibrit iyileştirme bileşeni")
    refine_ops = list(dict.fromkeys(raw_ops))
    use_global_ilp = bool(cfg.get("use_global_ilp", True))
    ilp_share = max(0, min(90, int(cfg.get("ilp_share", 40))))
    seed = int(cfg.get("seed", 42))
    reuse = bool(cfg.get("reuse", reuse_default)) and ("incremental" in refine_ops)
    m = g.number_of_edges()
    if nx.check_planarity(g)[0]:
        return (
            g.copy(),
            "Optimum: tüm kenarlar korundu",
            m,
            0,
            {
                "algorithm": "Özel Hibrit (Dinamik)",
                "custom_name": custom_name,
                "config": {
                    "stage1": stage1,
                    "refine_ops": refine_ops,
                    "use_global_ilp": use_global_ilp,
                    "ilp_share": ilp_share,
                    "seed": seed,
                    "reuse": reuse,
                },
                "stages": [
                    {
                        "stage": 1,
                        "name": "Başlangıç Kontrolü",
                        "kept": m,
                        "gain": 0,
                        "seconds": 0.0,
                        "note": "Graf başlangıçta düzlemsel.",
                    }
                ],
                "upper_bound": m,
                "lower_bound": m,
                "optimal": True,
                "gap_edges": 0,
                "blocks": [],
                "operators": {},
                "trace": [],
                "counters": {},
                "optimization_seconds": round(time.monotonic() - start, 5),
                "budget_exceeded": False,
            },
        )
    search_ops = [
        op
        for op in (
            "batch",
            "exchange",
            "destroy_repair",
            "ldt",
            "local_ilp",
            "hitting_set",
            "guided_delta",
            "multi_exchange",
        )
        if op in refine_ops
    ]
    run_stage2 = len(search_ops) > 0
    ilp_frac = (ilp_share / 100.0) if use_global_ilp else 0.0
    non_ilp = max(0.1, 1.0 - ilp_frac)
    s1_frac = non_ilp * (0.45 if run_stage2 else 1.0)
    s2_frac = non_ilp * (0.55 if run_stage2 else 0.0)
    d1 = start + budget * s1_frac
    d2 = start + budget * (s1_frac + s2_frac)
    d3 = start + budget
    stages = []
    blocks = []
    operators = {}
    trace = []
    counters = {}
    best_bound = None
    total_rounds = 0

    def merge_kadapt(rk):
        nonlocal blocks, best_bound
        if rk.get("blocks"):
            blocks = rk["blocks"]
        if rk.get("upper_bound") is not None:
            best_bound = (
                rk["upper_bound"]
                if best_bound is None
                else min(best_bound, rk["upper_bound"])
            )
        for k, v in rk.get("operators", {}).items():
            rec = operators.setdefault(k, {})
            for field, value in v.items():
                if isinstance(value, (int, float)):
                    rec[field] = rec.get(field, 0) + value
        for k, v in rk.get("counters", {}).items():
            counters[k] = counters.get(k, 0) + v
        if len(trace) < 300:
            trace.extend(rk.get("trace", [])[: max(0, 300 - len(trace))])

    # Stage 1: User-selected initial solver
    t1 = time.monotonic()
    stage1_labels = {
        "kadapt_fast": "K-ADAPT Hızlı",
        "greedy": "Greedy (Kuratowski)",
        "ldt": "LDT+ (ESA 2024)",
        "delta": "ΔSearch MPS (2026)",
        "local": "Yerel Kenar Değişimi",
    }
    if stage1 == "greedy":
        r1 = analiz(g)
        h = nx.Graph()
        h.add_nodes_from(g)
        h.add_edges_from(r1["final_edges"])
        total_rounds += len(r1["steps"])
    elif stage1 == "ldt":
        h, r1 = ldt(g, d1, max(1, iterations))
        total_rounds += r1["iterations"]
    elif stage1 == "delta":
        h, r1 = delta(g, d1, max(1, iterations), seed=seed)
        total_rounds += r1["iterations"]
    elif stage1 == "local":
        r0 = analiz(g)
        h0 = nx.Graph()
        h0.add_nodes_from(g)
        h0.add_edges_from(r0["final_edges"])
        h, lr = _local_exchange(g, h0, d1, iterations, seed)
        total_rounds += lr
    else:
        dis1 = [op for op in ("memory", "cache", "incremental") if op not in refine_ops]
        h, r1 = kadapt_optimize(
            g,
            d1,
            max(1, iterations),
            strategy="fast",
            seed=seed,
            reuse=reuse,
            disabled=dis1,
        )
        total_rounds += sum(x["calls"] for x in r1["operators"].values())
        merge_kadapt(r1)
    if not nx.check_planarity(h)[0]:
        raise RuntimeError("Özel hibrit 1. aşama geçersiz graf üretti")
    stages.append(
        {
            "stage": 1,
            "name": stage1_labels[stage1],
            "kept": h.number_of_edges(),
            "gain": h.number_of_edges(),
            "seconds": round(time.monotonic() - t1, 4),
        }
    )
    # Stage 2: User-selected adaptive refinement operators (warm-started from Stage 1)
    if (
        run_stage2
        and time.monotonic() < d2
        and (best_bound is None or h.number_of_edges() < best_bound)
    ):
        t2 = time.monotonic()
        prev = h.number_of_edges()
        dis2 = [op for op in CUSTOM_REFINE_OPS if op not in refine_ops] + [
            "global_ilp",
            "baselines",
        ]
        h2, r2 = kadapt_optimize(
            g,
            d2,
            max(1, iterations),
            strategy="balanced",
            seed=seed,
            reuse=reuse,
            disabled=dis2,
            warm_edges=h.edges,
        )
        if nx.check_planarity(h2)[0] and h2.number_of_edges() >= h.number_of_edges():
            h = h2
        total_rounds += sum(x["calls"] for x in r2["operators"].values())
        merge_kadapt(r2)
        stages.append(
            {
                "stage": 2,
                "name": "Dinamik İyileştirme (" + ", ".join(search_ops) + ")",
                "kept": h.number_of_edges(),
                "gain": h.number_of_edges() - prev,
                "seconds": round(time.monotonic() - t2, 4),
                "upper_bound": best_bound,
            }
        )
    # Stage 3: Optional Global Block ILP for optimality proof
    if (
        use_global_ilp
        and time.monotonic() < d3
        and (best_bound is None or h.number_of_edges() < best_bound)
    ):
        t3 = time.monotonic()
        prev = h.number_of_edges()
        dis3 = [
            "batch",
            "exchange",
            "destroy_repair",
            "ldt",
            "local_ilp",
            "baselines",
            "hitting_set",
            "guided_delta",
            "multi_exchange",
        ] + [op for op in ("memory", "cache", "incremental") if op not in refine_ops]
        h3, r3 = kadapt_optimize(
            g,
            d3,
            max(1, min(10, iterations or 1)),
            strategy="exact",
            seed=seed,
            reuse=reuse,
            disabled=dis3,
            warm_edges=h.edges,
        )
        if nx.check_planarity(h3)[0] and h3.number_of_edges() >= h.number_of_edges():
            h = h3
        total_rounds += sum(x["calls"] for x in r3["operators"].values())
        merge_kadapt(r3)
        stages.append(
            {
                "stage": 3,
                "name": "Global Blok ILP (Kesinlik)",
                "kept": h.number_of_edges(),
                "gain": h.number_of_edges() - prev,
                "seconds": round(time.monotonic() - t3, 4),
                "upper_bound": best_bound,
            }
        )
    if not nx.check_planarity(h)[0]:
        raise RuntimeError("Özel hibrit motoru geçersiz graf üretti")
    kept = h.number_of_edges()
    if best_bound is not None and kept > best_bound:
        raise RuntimeError("Tutarsız üst sınır")
    optimal = best_bound is not None and kept == best_bound
    gap = (best_bound - kept) if best_bound is not None else None
    status = (
        "Optimum kanıtlandı"
        if optimal
        else "Geçerli özel hibrit çözüm; optimumluk kanıtlanmadı"
    )
    research = {
        "algorithm": "Özel Hibrit (Dinamik)",
        "custom_name": custom_name,
        "config": {
            "stage1": stage1,
            "refine_ops": refine_ops,
            "use_global_ilp": use_global_ilp,
            "ilp_share": ilp_share,
            "seed": seed,
            "reuse": reuse,
        },
        "stages": stages,
        "upper_bound": best_bound,
        "lower_bound": kept,
        "optimal": optimal,
        "gap_edges": gap,
        "blocks": blocks,
        "operators": operators,
        "trace": trace,
        "counters": counters,
        "optimization_seconds": round(time.monotonic() - start, 5),
        "budget_exceeded": time.monotonic() > (start + budget),
        "note": "Kullanıcı tarafından dinamik olarak yapılandırılmış çok aşamalı hibrit çözüm.",
    }
    return h, status, best_bound, total_rounds, research


def solve(data):
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("nodes"), list)
        or not isinstance(data.get("edges"), list)
    ):
        raise ValueError("nodes ve edges dizileri gerekli.")
    weights = data.get("weights", [80, 60, 50, 70, 75])
    if (
        not isinstance(weights, list)
        or len(weights) != 5
        or any(
            not isinstance(v, (int, float))
            or isinstance(v, bool)
            or not math.isfinite(v)
            for v in weights
        )
    ):
        raise ValueError("Beş sonlu sayısal çizim ağırlığı gerekli.")
    weights = [max(0, min(100, float(v))) for v in weights]
    g = graf_olustur(data["nodes"], data["edges"])
    if len(g) > 60 or g.number_of_edges() > 200:
        raise ValueError("Bu sürüm en çok 60 düğüm ve 200 kenar kabul eder.")
    mode = data.get("mode", "greedy")
    if mode not in (
        "greedy",
        "local",
        "exact",
        "hybrid",
        "ldt",
        "delta",
        "delta_ilp",
        "kadapt",
        "custom_hybrid",
    ):
        raise ValueError("Bilinmeyen çözüm motoru")
    start = time.monotonic()
    budget = max(1, min(120, int(data.get("budget", 10))))
    if mode in ("kadapt", "custom_hybrid"):
        planar = nx.check_planarity(g)[0]
        r = {
            "nodes": sorted(g),
            "edges": sorted(kenar(*e) for e in g.edges),
            "direct": dogrudan_yapilar(g) if not planar else {"K5": None, "K3,3": None},
            "planar_initial": planar,
            "removed": [],
        }
    else:
        r = analiz(g)
    initial = nx.Graph()
    initial.add_nodes_from(g)
    initial.add_edges_from(r.get("final_edges", []))
    h = initial.copy()
    status = "Geçerli sezgisel çözüm"
    bound = None
    rounds = 0
    rng = random.Random(42)
    research = {}
    drawing = {}
    if mode == "custom_hybrid":
        h, status, bound, rounds, research = run_custom_hybrid(
            g,
            start,
            budget,
            max(0, min(1000, int(data.get("iterations", 100)))),
            data.get("custom_hybrid"),
            reuse_default=bool(data.get("reuse", True)),
        )
    if mode == "kadapt":
        h, research = kadapt_optimize(
            g,
            start + budget,
            max(0, min(1000, int(data.get("iterations", 100)))),
            strategy=data.get("strategy", "balanced"),
            seed=int(data.get("seed", 42)),
            reuse=bool(data.get("reuse", True)),
            disabled=data.get("disabled", []),
            block_budget=data.get("block_budget", "weighted"),
            witness_policy=data.get("witness_policy", "budgeted"),
            portfolio_policy=data.get("portfolio_policy", "adaptive"),
            controller_policy=data.get("controller_policy", "contextual"),
        )
        rounds = sum(x["calls"] for x in research["operators"].values())
        bound = research["upper_bound"]
        status = (
            "Optimum kanıtlandı"
            if research["optimal"]
            else "Geçerli çözüm; optimumluk kanıtlanmadı"
        )
    if mode in ("ldt", "delta", "delta_ilp"):
        deadline = start + budget * (0.4 if mode == "delta_ilp" else 1)
        limit = max(1, min(1000, int(data.get("iterations", 100))))
        h, research = (
            ldt(g, deadline, limit) if mode == "ldt" else delta(g, deadline, limit)
        )
        rounds = research["iterations"]
        status = "Geçerli araştırma sezgiseli"
        if not nx.check_planarity(h)[0]:
            raise RuntimeError("Araştırma motoru geçersiz graf üretti")
    if mode in ("local", "hybrid"):
        # Independent edge-exchange heuristic, not the 2024 paper implementation.
        all_edges = sorted(kenar(*e) for e in g.edges)
        for _ in range(min(1000, max(0, int(data.get("iterations", 100))))):
            if time.monotonic() - start > budget:
                break
            missing = [e for e in all_edges if not h.has_edge(*e)]
            if not missing:
                break
            e = rng.choice(missing)
            candidate = h.copy()
            candidate.add_edge(*e)
            ok, cert = nx.check_planarity(candidate, counterexample=True)
            if not ok:
                choices = [kenar(*x) for x in cert.edges if kenar(*x) != e]
                if not choices:
                    continue
                candidate.remove_edge(*rng.choice(choices))
            for f in missing:
                if time.monotonic() - start >= budget:
                    break
                if not candidate.has_edge(*f):
                    candidate.add_edge(*f)
                    if not nx.check_planarity(candidate)[0]:
                        candidate.remove_edge(*f)
            rounds += 1
            if candidate.number_of_edges() > h.number_of_edges():
                h = candidate
    if mode in ("exact", "hybrid", "delta_ilp") and r["removed"]:
        import numpy as np
        from scipy.optimize import milp, Bounds, LinearConstraint
        from scipy.sparse import csr_matrix

        es = sorted(kenar(*e) for e in g.edges)
        idx = {e: i for i, e in enumerate(es)}
        cuts = []
        upper = []
        # Maximize kept edges with Kuratowski cuts; each infeasible integer candidate yields a valid cut.
        while time.monotonic() - start < budget:
            remaining = budget - (time.monotonic() - start)
            constraints = (
                LinearConstraint(csr_matrix(np.array(cuts)), -np.inf, np.array(upper))
                if cuts
                else None
            )
            res = milp(
                -np.ones(len(es)),
                integrality=np.ones(len(es)),
                bounds=Bounds(0, 1),
                constraints=constraints,
                options={"time_limit": max(0.01, remaining), "mip_rel_gap": 0},
            )
            dual = getattr(res, "mip_dual_bound", None)
            if dual is not None and math.isfinite(dual):
                bound = min(len(es), math.floor(-dual + 1e-6))
            if res.x is None:
                break
            candidate = nx.Graph()
            candidate.add_nodes_from(g)
            candidate.add_edges_from(e for i, e in enumerate(es) if res.x[i] > 0.5)
            ok, cert = nx.check_planarity(candidate, counterexample=True)
            rounds += 1
            if ok:
                if candidate.number_of_edges() >= h.number_of_edges():
                    h = candidate
                if res.status == 0 or bound == h.number_of_edges():
                    status = "Optimum kanıtlandı"
                    bound = h.number_of_edges()
                break
            row = np.zeros(len(es))
            witness = [kenar(*e) for e in cert.edges]
            for e in witness:
                row[idx[e]] = 1
            cuts.append(row)
            upper.append(len(witness) - 1)
        if status != "Optimum kanıtlandı":
            status = "Geçerli çözüm; optimumluk kanıtlanmadı"
    elif mode not in ("kadapt", "custom_hybrid") and not r["removed"]:
        status = "Optimum: tüm kenarlar korundu"
        bound = g.number_of_edges()
    # Reconstruct a certificate-backed deletion trace for the actual selected solution.
    final = set(kenar(*e) for e in h.edges)
    work = g.copy()
    steps = []
    while True:
        ok, cert = nx.check_planarity(work, counterexample=True)
        if ok:
            break
        kind, branch, paths = sertifika_coz(cert)
        witness = sorted(kenar(*e) for e in cert.edges)
        chosen = next(e for e in witness if e not in final)
        steps.append(
            {
                "tur": kind,
                "cekirdek": branch,
                "yollar": paths,
                "sertifika": witness,
                "onceki_kenarlar": sorted(kenar(*e) for e in work.edges),
                "kaldirilan": chosen,
            }
        )
        work.remove_edge(*chosen)
    # Any remaining extra edges are explicitly reported (normally none for maximal solutions).
    for e in sorted(set(kenar(*e) for e in work.edges) - final):
        steps.append(
            {
                "tur": "Optimizasyon",
                "cekirdek": [],
                "yollar": [],
                "sertifika": [],
                "onceki_kenarlar": sorted(kenar(*x) for x in work.edges),
                "kaldirilan": e,
            }
        )
        work.remove_edge(*e)
    pos = duzlem_konum(h)

    def score(p):
        if not p:
            return 0.0
        lens = [math.dist(p[u], p[v]) for u, v in h.edges]
        avg = sum(lens) / max(1, len(lens))
        distances = [math.dist(p[u], p[v]) for u, v in itertools.combinations(p, 2)]
        angles = []
        for v in h:
            a = sorted(math.atan2(p[u][1] - p[v][1], p[u][0] - p[v][0]) for u in h[v])
            if len(a) > 1:
                angles.extend(
                    (a[(i + 1) % len(a)] - x) % (2 * math.pi) for i, x in enumerate(a)
                )
        area = (max(x for x, y in p.values()) - min(x for x, y in p.values()) + 1) * (
            max(y for x, y in p.values()) - min(y for x, y in p.values()) + 1
        )
        return (
            weights[0] / max(0.1, min(distances, default=1))
            + weights[1]
            * sum((x - avg) ** 2 for x in lens)
            / max(1, len(lens))
            / (avg * avg + 1)
            + weights[3] / max(0.1, min(angles, default=math.pi))
            + weights[4] * math.log1p(area) / 10
        )

    before = score(pos)
    best = before
    method = data.get("drawing_method", "legacy")
    if method not in ("legacy", "angle", "edge", "face", "balancer_hybrid"):
        raise ValueError("Bilinmeyen çizim motoru")
    if data.get("optimize") and method != "legacy":
        pos, drawing = balancers(
            h,
            pos,
            weights,
            method,
            time.monotonic() + min(8, budget),
            max(1, int(data.get("iterations", 100))),
        )
        # Barycentric results use normalized metrics; legacy cost is not comparable.
        before = best = 0.0
    if data.get("optimize") and method == "legacy" and len(g) <= 35:
        deadline = time.monotonic() + min(3, budget)
        for _ in range(220):
            if not pos or time.monotonic() > deadline:
                break
            v = rng.choice(list(pos))
            p = dict(pos)
            x, y = p[v]
            p[v] = (x + rng.choice([-1, 0, 1]), y + rng.choice([-1, 0, 1]))
            s = score(p)
            if s < best and not geometrik_kontrol(h, p):
                pos = p
                best = s
    issues = geometrik_kontrol(h, pos)
    if issues:
        raise RuntimeError("Geometri doğrulanamadı: " + str(issues[:3]))
    return {
        **r,
        "app_version": VERSION,
        "steps": steps,
        "restored": [],
        "removed": sorted(set(kenar(*e) for e in g.edges) - final),
        "final_edges": sorted(final),
        "positions": pos,
        "crossings": 0,
        "status": status,
        "bound": bound,
        "rounds": rounds,
        "elapsed": round(time.monotonic() - start, 4),
        "score_before": round(before, 3),
        "score_after": round(best, 3),
        "mode": mode,
        "geometry_verified": True,
        "research": research,
        "drawing_research": drawing,
    }


class Handler(BaseHTTPRequestHandler):
    def send(self, body, typ, status=200):
        self.send_response(status)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            self.send((ROOT / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/version":
            self.send(
                json.dumps({"version": VERSION}).encode(),
                "application/json; charset=utf-8",
            )
        elif self.path == "/favicon.ico":
            self.send(b"", "image/x-icon", 204)
        else:
            self.send(b"Not found", "text/plain", 404)

    def do_POST(self):
        if self.path != "/api/solve":
            self.send(b"Not found", "text/plain", 404)
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= 1000000:
                raise ValueError("Geçersiz girdi boyutu")
            d = json.loads(self.rfile.read(n))
            result = solve(d)
            self.send(
                json.dumps(result, ensure_ascii=False).encode(),
                "application/json; charset=utf-8",
            )
        except Exception as e:
            self.send(
                json.dumps({"error": str(e)}, ensure_ascii=False).encode(),
                "application/json; charset=utf-8",
                400,
            )


if __name__ == "__main__":
    server = None
    port = 8765
    for p in range(8765, 8776):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", p), Handler)
            port = p
            break
        except OSError:
            continue
    if server is None:
        raise RuntimeError("8765-8775 portlari mesgul.")
    url = f"http://127.0.0.1:{port}"
    print(f"PlanarGraf: {url}", flush=True)
    if "--no-browser" not in sys.argv:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
