"""R15.08-B: compare to uninstrumented completed Delta at min(T_delta,10.10ms)."""

import sys, json, itertools, random
from pathlib import Path
from time import monotonic_ns
import networkx as nx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kadapt_v3_quality import boolean_check
from kadapt_v3_native import solve_d, edges
from arastirma import delta

CAP = 10_100_000
MODES = ("delta", "seed", "D", "delta_trace")


def cohort():
    for i, n in enumerate([32, 38, 44, 50, 56]):
        k = 180820 + 10 * i
        for family, g in [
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
            yield family + str(n), nx.relabel_nodes(g, str)


def measure(g, seed, m):
    log = []

    def emit(e):
        if not log or len(e) > len(log[-1][1]):
            log.append((monotonic_ns() - start, e))

    def probe(h):
        result = boolean_check(h)
        if result[0]:
            emit(edges(h))
        return result

    start = monotonic_ns()
    if m.startswith("delta"):
        h, meta = delta(
            g,
            start / 1e9 + 1,
            100,
            seed=seed,
            planarity_check=probe if m == "delta_trace" else boolean_check,
        )
    else:
        h, _, meta = solve_d(
            g, CAP, seed=seed, exchange=m == "D", observer=lambda s: emit(s.edges)
        )
    elapsed = monotonic_ns() - start
    if set(h) != set(g):
        raise ValueError(m)
    return dict(
        ns=elapsed,
        final=sorted(edges(h)),
        trace=[[t, sorted(e)] for t, e in log],
        meta=meta if not m.startswith("delta") else meta["planarity_calls"],
    )


def run(out):
    rng = random.Random(1808)
    data = dict(cohort())
    jobs = list(itertools.product(data, range(5)))
    rng.shuffle(jobs)
    for m in MODES:
        measure(nx.complete_graph(6), 0, m)
    for name, seed in jobs:
        row = dict(
            name=name,
            seed=seed,
            runs={m: measure(data[name], seed, m) for m in rng.sample(MODES, 4)},
        )
        print(json.dumps(row, separators=(",", ":")), file=out, flush=True)


if __name__ == "__main__":
    with open(sys.argv[1], "x") as out:
        run(out)
