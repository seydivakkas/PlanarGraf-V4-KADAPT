"""Paired proof replay: search only once per graph, seed and budget."""

import sys, json, itertools
from pathlib import Path
from time import monotonic_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmarks.r15_quality import cohort, boolean_check
from kadapt_v3_proof import solve_with_proof, prove, verify, edges


def run(out):
    for family, k, g in cohort():
        for seed, ms in itertools.product(range(3), (50, 100)):
            h, trace, stats = solve_with_proof(g, ms * 10**6, seed=seed)
            row = dict(
                family=family,
                k=k,
                seed=seed,
                ms=ms,
                search_ns=stats["search_ns"],
                solution=sorted(edges(h)),
                proofs=[],
            )
            for budget in (5, 50):
                t = monotonic_ns()
                c = prove(g, h, budget * 10**6)
                elapsed = monotonic_ns() - t
                if c["status"] != "timeout":
                    verify(g, h, json.loads(json.dumps(c)))
                if sorted(edges(h)) != row["solution"]:
                    raise ValueError("modified")
                row["proofs"].append(dict(ms=budget, ns=elapsed, cert=c))
            print(json.dumps(row, separators=(",", ":")), file=out, flush=True)


if __name__ == "__main__":
    boolean_check(next(cohort())[2])
    with open(sys.argv[1], "x") as out:
        run(out)
