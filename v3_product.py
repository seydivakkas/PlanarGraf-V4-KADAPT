"""Product adapter. Search, proof and postprocessing have separate clocks."""

import math
from time import monotonic_ns, perf_counter_ns
import networkx as nx
from arastirma import delta
from kadapt_v3_native import solve_d, edges
from kadapt_v3_quality import boolean_check
from kadapt_v3_proof import prove, verify


def milliseconds(data, key, default, minimum):
    x = data.get(key, default)
    if type(x) not in (float, int) or not minimum <= x <= 10000 or not math.isfinite(x):
        raise ValueError(f"{key} için {minimum}–10000 ms aralığında sayı gerekli.")
    return int(x * 1e6)


def run_native(g, data):
    budget = milliseconds(data, "search_ms", 10.1, 0.1)
    proof = milliseconds(data, "proof_ms", 0, 0) if data["mode"] == "v3d" else 0
    seed = int(data.get("seed", 42))
    limit = max(1, min(1000, int(data.get("iterations", 100))))
    import rustworkx

    start = perf_counter_ns()
    if data["mode"] == "v3d":
        h, trace, stats = solve_d(g, budget, seed=seed, limit=limit)
        elapsed = perf_counter_ns() - start
        rounds = stats["checks"]
        stats.update(
            algorithm="K-ADAPT V3-D",
            checkpoints=[
                dict(ms=s.ns / 1e6, phase=s.phase, kept=len(s.edges)) for s in trace
            ],
        )
    else:
        h, info = delta(
            g,
            (monotonic_ns() + budget) / 1e9,
            limit,
            seed=seed,
            planarity_check=boolean_check,
        )
        elapsed = perf_counter_ns() - start
        rounds = info["iterations"]
        stats = dict(algorithm="Rustworkx ΔSearch", checks=info["planarity_calls"])
    if set(h) != set(g) or not edges(h) <= edges(g) or not nx.check_planarity(h)[0]:
        raise RuntimeError("Geçersiz düzlemsel altgraf")
    t = perf_counter_ns()
    cert = prove(g, h, proof) if proof else None
    proof_time = perf_counter_ns() - t if proof else 0
    status = "Geçerli çözüm"
    bound = None
    verified = False
    if cert:
        if cert["status"] == "timeout":
            status = "Kanıt süresi doldu"
        else:
            verified = verify(g, h, cert)
            bound = cert["upper"]
            status = (
                "Optimum kanıtlandı"
                if cert["status"] == "optimal"
                else "Sınır doğrulandı"
            )
    stats.update(
        search_ms=elapsed / 1e6,
        search_budget_ms=budget / 1e6,
        overrun=elapsed > budget,
        proof_ms=proof_time / 1e6,
        proof_budget_ms=proof / 1e6,
        certificate=cert,
        verified=verified,
        optimization_seconds=elapsed / 1e9,
    )
    return h, status, bound, rounds, stats
