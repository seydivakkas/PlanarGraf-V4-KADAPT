"""R15.20 paired benchmark. Set PYTHONHASHSEED=0."""

from pathlib import Path
import random, hashlib, json, sys, platform, csv, math
from time import perf_counter_ns as clock
import numpy as np, networkx as nx, rustworkx as rx
from r1519 import graphs as prior, run as previous, encode, edges, CAP
from kadapt_v3_race import solve_race

modes = (
    "selective",
    "portfolio",
    "protected",
    "phase",
    "dfs",
    "seeded",
    "race",
    "delta",
)


def graphs():
    gs = {
        k: v
        for k, v in prior().items()
        if k
        in {
            "test18/gilgais",
            "test19/babies",
            "new/Boston",
            "new/midwest",
            "new/iris",
            "new/crabs",
            "external/storms",
            "external/txhousing",
            "external/steves_clothes",
        }
    }
    path = Path(__file__).with_suffix(".json")
    assert (
        hashlib.sha256(path.read_bytes()).hexdigest()
        == "731e5a263b20eaea06aaa7d5b13b17ca3e39ea707ed94ff1d655f5d0a7c3dddc"
    )
    assert (
        hashlib.sha256((path.parents[1] / "r1516_model.json").read_bytes()).hexdigest()
        == "1d820790de320d5462031b866dfcbae5f773d61c207843e7f2b73a3133a60c0b"
    )
    for name, (n, es) in json.loads(path.read_text()).items():
        g = nx.Graph()
        g.add_nodes_from(map(str, range(n)))
        g.add_edges_from((str(u), str(v)) for u, v in es)
        assert g.size() == len(es)
        gs[name] = g
    return gs


def run(g, m, s):
    if m not in ("race", "dfs", "seeded"):
        return previous(g, m, s)
    log = []

    def obs(x):
        log.append((clock() - start, x.edges))

    start = clock()
    h, _, stats = solve_race(g, policy=m, seed=s, observer=obs)
    elapsed = clock() - start
    assert set(h) == set(g)
    return elapsed, edges(h), log, stats


def audit(out):
    gs = graphs()
    seen = set()
    cache = set()
    rows = []
    for line in (out / "raw.jsonl").open():
        n, s, r = json.loads(line)
        assert (n, s) not in seen and set(r) == set(modes)
        seen.add((n, s))
        g = gs[n]
        row = dict(graph=n, seed=s, n=len(g), m=g.size())
        for m, v in r.items():
            trace = v["trace"]
            assert all(a <= c and b < d for (a, b), (c, d) in zip(trace, trace[1:]))
            if trace:
                assert trace[-1][0] <= v["ns"] and trace[-1][1] == len(v["final"])
            for key, t in [
                ("final", v["ns"]),
                ("atDelta", r["delta"]["ns"]),
                ("atCap", CAP),
            ]:
                es = v[key]
                if t >= v["ns"]:
                    assert es == v["final"]
                else:
                    assert len(es) == max([k for tick, k in trace if tick <= t] + [0])
                ident = n, tuple(map(tuple, es))
                if ident in cache:
                    continue
                cache.add(ident)
                h = nx.Graph()
                h.add_nodes_from(g)
                h.add_edges_from(es)
                assert len(es) == h.size() and all(g.has_edge(*e) for e in es)
                ok, emb = nx.check_planarity(h)
                assert ok
                emb.check_structure()
            row[m + "Ms"] = v["ns"] / 1e6
            row[m + "Final"] = len(v["final"])
            row[m + "Cap"] = len(v["atCap"])
            row[m + "Matched"] = min(len(v["atCap"]), len(v["atDelta"]))
            row[m + "Runs"] = len(v["stats"].get("runs", {}))
        row["winner"] = r["race"]["stats"]["winner"]
        rows.append(row)
    assert len(gs) == 25 and seen == {(n, s) for n in gs for s in range(3)}
    with (out / "pairs.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    summary = {"unique": len(cache)}
    for group in ["external", "diagnostic", "all"]:
        sub = [
            r
            for r in rows
            if group == "all"
            or r["graph"].startswith("test20/") == (group == "external")
        ]

        def col(k):
            return np.array([r[k] for r in sub])

        def wtl(d):
            return [int(sum(d > 0)), int(sum(d == 0)), int(sum(d < 0))]

        stats = {}
        for m in modes:
            times = col(m + "Ms")
            stats[m] = dict(
                ms=np.percentile(times, [50, 95, 99, 100]).round(3).tolist(),
                late=int(sum(times >= 250)),
                totals=[int(sum(col(m + k))) for k in ["Final", "Cap", "Matched"]],
                branches=int(sum(col(m + "Runs"))),
                extra=int(sum(np.maximum(0, col(m + "Runs") - 1))),
            )
        for ref in (
            "portfolio",
            "selective",
            "protected",
            "phase",
            "dfs",
            "seeded",
            "delta",
        ):
            diff = col("raceCap") - col(ref + "Final")
            if ref == "delta":
                diff = col("raceMatched") - col("deltaFinal")
            means = np.array(
                [diff[col("graph") == n].mean() for n in sorted(set(col("graph")))]
            )
            a, _, b = wtl(means)
            p = min(
                1,
                2
                * sum(math.comb(a + b, i) for i in range(min(a, b) + 1))
                / 2 ** (a + b),
            )
            stats["vs_" + ref] = dict(
                pairs=wtl(diff),
                graphs=wtl(means),
                sign_p=p,
                mean=float(means.mean()),
                ci=np.percentile(
                    np.random.default_rng(1516)
                    .choice(means, (20000, len(means)))
                    .mean(axis=1),
                    [2.5, 97.5],
                ).tolist(),
            )
        summary[group] = stats
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(summary["external"])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError()
    out = Path(sys.argv[1])
    if len(sys.argv) == 2:
        gs = graphs()
        out.mkdir()
        (out / "env.json").write_text(
            json.dumps(
                [platform.platform(), sys.version, nx.__version__, rx.__version__]
            )
        )
        jobs = [(k, s) for k in gs for s in range(3)]
        rng = random.Random(1520)
        rng.shuffle(jobs)
        for m in modes:
            run(nx.complete_graph(7), m, 0)
        with (out / "raw.jsonl").open("w") as f:
            for n, s in jobs:
                raw = {m: run(gs[n], m, s) for m in rng.sample(modes, 8)}
                r = {m: encode(v, raw["delta"][0], CAP) for m, v in raw.items()}
                print(json.dumps([n, s, r], separators=(",", ":")), file=f, flush=True)
    audit(out)
