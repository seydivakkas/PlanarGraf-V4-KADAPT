"""Run serially with PYTHONHASHSEED=0. No network access required."""

import json, sys, random, platform, tracemalloc, gc
from pathlib import Path
from time import perf_counter_ns as clock, monotonic
import networkx as nx
import rustworkx
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kadapt_v3_native import solve_d, edges
from kadapt_v3_instant import solve_instant, budget
from kadapt_v3_quality import boolean_check
from arastirma import delta


def run(g, s, m, save=True):
    log = []

    def observe(a):
        if save:
            log.append((clock() - start, a.edges))

    cap = budget(len(g), g.size())
    start = clock()
    if m == "delta":
        h, _ = delta(g, monotonic() + 2, 100, seed=s, planarity_check=boolean_check)
    else:
        fn = solve_d if m.startswith("old") else solve_instant
        h, trace, _ = fn(
            g,
            10100000 if m.endswith("Fixed") else (cap if fn == solve_d else None),
            seed=s,
            observer=observe,
        )
    ns = clock() - start
    if not save:
        return h
    assert set(h) == set(g)
    return [ns, sorted(edges(h)), [[t, sorted(es)] for t, es in log]]


def audit(g, rec):
    t, final, log = rec
    last = -1
    for ns, es in log + [[t, final]]:
        assert last <= ns
        last = ns
        h = nx.Graph()
        h.add_nodes_from(g)
        h.add_edges_from(es)
        assert h.size() == len(es) and all(g.has_edge(*e) for e in es)
        ok, emb = nx.check_planarity(h)
        assert ok
        emb.check_structure()
    if log:
        assert nx.is_forest(nx.Graph(log[0][1])) and len(log[0][1]) == len(
            g
        ) - nx.number_connected_components(g)
        assert final == log[-1][1] and all(
            len(a[1]) < len(b[1]) for a, b in zip(log, log[1:])
        )


def main():
    if not __debug__:
        raise RuntimeError("assertions required")
    out = Path(sys.argv[1])
    out.mkdir()
    graphs = {}
    for name, (nodes, es) in json.loads(
        Path(__file__).with_suffix(".json").read_text()
    ).items():
        g = nx.Graph()
        g.add_nodes_from(nodes)
        g.add_edges_from(es)
        assert len(g) == len(nodes) and g.size() == len(es)
        graphs[name] = g
    modes = ["oldFixed", "old", "newFixed", "new", "delta"]
    rng = random.Random(1511)
    jobs = [(k, s) for k in graphs for s in range(5)]
    rng.shuffle(jobs)
    for m in modes:
        run(nx.complete_graph(7), 0, m)
    with (out / "raw.jsonl").open("w") as f:
        for name, s in jobs:
            runs = {m: run(graphs[name], s, m) for m in rng.sample(modes, 5)}
            print(
                json.dumps([name, s, runs], separators=(",", ":")), file=f, flush=True
            )
    mem = {}
    for name, g in graphs.items():
        mem[name] = {}
        for m in rng.sample(["new", "old", "delta"], 3):
            gc.collect()
            tracemalloc.start()
            run(g, 0, m, False)
            mem[name][m] = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
    (out / "memory.json").write_text(json.dumps(mem))
    rows = []
    for line in (out / "raw.jsonl").read_text().splitlines():
        name, s, runs = json.loads(line)
        g = graphs[name]
        for m, (ns, es, log) in runs.items():
            audit(g, runs[m])
            ref = runs["delta"][0]
            cap = 10100000 if m.endswith("Fixed") else budget(len(g), g.size())

            def at(t):
                return max(
                    [len(e) for tick, e in log if tick <= t]
                    + [len(es) if ns <= t else 0]
                )

            rows.append(
                dict(
                    name=name,
                    seed=s,
                    mode=m,
                    first=log[0][0] if log else None,
                    ns=ns,
                    cap=cap if log else None,
                    score=at(ref),
                    hard=at(min(cap, ref)) if log else len(es),
                    final=len(es),
                    ref=len(runs["delta"][1]),
                    published=len(log),
                )
            )
    assert len(rows) == 700
    (out / "rows.json").write_text(json.dumps(rows))
    stats = dict(
        platform=platform.platform(),
        python=sys.version,
        nx=nx.__version__,
        rx=rustworkx.__version__,
        checks=sum(r["published"] + 1 for r in rows),
    )
    for group in ["all", "legacy", "geo", "sport", "flight", "newdata"]:
        stats[group] = {}
        for m in modes:
            sub = [
                r
                for r in rows
                if r["mode"] == m
                and (
                    group == "all"
                    or r["name"].startswith(group + "/")
                    or (group == "newdata" and not r["name"].startswith("legacy/"))
                )
            ]

            def col(k):
                return np.array([r[k] for r in sub])

            def quant(x):
                return np.round(np.percentile(x, [50, 95, 99]), 3).tolist()

            x = col("score") - col("ref")
            stats[group][m] = dict(
                first_us=quant(col("first") / 1e3) if m != "delta" else None,
                ms=quant(col("ns") / 1e6),
                score=int(sum(col("score"))),
                hard=int(sum(col("hard"))),
                final=int(sum(col("final"))),
                wtl=[int(sum(x > 0)), int(sum(x == 0)), int(sum(x < 0))],
                late=int(sum(col("ns") > col("cap"))) if m != "delta" else None,
                peakKiB=(
                    quant([mem[n][m] / 1024 for n in sorted(set(col("name")))])
                    if m in ("new", "old", "delta")
                    else None
                ),
            )
    (out / "summary.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps(stats))


if __name__ == "__main__":
    main()
