"""R15.08. Primary: graph-level two-sided sign tests of B at Delta finish,
Holm across four budgets. Missing checkpoints are reported, never backfilled.
"""

import sys, json, itertools, random
from pathlib import Path
from time import monotonic_ns
import networkx as nx
from scipy.optimize import milp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kadapt import optimize, clear_cache, es
from arastirma import delta, ldt
from kadapt_v3_incremental import solve_incremental
from kadapt_v3_quality import solve_quality, boolean_check
from kadapt_v3_proof import solve_with_proof, prove, verify

MODES = ("delta", "ldt", "v2", "v5", "B", "v7", "native_delta")
BUDGETS = (50, 100, 250, 1000)


def cohort():
    for i, n in enumerate((32, 40, 48, 56)):
        k = 150800 + i * 10
        for f, g in [
            ("ER", nx.gnp_random_graph(n, 8 / (n - 1), seed=k)),
            ("BA", nx.barabasi_albert_graph(n, 3, seed=k + 1)),
            ("WS", nx.watts_strogatz_graph(n, 8, 0.32, seed=k + 2)),
            ("RR", nx.random_regular_graph(5, n, seed=k + 3)),
            ("BP", nx.bipartite.random_graph(n // 2, n // 2, 12 / n, seed=k + 4)),
            (
                "SBM",
                nx.stochastic_block_model(
                    [n // 2] * 2, [[12 / n, 2 / n], [2 / n, 12 / n]], seed=k + 5
                ),
            ),
        ]:
            yield f + str(n), nx.relabel_nodes(g, str)


def measure(g, ms, seed, mode):
    clear_cache()
    g = g.copy()
    log = []

    def emit(e):
        if not log or len(e) > len(log[-1][1]):
            log.append((monotonic_ns() - start, e))

    def check(h):
        result = nx.check_planarity(h)
        if result[0]:
            emit(es(h))
        return result

    b = ms * 10**6
    start = monotonic_ns()
    deadline = (start + b) / 1e9
    if mode in ("delta", "native_delta"):
        h, _ = delta(
            g,
            deadline,
            100,
            seed=seed,
            planarity_check=boolean_check if mode == "native_delta" else None,
        )
    elif mode == "ldt":
        h, _ = ldt(g, deadline, 100, planarity_check=check)
    elif mode == "v2":
        h, _ = optimize(
            g,
            deadline,
            100,
            seed=seed,
            reuse=False,
            incumbent_observer=lambda t, p, e: emit(e),
        )
    else:
        fn = {"B": solve_quality, "v5": solve_incremental, "v7": solve_with_proof}[mode]
        h, _, _ = fn(g, b, seed=seed, observer=lambda s: emit(s.edges))
    elapsed = monotonic_ns() - start
    if set(h) != set(g):
        raise ValueError(mode)
    return dict(ns=elapsed, final=sorted(es(h)), trace=[[t, sorted(e)] for t, e in log])


def run(out):
    data = dict(cohort())
    rng = random.Random(1508)
    jobs = list(itertools.product(data, BUDGETS, range(3)))
    rng.shuffle(jobs)
    for m in MODES:
        measure(nx.relabel_nodes(nx.complete_graph(6), str), 50, 0, m)
    for name, ms, seed in jobs:
        g = data[name]
        runs = {m: measure(g, ms, seed, m) for m in rng.sample(MODES, len(MODES))}
        h = nx.Graph()
        h.add_nodes_from(g)
        h.add_edges_from(runs["v7"]["final"])
        t = monotonic_ns()
        cert = prove(g, h, 50_000_000)
        proof_ns = monotonic_ns() - t
        if cert["status"] != "timeout":
            verify(g, h, cert)
        print(
            json.dumps(
                dict(
                    name=name, ms=ms, seed=seed, runs=runs, proof_ns=proof_ns, cert=cert
                ),
                separators=(",", ":"),
            ),
            file=out,
            flush=True,
        )


if __name__ == "__main__":
    with open(sys.argv[1], "x") as out:
        run(out)
