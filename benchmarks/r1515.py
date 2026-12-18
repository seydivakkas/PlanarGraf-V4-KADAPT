"""Frozen paired portfolio benchmark. PYTHONHASHSEED=0."""

import json, sys, platform, random, csv, hashlib
from pathlib import Path
from time import perf_counter_ns as clock
import networkx as nx, numpy as np, rustworkx as rx
from r1514 import cohort, trial, encode, edges, CAP
from kadapt_v3_portfolio import solve_portfolio


def data():
    gs = cohort()
    p = Path(__file__).with_suffix(".json")
    assert (
        hashlib.sha256(p.read_bytes()).hexdigest()
        == "c0f8bfef590291407e3ec03bc19fd659011762a8dc09c19077d197e82318c915"
    )
    for k, (n, es) in json.loads(p.read_text()).items():
        h = nx.Graph()
        h.add_nodes_from(map(str, range(n)))
        h.add_edges_from((str(u), str(v)) for u, v in es)
        assert h.size() == len(es)
        gs[k] = h
    return gs


def measure(g, m, s):
    if m != "portfolio":
        return trial(g, m, s)
    log = []

    def observer(x):
        log.append((clock() - start, x.edges))

    start = clock()
    h, _, d = solve_portfolio(g, seed=s, observer=observer)
    ns = clock() - start
    assert set(h) == set(g)
    return ns, edges(h), log, d


modes = ["portfolio", "delta", "router"]


def audit(out):
    gs = data()
    rows = []
    seen = set()
    unique = set()
    for line in (out / "raw.jsonl").open():
        n, s, r = json.loads(line)
        assert (n, s) not in seen and set(r) == set(modes)
        seen.add((n, s))
        g = gs[n]
        p = r["portfolio"]
        d = r["delta"]
        a = p["stats"]["runs"].get("delta", {})
        if a.get("raw_done"):
            assert a["raw"] == d["stats"]["raw"] <= len(p["final"])
        if a.get("complete"):
            assert a["kept"] == len(d["final"]) <= len(p["final"])
        for mode, v in r.items():
            assert all(
                t <= u and i < j for (t, i), (u, j) in zip(v["trace"], v["trace"][1:])
            )
            if v["trace"]:
                assert v["trace"][-1][0] <= v["ns"] and v["trace"][-1][1] == len(
                    v["final"]
                )
            for field, t in [("atDelta", d["ns"]), ("atCap", CAP), ("final", v["ns"])]:
                es = v[field]
                if t >= v["ns"]:
                    assert es == v["final"]
                else:
                    assert len(es) == max(
                        [k for tick, k in v["trace"] if tick <= t] + [0]
                    )
                key = (n, tuple(map(tuple, es)))
                if key in unique:
                    continue
                unique.add(key)
                h = nx.Graph()
                h.add_nodes_from(g)
                h.add_edges_from(es)
                assert h.size() == len(es) and all(g.has_edge(*e) for e in es)
                ok, emb = nx.check_planarity(h)
                assert ok
                emb.check_structure()
        row = dict(
            name=n,
            seed=s,
            n=len(g),
            m=g.size(),
            raw=d["stats"]["raw"],
            raw_done=bool(a.get("raw_done")),
            completed=bool(a.get("complete")),
        )
        row.update(
            {k: p["stats"][k] for k in ("risk", "first", "winner", "cv", "density")}
        )
        for mode, v in r.items():
            row[mode + "Ms"] = v["ns"] / 1e6
            for field in ["atCap", "atDelta", "final"]:
                row[mode + field] = len(v[field])
        rows.append(row)
    assert len(gs) == 54 and seen == {(k, s) for k in gs for s in range(3)}
    with (out / "pairs.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    summary = {"unique": len(unique)}
    for label in ["dev", "test", "all"]:
        sub = [
            r
            for r in rows
            if label == "all" or r["name"].startswith("test/") == (label == "test")
        ]

        def col(k):
            return np.array([r[k] for r in sub])

        def wtl(x):
            return [int(sum(x > 0)), int(sum(x == 0)), int(sum(x < 0))]

        v = dict(
            N=len(sub),
            late=int(sum(col("portfolioMs") >= 250)),
            seed=int(sum(col("raw_done"))),
            completed=int(sum(col("completed"))),
            below_raw=int(sum(col("portfoliofinal") < col("raw"))),
        )
        for m in modes:
            v[m] = dict(
                ms=np.round(
                    np.percentile(col(m + "Ms"), [50, 95, 99, 100]), 3
                ).tolist(),
                totals=[int(sum(col(m + k))) for k in ["final", "atDelta", "atCap"]],
            )
        for k in ["final", "atDelta", "atCap"]:
            diff = col("portfolio" + k) - col("deltafinal")
            v[k] = wtl(diff)
            v[k + "Graphs"] = wtl(
                np.array(
                    [diff[col("name") == n].sum() for n in sorted(set(col("name")))]
                )
            )
        diff = np.minimum(col("portfolioatDelta"), col("portfolioatCap")) - col(
            "deltafinal"
        )
        means = np.array(
            [diff[col("name") == n].mean() for n in sorted(set(col("name")))]
        )
        v["primary"] = wtl(diff)
        v["primaryGraphs"] = wtl(means)
        wins, _, losses = v["primaryGraphs"]
        import math

        v["sign_p"] = min(
            1.0,
            2
            * sum(math.comb(wins + losses, i) for i in range(min(wins, losses) + 1))
            / 2 ** (wins + losses),
        )
        v["primaryTotal"] = int(sum(diff + col("deltafinal")))
        summary[label] = v
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(summary)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError()
    out = Path(sys.argv[1])
    if len(sys.argv) == 2:
        gs = data()
        out.mkdir()
        (out / "env.json").write_text(
            json.dumps(
                [platform.platform(), sys.version, nx.__version__, rx.__version__]
            )
        )
        jobs = [(n, s) for n in gs for s in range(3)]
        rng = random.Random(1515)
        rng.shuffle(jobs)
        for m in modes:
            measure(nx.complete_graph(7), m, 0)
        with (out / "raw.jsonl").open("w") as f:
            for n, s in jobs:
                raw = {m: measure(gs[n], m, s) for m in rng.sample(modes, 3)}
                r = {m: encode(v, raw["delta"][0], CAP) for m, v in raw.items()}
                print(json.dumps([n, s, r], separators=(",", ":")), file=f, flush=True)
    audit(out)
