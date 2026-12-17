"""R15.14 serial routing benchmark. PYTHONHASHSEED=0."""

import json, random, sys, platform, csv
from pathlib import Path
from time import perf_counter_ns as clock
import networkx as nx
import rustworkx as rx
import numpy as np
from r1513 import graphs, run, encode, load, edges, budget
from kadapt_v3_router import solve_routed

CAP = 250000000
modes = ["base", "conflict", "delta", "router"]


def cohort():
    data = load()
    data.update(graphs())
    for k, (n, es) in json.loads(
        Path(__file__).with_suffix(".json").read_text()
    ).items():
        g = nx.Graph()
        g.add_nodes_from(map(str, range(n)))
        g.add_edges_from((str(u), str(v)) for u, v in es)
        assert g.size() == len(es) and nx.is_bipartite(g)
        data[k] = g
    return data


def route(g):
    if len(g) <= 60 and g.size() <= 200:
        return "small"
    return "structural" if nx.is_bipartite(g) else "general"


def trial(g, m, s):
    if m != "router":
        return run(g, m, s, budget(len(g), g.size()))
    record = []

    def observe(snap):
        record.append((clock() - start, snap.edges))

    start = clock()
    h, _, stats = solve_routed(g, seed=s, observer=observe)
    ns = clock() - start
    assert set(h) == set(g)
    return ns, edges(h), record, stats


def audit(out):
    gs = cohort()
    cache = set()
    seen = set()
    rows = []
    for line in (out / "raw.jsonl").open():
        n, s, r = json.loads(line)
        g = gs[n]
        path = route(g)
        assert (n, s) not in seen and set(r) == set(modes)
        seen.add((n, s))
        assert r["router"]["stats"]["route"] == path
        equal = r["router"]["final"] == r["conflict"]["final"]
        if path == "structural" and r["router"]["stats"]["complete"]:
            assert equal
        for m, v in r.items():
            for field, cut in [
                ("atDelta", r["delta"]["ns"]),
                ("atCap", CAP),
                ("final", v["ns"]),
            ]:
                sol = v[field]
                assert len(sol) == (
                    len(v["final"])
                    if v["ns"] <= cut
                    else max([k for t, k in v["trace"] if t <= cut] + [0])
                )
                key = n, tuple(map(tuple, sol))
                if key in cache:
                    continue
                cache.add(key)
                h = nx.Graph()
                h.add_nodes_from(g)
                h.add_edges_from(sol)
                assert h.size() == len(sol) and all(g.has_edge(*e) for e in sol)
                ok, emb = nx.check_planarity(h)
                assert ok
                emb.check_structure()
            rows.append(
                dict(
                    name=n,
                    seed=s,
                    n=len(g),
                    m=g.size(),
                    route=path,
                    mode=m,
                    ms=v["ns"] / 1e6,
                    late=v["ns"] >= CAP,
                    final=len(v["final"]),
                    atDelta=len(v["atDelta"]),
                    at250=len(v["atCap"]),
                    same13=equal,
                    checks=v["stats"].get("checks"),
                    complete=v["stats"].get("complete"),
                )
            )
    assert seen == {(n, s) for n in gs for s in range(3)}
    with (out / "pairs.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    stats = {}
    for label in ("all", "new", "small", "general", "structural", "new_structural"):
        stats[label] = {}
        for mode in modes:
            sub = [
                r
                for r in rows
                if r["mode"] == mode
                and (
                    label == "all"
                    or label == r["route"]
                    or (label == "new" and r["name"].startswith("new/"))
                    or (
                        label == "new_structural"
                        and r["name"].startswith("new/")
                        and r["route"] == "structural"
                    )
                )
            ]
            stats[label][mode] = dict(
                runs=len(sub),
                ms=np.round(
                    np.percentile([x["ms"] for x in sub], [50, 95, 99, 100]), 3
                ).tolist(),
                **{
                    k: sum(x[k] or 0 for x in sub)
                    for k in (
                        "final",
                        "atDelta",
                        "at250",
                        "late",
                        "same13",
                        "checks",
                        "complete",
                    )
                }
            )
    stats["unique"] = len(cache)
    (out / "summary.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps(stats["structural"]))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    out = Path(sys.argv[1])
    if len(sys.argv) == 2:
        out.mkdir()
        (out / "env.json").write_text(
            json.dumps(
                [sys.version, platform.platform(), rx.__version__, nx.__version__]
            )
        )
        gs = cohort()
        rng = random.Random(1514)
        jobs = [(n, s) for n in gs for s in range(3)]
        rng.shuffle(jobs)
        for m in modes:
            trial(nx.complete_bipartite_graph(5, 6), m, 0)
        with (out / "raw.jsonl").open("w") as f:
            for n, s in jobs:
                raw = {m: trial(gs[n], m, s) for m in rng.sample(modes, len(modes))}
                r = {m: encode(v, raw["delta"][0], CAP) for m, v in raw.items()}
                print(json.dumps([n, s, r], separators=(",", ":")), file=f, flush=True)
    audit(out)
