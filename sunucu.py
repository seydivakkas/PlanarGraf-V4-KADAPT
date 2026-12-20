import itertools
import json
import math
import random
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import networkx as nx

from algoritma import (
    analiz,
    dogrudan_yapilar,
    duzlem_konum,
    geometrik_kontrol,
    graf_olustur,
    kenar,
    sertifika_coz,
)
from arastirma import balancers, delta, ldt
from src.planargraf import multistart_ldt
from surum import VERSION

try:
    from src.planargraf.native import native
except ModuleNotFoundError as exc:
    if exc.name != "rustworkx":
        raise
    native = None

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


def kadapt_optimize(*args, **kwargs):
    """Load experimental operators only for the research engines."""
    from kadapt import optimize

    return optimize(*args, **kwargs)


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
            if not nx.is_planar(candidate):
                continue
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
        r1 = analiz(g, deadline=d1)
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
        r0 = analiz(g, deadline=d1)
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


class InputError(ValueError):
    """Invalid request, distinct from a failure inside a solver."""


def _validate(data: dict) -> nx.Graph:
    if not isinstance(data, dict):
        raise ValueError("JSON nesnesi gerekli.")
    if "budget_ms" in data and (
        "budget" in data
        or type(data["budget_ms"]) is not int
        or not 1 <= data["budget_ms"] <= 120_000
    ):
        raise ValueError("budget_ms tek başına 1–120000 arasında tam sayı olmalıdır.")
    disabled = data.get("disabled", [])
    if not isinstance(disabled, list):
        raise ValueError("disabled bir dizi olmalıdır.")
    if disabled:
        from kadapt import validate_disabled

        validate_disabled(disabled)
    cfg = data.get("custom_hybrid", {})
    if not isinstance(cfg, dict):
        raise ValueError("custom_hybrid nesne olmalıdır.")
    for obj, names in (
        (data, ("budget", "seed", "iterations")),
        (cfg, ("seed", "ilp_share")),
    ):
        for name in names:
            if name in obj and type(obj[name]) is not int:
                raise ValueError(f"{name} tam sayı olmalıdır.")
    for obj, names in (
        (data, ("reuse", "optimize")),
        (cfg, ("reuse", "use_global_ilp")),
    ):
        for name in names:
            if name in obj and type(obj[name]) is not bool:
                raise ValueError(f"{name} mantıksal değer olmalıdır.")
    for key, choices in {
        "strategy": ("fast", "balanced", "exact"),
        "block_budget": ("equal", "weighted"),
        "witness_policy": ("eager", "budgeted"),
        "portfolio_policy": ("fixed", "adaptive"),
        "controller_policy": ("legacy", "contextual"),
        "drawing_method": ("legacy", "angle", "edge", "face", "balancer_hybrid"),
    }.items():
        if key in data and data[key] not in choices:
            raise ValueError(f"Geçersiz {key}")
    if cfg.get("stage1", "delta") not in CUSTOM_STAGE1:
        raise ValueError("Geçersiz başlangıç motoru")
    ops = cfg.get("refine_ops", [])
    if not isinstance(ops, list) or any(op not in CUSTOM_REFINE_OPS for op in ops):
        raise ValueError("Geçersiz özel hibrit bileşeni")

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
    if len(data["nodes"]) > 60 or len(data["edges"]) > 200:
        raise ValueError("En çok 60 düğüm ve 200 kenar kabul edilir.")
    g = graf_olustur(data["nodes"], data["edges"])

    mode = data.get("mode", "greedy")
    if mode not in (
        "quick",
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
    return g


def solve(data: dict) -> dict:
    try:
        g = _validate(data)
    except (ValueError, OverflowError) as exc:
        raise InputError(str(exc)) from exc
    mode = data.get("mode", "greedy")
    weights = [
        max(0, min(100, float(v))) for v in data.get("weights", [80, 60, 50, 70, 75])
    ]
    start = time.monotonic()
    budget = max(1, min(120, int(data.get("budget", 10))))
    if "budget_ms" in data:
        budget = data["budget_ms"] / 1000
    if mode in ("quick", "kadapt", "custom_hybrid", "ldt", "delta", "delta_ilp"):
        planar = nx.check_planarity(g)[0]
        r = {
            "nodes": sorted(g),
            "edges": sorted(kenar(*e) for e in g.edges),
            "direct": dogrudan_yapilar(g) if not planar else {"K5": None, "K3,3": None},
            "planar_initial": planar,
            "removed": [],
        }
    else:
        r = analiz(g, deadline=start + budget)
    initial = nx.Graph()
    initial.add_nodes_from(g)
    initial.add_edges_from(r.get("final_edges", []))
    h = initial.copy()
    status = "Geçerli sezgisel çözüm"
    bound = None
    rounds = 0
    seed = data.get("seed", 42)
    rng = random.Random(seed)
    research = {}
    drawing = {}
    if mode == "quick":
        budget = min(budget, 0.25)
    if mode in ("quick", "ldt", "delta", "delta_ilp") and r["planar_initial"]:
        # A proof of feasibility for the full input dominates every partial start.
        h = g.copy()
        research = {
            "algorithm": "Planar input",
            "iterations": 0,
            "planarity_calls": 1,
            "oracle": "networkx",
            "budget_exceeded": time.monotonic() > start + budget,
        }
    elif mode == "quick":
        h, research = multistart_ldt(
            g,
            start + budget,
            max(1, min(1000, data.get("iterations", 100))),
            data.get("seed", 42),
            planarity_check=native,
        )
        research["oracle"] = "rustworkx" if native else "networkx"
        rounds = research["iterations"]
        status = "Çok başlangıçlı LDT+"
    if mode == "custom_hybrid":
        h, status, bound, rounds, research = run_custom_hybrid(
            g,
            start,
            budget,
            max(0, min(1000, int(data.get("iterations", 100)))),
            {"seed": seed, **data.get("custom_hybrid", {})},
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
    if mode in ("ldt", "delta", "delta_ilp") and not r["planar_initial"]:
        deadline = start + budget * (0.4 if mode == "delta_ilp" else 1)
        limit = max(1, min(1000, int(data.get("iterations", 100))))
        h, research = (
            ldt(g, deadline, limit)
            if mode == "ldt"
            else delta(g, deadline, limit, seed=seed)
        )
        rounds = research["iterations"]
        status = "Geçerli araştırma sezgiseli"
        if not nx.check_planarity(h)[0]:
            raise RuntimeError("Araştırma motoru geçersiz graf üretti")
    if mode in ("local", "hybrid"):
        h, rounds = _local_exchange(
            g, h, start + budget, data.get("iterations", 100), seed
        )
    if mode in ("exact", "hybrid", "delta_ilp") and not r["planar_initial"]:
        import numpy as np
        from scipy.optimize import Bounds, LinearConstraint, milp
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
    elif (
        mode not in ("kadapt", "custom_hybrid")
        and r["planar_initial"]
        and h.size() == g.size()
    ):
        status = "Optimum: tüm kenarlar korundu"
        bound = g.number_of_edges()
    if nx.number_connected_components(h) != nx.number_connected_components(g):
        raise RuntimeError("Çözüm bağlantı bileşenlerini değiştirdi.")
    # Reconstruct a certificate-backed deletion trace for the actual selected solution.
    final = {kenar(*e) for e in h.edges}
    work = g.copy()
    steps = []
    trace_truncated = False
    while work.number_of_edges() > len(final):
        if mode == "quick" or time.monotonic() >= start + budget:
            trace_truncated = True
            break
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
    for e in sorted({kenar(*e) for e in work.edges} - final):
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
            min(start + budget, time.monotonic() + 8),
            max(1, int(data.get("iterations", 100))),
        )
        # Barycentric results use normalized metrics; legacy cost is not comparable.
        before = best = 0.0
    if data.get("optimize") and method == "legacy" and len(g) <= 35:
        deadline = min(start + budget, time.monotonic() + 3)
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
        "trace_truncated": trace_truncated,
        "budget_exceeded": time.monotonic() > start + budget,
        "budget_ms": round(budget * 1000),
        "app_version": VERSION,
        "steps": steps,
        "restored": [],
        "removed": sorted({kenar(*e) for e in g.edges} - final),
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


class LocalServer(ThreadingHTTPServer):
    """Limit handler threads before creating them, not just the listen queue."""

    def __init__(self, address, handler):
        self.workers = threading.BoundedSemaphore(8)
        self.solver = threading.Lock()
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        if not self.workers.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            request.settimeout(5)
            super().process_request(request, client_address)
        except BaseException:
            self.workers.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.workers.release()


class Handler(BaseHTTPRequestHandler):
    def send(self, body, typ, status=200):
        self.send_response(status)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    @staticmethod
    def json_bytes(value: dict) -> bytes:
        return json.dumps(value, ensure_ascii=False, allow_nan=False).encode(
            "utf-8", errors="backslashreplace"
        )

    def do_GET(self):
        if self.path == "/":
            self.send((ROOT / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path in (
            "/web/app.mjs",
            "/web/api.mjs",
            "/web/experiments.mjs",
            "/web/research.mjs",
            "/web/graph.mjs",
            "/web/style.css",
        ):
            kind = "text/css" if self.path.endswith(".css") else "text/javascript"
            self.send((ROOT / self.path[1:]).read_bytes(), kind + "; charset=utf-8")
        elif self.path == "/api/version":
            self.send(
                self.json_bytes({"version": VERSION}),
                "application/json; charset=utf-8",
            )
        elif self.path == "/favicon.ico":
            self.send(b"", "image/x-icon", 204)
        else:
            self.send(b"Not found", "text/plain", 404)

    def error_json(self, status: int, message: str):
        self.send(
            self.json_bytes({"error": message}),
            "application/json; charset=utf-8",
            status,
        )

    def do_POST(self):
        if self.path != "/api/solve":
            return self.error_json(404, "Adres bulunamadı.")
        hosts = {f"{h}:{self.server.server_port}" for h in ("127.0.0.1", "localhost")}
        host = self.headers.get("Host")
        if self.headers.get_all("Host") != [host] or host not in hosts:
            return self.error_json(403, "Geçersiz sunucu adı.")
        if self.headers.get_all("Origin", []) not in ([], ["http://" + host]):
            return self.error_json(403, "Geçersiz istek kaynağı.")
        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            return self.error_json(403, "Bağlam dışı istek.")
        if (
            self.headers.get_content_type() != "application/json"
            or len(self.headers.get_all("Content-Type", [])) != 1
        ):
            return self.error_json(415, "application/json gerekli.")
        lengths = self.headers.get_all("Content-Length", [])
        if "Transfer-Encoding" in self.headers or len(lengths) != 1:
            return self.error_json(400, "Tek bir içerik uzunluğu gerekli.")
        try:
            n = int(lengths[0])
            if n > 1000000:
                return self.error_json(413, "İstek çok büyük.")
            if n <= 0:
                raise ValueError()
            raw = self.rfile.read(n)
            if len(raw) != n:
                raise ValueError()
            data = json.loads(raw.decode("utf-8"))
        except TimeoutError:
            return self.error_json(408, "Okuma süresi doldu.")
        except (ValueError, RecursionError):
            return self.error_json(400, "Geçersiz JSON veya uzunluk.")
        if not self.server.solver.acquire(blocking=False):
            return self.error_json(429, "Çözüm motoru meşgul.")
        try:
            result = solve(data)
            body = self.json_bytes(result)
        except InputError as exc:
            return self.error_json(400, str(exc))
        except Exception as exc:
            self.log_error("Solve failure %s", type(exc).__name__)
            return self.error_json(500, "İç çözüm hatası.")
        finally:
            self.server.solver.release()
        self.send(body, "application/json; charset=utf-8")


if __name__ == "__main__":
    server = None
    port = 8765
    for p in range(8765, 8776):
        try:
            server = LocalServer(("127.0.0.1", p), Handler)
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
