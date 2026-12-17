import sys, json, random, itertools
from pathlib import Path
from time import monotonic_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmarks.r15_core import graphs
from kadapt_v3_incremental import solve_incremental, edges
from kadapt_v3_gain import solve_gain


def run(out):
    rng = random.Random(1506)
    for rep in range(3):
        for f, n, g in graphs():
            for b, s in itertools.product((50, 100), range(3)):
                row = dict(rep=rep, family=f, name=n, ms=b, seed=s)
                for fn in rng.sample([solve_gain, solve_incremental], 2):
                    t = monotonic_ns()
                    h, trace, meta = fn(g, b * 10**6, seed=s)
                    elapsed = monotonic_ns() - t
                    if set(h) != set(g) or edges(h) != trace[-1].edges:
                        raise ValueError(n)
                    row[fn.__name__] = dict(
                        ns=elapsed,
                        meta=meta,
                        trace=[[p.ns, p.phase, sorted(p.edges)] for p in trace],
                    )
                print(json.dumps(row, separators=(",", ":")), file=out, flush=True)


if __name__ == "__main__":
    with open(sys.argv[1], "x") as out:
        run(out)
