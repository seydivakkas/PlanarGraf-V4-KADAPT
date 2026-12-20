"""Paired R15.02 experiment and independent replay of saved edge lists."""

import itertools
import json
import math
import platform
import random
import sys
import time
from pathlib import Path
from statistics import mean

import networkx as nx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from arastirma import delta, ldt
from benchmarks.academic_benchmark import canonical, datasets, digest
from kadapt_v3_core import POLICIES, solve

MODES = ("ldt", "delta", *POLICIES)
SEEDS = (0, 1, 2)
BUDGETS = (50, 100)


def graphs():
    for name, g, *_ in datasets():
        if name in ("karate", "les_miserables"):
            yield "development", name, g
    for name, g in [
        ("WS-150201", nx.watts_strogatz_graph(46, 6, 0.3, seed=150201)),
        ("RR-150202", nx.random_regular_graph(5, 46, seed=150202)),
        ("ER-150203", nx.gnp_random_graph(41, 0.24, seed=150203)),
        ("BA-150204", nx.barabasi_albert_graph(44, 3, seed=150204)),
        ("WS-150205", nx.watts_strogatz_graph(38, 8, 0.4, seed=150205)),
        ("ER-150206", nx.gnp_random_graph(31, 0.32, seed=150206)),
    ]:
        yield "previous_validation", name, canonical(g)
    mixed = nx.disjoint_union(nx.complete_graph(9), nx.complete_bipartite_graph(5, 6))
    mixed.add_edge(0, 9)
    yield "routing_probe", "mixed", canonical(mixed)


def measure(g, mode, seed, ms):
    graph = g.copy()
    start = time.monotonic()
    deadline = start + ms / 1000
    if mode in POLICIES:
        h, meta = solve(graph, deadline, mode, seed=seed)
    else:
        fn = ldt if mode == "ldt" else delta
        h, info = fn(
            graph, deadline, 100, **({"seed": seed} if mode == "delta" else {})
        )
        meta = {
            "counts": {mode: info["planarity_calls"]},
            "iterations": info["iterations"],
        }
    elapsed = (time.monotonic() - start) * 1000
    return dict(
        ms=elapsed,
        nodes=sorted(h),
        edges=sorted(sorted(e) for e in h.edges),
        kept=len(h.edges),
        **meta,
    )


def audit(path):
    data = {n: (family, g) for family, n, g in graphs()}
    expected = set(itertools.product(data, SEEDS, BUDGETS, MODES))
    index = {}
    for line in path.read_text().splitlines():
        r = json.loads(line)
        key = (r["graph"], r["seed"], r["budget"], r["mode"])
        family, g = data[key[0]]
        h = nx.Graph()
        h.add_nodes_from(r["nodes"])
        h.add_edges_from(r["edges"])
        if not (
            key in expected
            and r["family"] == family
            and digest(g) == r["sha256"]
            and r["nodes"] == sorted(g)
            and set(h) == set(g)
            and len(h.edges) == len(r["edges"]) == r["kept"]
            and all(g.has_edge(*e) for e in h.edges)
            and nx.check_planarity(h)[0]
            and math.isfinite(r["ms"])
            and r["ms"] >= 0
        ):
            raise ValueError(key)
        expected.remove(key)
        index[key] = r
    if expected:
        raise ValueError("Missing trials")
    for family, ms, mode in itertools.product(
        sorted({f for f, _ in data.values()}), BUDGETS, MODES
    ):
        pairs = [
            (r, index[n, s, b, "delta"])
            for (n, s, b, m), r in index.items()
            if m == mode and b == ms and r["family"] == family
        ]
        print(
            family,
            ms,
            mode,
            sum(a["kept"] for a, _ in pairs),
            round(mean(a["ms"] for a, _ in pairs), 2),
            sum(a["ms"] > ms for a, _ in pairs),
            sum(a["kept"] > b["kept"] and a["ms"] <= b["ms"] for a, b in pairs),
        )


if __name__ == "__main__":
    path = Path(sys.argv[1])
    if sys.argv[2:] == ["--run"]:
        print(platform.python_version(), nx.__version__)
        rng = random.Random(1502)
        with path.open("x") as out:
            for family, name, g in graphs():
                for seed, ms in itertools.product(SEEDS, BUDGETS):
                    for mode in rng.sample(MODES, len(MODES)):
                        row = dict(
                            graph=name,
                            family=family,
                            sha256=digest(g),
                            seed=seed,
                            budget=ms,
                            mode=mode,
                            **measure(g, mode, seed, ms),
                        )
                        print(json.dumps(row, allow_nan=False), file=out, flush=True)
    audit(path)
