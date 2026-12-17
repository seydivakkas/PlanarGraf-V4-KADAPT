"""Fixed, adaptive, certified-only and certified+native, paired randomized order."""

import sys, json, random, itertools
from pathlib import Path
from time import monotonic_ns
import networkx as nx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kadapt_v3_quality import solve_quality, boolean_check
from kadapt_v3_incremental import solve_incremental, edges
from kadapt_v3_gain import solve_gain


def cohort():
    for s in range(160621, 160625):
        yield "ER", s, nx.gnp_random_graph(42, 0.21, seed=s)
        yield "BA", s, nx.barabasi_albert_graph(47, 3, seed=s)
        yield "WS", s, nx.watts_strogatz_graph(40, 8, 0.35, seed=s)
        yield "RR", s, nx.random_regular_graph(5, 44, seed=s)


def run(out):
    rng = random.Random(1606)
    boolean_check(nx.path_graph(3))
    modes = dict(
        fixed=solve_incremental,
        adaptive=solve_gain,
        certified=solve_quality,
        native=solve_quality,
    )
    for family, key, g in cohort():
        for ms, seed in itertools.product((50, 100), range(3)):
            row = dict(
                family=family,
                key=key,
                ms=ms,
                seed=seed,
                source=sorted(edges(g)),
                runs={},
            )
            for mode in rng.sample(list(modes), 4):
                kw = dict(native=False) if mode == "certified" else {}
                t = monotonic_ns()
                h, trace, stats = modes[mode](g, ms * 10**6, seed=seed, **kw)
                elapsed = monotonic_ns() - t
                if set(h) != set(g) or edges(h) != trace[-1].edges:
                    raise ValueError(mode)
                row["runs"][mode] = dict(
                    ns=elapsed,
                    meta=stats,
                    trace=[[p.ns, p.phase, sorted(p.edges)] for p in trace],
                )
            print(json.dumps(row, separators=(",", ":")), file=out, flush=True)


if __name__ == "__main__":
    with open(sys.argv[1], "x") as out:
        run(out)
