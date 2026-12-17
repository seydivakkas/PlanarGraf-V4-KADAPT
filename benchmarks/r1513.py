"""R15.13: 2 development and 3 held-out networks, plus previous bipartite networks."""

from r1512 import load, boolean_check, delta, solve_instant, budget
from kadapt_v3_structural import solve_structural, edges, forest, reduce_paths
import networkx as nx, rustworkx as rx
import sys, json, random, platform, hashlib
from pathlib import Path
from time import perf_counter_ns as clock, monotonic


def graphs():
    gs = load()
    result = {
        k: g
        for k, g in gs.items()
        if nx.is_bipartite(g) and k not in ("large/streets", "large/tokyomet262")
    }
    for k, (n, es) in json.loads(
        Path(__file__).with_suffix(".json").read_text()
    ).items():
        g = nx.Graph()
        g.add_nodes_from(map(str, range(n)))
        g.add_edges_from((str(u), str(v)) for u, v in es)
        result["hold/" + k] = g
    return result


def run(g, mode, seed, cap):
    record = []

    def observe(s):
        record.append((clock() - start, s.edges))

    start = clock()
    if mode == "delta":
        h, d = delta(g, monotonic() + 20, 100, seed=seed, planarity_check=boolean_check)
        d = {"checks": d["planarity_calls"], "raw": d["raw_edges"]}
    elif mode == "base":
        h, _, d = solve_instant(g, cap, seed=seed, observer=observe)
    else:
        orders = {
            "adaptive": ("conflict", "low", "shuffle"),
            "multi": ("conflict", "low", "shuffle"),
            "random3": ("shuffle",) * 3,
        }
        h, _, d = solve_structural(
            g,
            cap if mode == "adaptive" else 20000000000,
            seed=seed,
            strategies=orders.get(mode, (mode,)),
            observer=observe,
        )
    ns = clock() - start
    assert set(h) == set(g)
    return ns, edges(h), record, d


def encode(raw, ref, cap):
    t, es, trace, d = raw
    assert all(a[0] <= b[0] and len(a[1]) < len(b[1]) for a, b in zip(trace, trace[1:]))
    if trace:
        assert trace[-1][1] == es

    def score(limit):
        return (
            sorted(es)
            if t <= limit
            else next((sorted(e) for tick, e in reversed(trace) if tick <= limit), [])
        )

    return dict(
        ns=t,
        final=sorted(es),
        atDelta=score(ref),
        atCap=score(cap),
        trace=[[tick, len(e)] for tick, e in trace],
        stats=d,
    )


def audit(path):
    gs = graphs()
    cache = set()
    seen = set()
    for line in (path / "raw.jsonl").open():
        n, s, cap, r = json.loads(line)
        g = gs[n]
        assert (n, s) not in seen and set(r) == set(modes)
        seen.add((n, s))
        for m, v in r.items():
            assert v["ns"] < 20000000000
            for field, limit in [
                ("final", v["ns"]),
                ("atDelta", r["delta"]["ns"]),
                ("atCap", cap),
            ]:
                es = v[field]
                assert len(es) == (
                    len(v["final"])
                    if v["ns"] <= limit
                    else max([k for t, k in v["trace"] if t <= limit] + [0])
                )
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
            assert len(v["final"]) <= r["conflict"]["stats"]["upper"]
    assert seen == {(n, s) for n in gs for s in range(3)}
    print("PASS", len(seen), len(seen) * len(modes), len(cache))


modes = [
    "delta",
    "base",
    "adaptive",
    "lex",
    "low",
    "conflict",
    "shuffle",
    "random3",
    "multi",
]
if __name__ == "__main__":
    path = Path(sys.argv[1])
    if not __debug__:
        raise RuntimeError()
    if len(sys.argv) == 2:
        path.mkdir()
        (path / "env.json").write_text(
            json.dumps(
                [platform.platform(), sys.version, nx.__version__, rx.__version__]
            )
        )
        gs = graphs()
        rng = random.Random(1513)
        jobs = [(n, s) for n in gs for s in range(3)]
        rng.shuffle(jobs)
        for m in modes:
            run(nx.complete_bipartite_graph(4, 4), m, 0, 10000000)
        with (path / "raw.jsonl").open("w") as out:
            for n, s in jobs:
                g = gs[n]
                cap = budget(len(g), g.size())
                raw = {m: run(g, m, s, cap) for m in rng.sample(modes, len(modes))}
                r = {m: encode(v, raw["delta"][0], cap) for m, v in raw.items()}
                print(
                    json.dumps([n, s, cap, r], separators=(",", ":")),
                    file=out,
                    flush=True,
                )
    audit(path)
