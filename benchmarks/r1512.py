"""Paired timings and isolated process memory. No external data fetch."""

import json, sys, random, platform, subprocess
from pathlib import Path
from time import perf_counter_ns as clock, monotonic
import networkx as nx
import numpy as np
import rustworkx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kadapt_v3_deadline import solve_deadline
from kadapt_v3_instant import solve_instant, budget
from kadapt_v3_quality import boolean_check
from arastirma import delta

QUEEN = "geo/10740_queen"


def load():
    data = json.loads(Path(__file__).with_name("r1511.json").read_text())
    for k, (n, es) in json.loads(
        Path(__file__).with_suffix(".json").read_text()
    ).items():
        data[k] = [list(map(str, range(n))), [(str(u), str(v)) for u, v in es]]
    out = {}
    for name, (nodes, es) in data.items():
        h = nx.Graph()
        h.add_nodes_from(nodes)
        h.add_edges_from(es)
        assert h.size() == len(es)
        out[name] = h
    return out


def measure(g, m, s, cap, keep=True, exchange=True):
    snaps = []

    def observe(x):
        if keep:
            snaps.append((clock() - start, x))

    start = clock()
    if m == "delta":
        h, meta = delta(g, monotonic() + 10, 100, seed=s, planarity_check=boolean_check)
        meta = {"checks": meta["planarity_calls"]}
    else:
        fn = solve_instant if m == "base" else solve_deadline
        h, _, meta = fn(g, cap, seed=s, observer=observe, exchange=exchange)
    elapsed = clock() - start
    return h, elapsed, snaps, meta


def memory(name, m):
    import psutil, gc

    g = load()[name]
    cap = budget(len(g), g.size())
    p = psutil.Process()
    gc.collect()

    def peak():
        if sys.platform == "win32":
            return p.memory_info().peak_wset
        import resource

        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024

    before = peak()
    result = measure(g, m, 0, cap, False)
    print(json.dumps([name, m, before, peak(), result[0].size()]))


def encode(g, m, res, ref, cap):
    h, t, log, meta = res
    assert set(h) == set(g)
    final = sorted(tuple(sorted(e)) for e in h.edges)
    trace = [[tick, x.phase, len(x.edges)] for tick, x in log]
    assert all(a[2] < b[2] and a[0] <= b[0] for a, b in zip(trace, trace[1:]))
    if log:
        assert sorted(log[-1][1].edges) == final

    def at(cut):
        if t <= cut:
            return final
        return next((sorted(x.edges) for tick, x in reversed(log) if tick <= cut), [])

    return dict(
        ns=t, final=final, matched=at(ref), hard=at(cap), meta=meta, trace=trace
    )


def main(out):
    out.mkdir()
    data = load()
    rng = random.Random(151212)
    modes = ["base", "candidate", "delta"]
    for m in modes:
        measure(nx.complete_graph(8), m, 1, 10100000)
    jobs = [(n, s) for n in data for s in range(3 if n.startswith("large/") else 5)]
    rng.shuffle(jobs)
    with (out / "raw.jsonl").open("w") as f:
        for n, s in jobs:
            g = data[n]
            cap = budget(len(g), g.size())
            raw = {m: measure(g, m, s, cap) for m in rng.sample(modes, 3)}
            r = {m: encode(g, m, v, raw["delta"][1], cap) for m, v in raw.items()}
            print(json.dumps([n, s, cap, r], separators=(",", ":")), file=f, flush=True)
    g = data[QUEEN]
    tests = [
        (m, cap, ex, i)
        for m in modes[:2]
        for cap, ex in [
            (budget(len(g), g.size()), True),
            (500000000, True),
            (500000000, False),
        ]
        for i in range(10)
    ]
    rng.shuffle(tests)
    with (out / "queen.jsonl").open("w") as f:
        for m, cap, ex, i in tests:
            res = measure(g, m, 3, cap, True, ex)
            print(
                json.dumps(
                    [m, cap, ex, i, encode(g, m, res, cap, cap)], separators=(",", ":")
                ),
                file=f,
            )
    mem = [
        json.loads(subprocess.check_output([sys.executable, __file__, "memory", n, m]))
        for n in [QUEEN] + [k for k in data if k.startswith("large/")]
        for m in modes
    ]
    (out / "memory.json").write_text(json.dumps(mem))
    (out / "env.json").write_text(
        json.dumps(
            [platform.platform(), sys.version, nx.__version__, rustworkx.__version__]
        )
    )
    audit(out)


def audit(out):
    graphs = load()
    seen = set()
    cache = set()

    def check(n, r):
        g = graphs[n]
        for field in ["final", "matched", "hard"]:
            es = r[field]
            key = n, tuple(map(tuple, es))
            if key in cache:
                continue
            cache.add(key)
            h = nx.Graph()
            h.add_nodes_from(g)
            h.add_edges_from(es)
            assert h.size() == len(es) and all(g.has_edge(*e) for e in es)
            ok, emb = nx.check_planarity(h)
            assert ok
            emb.check_structure()

    rows = []
    for line in (out / "raw.jsonl").open():
        n, s, cap, r = json.loads(line)
        assert (n, s) not in seen and set(r) == {"base", "candidate", "delta"}
        seen.add((n, s))
        for m, v in r.items():
            check(n, v)
            for field, cut in [("matched", r["delta"]["ns"]), ("hard", cap)]:
                assert len(v[field]) == (
                    len(v["final"])
                    if v["ns"] <= cut
                    else max([k for t, _, k in v["trace"] if t <= cut] + [0])
                )
            rows.append(
                (
                    n,
                    s,
                    m,
                    cap,
                    v["ns"],
                    len(v["matched"]),
                    len(v["final"]),
                    len(v["hard"]),
                )
            )
    assert seen == {
        (k, s) for k in graphs for s in range(3 if k.startswith("large/") else 5)
    }
    queen = []
    for line in (out / "queen.jsonl").open():
        m, c, e, i, r = json.loads(line)
        check(QUEEN, r)
        queen.append([m, c, e, i, r["ns"], r["meta"]["seed_kept"], len(r["final"])])
    assert len(queen) == 60
    summary = {}
    for group in ["original", "large", "all"]:
        summary[group] = {}
        for m in ["base", "candidate", "delta"]:
            sub = [
                a
                for a in rows
                if a[2] == m
                and (group == "all" or a[0].startswith("large/") == (group == "large"))
            ]
            a = np.array([x[3:] for x in sub])
            summary[group][m] = dict(
                n=len(a),
                ms=np.round(
                    np.percentile(a[:, 1] / 1e6, [50, 95, 99, 100]), 4
                ).tolist(),
                late=int(sum(a[:, 1] > a[:, 0])),
                matched=int(sum(a[:, 2])),
                final=int(sum(a[:, 3])),
                hard=int(sum(a[:, 4])),
            )
    summary["unique"] = len(cache)
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    (out / "rows.json").write_text(json.dumps(rows))
    print(json.dumps(summary))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError()
    if sys.argv[1] == "memory":
        memory(*sys.argv[2:])
    elif sys.argv[1] == "audit":
        audit(Path(sys.argv[2]))
    else:
        main(Path(sys.argv[1]))
