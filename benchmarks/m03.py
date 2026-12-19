"""M03 fixed 250 ms paired study. PYTHONHASHSEED=0, BLAS threads=1."""

import hashlib
import itertools
import json
import os
import random
import sys
import tarfile
import time
from pathlib import Path

import networkx as nx
import scipy.optimize  # noqa: F401 - exclude cold imports from all timed cells

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kadapt as k
from arastirma import delta, ldt

CAP = 0.250
OPS = "hitting_set guided_delta multi_exchange batch exchange destroy_repair ldt local_ilp global_ilp".split()
REFS = ["ms_greedy", "ms_ldt", "ms_delta"]
MODES = REFS + ["full", "rebuild", "portfolio"] + ["off_" + op for op in OPS]
ORACLE = k.BlockOracle


class Rebuild:
    def __init__(self, v):
        self.v = v

    def planar(self, edges):
        return nx.check_planarity(k.graph(self.v, edges))[0]


def graphs(path):
    assert (
        hashlib.sha256(path.read_bytes()).hexdigest()
        == "94f0b300a347d4856b37e4650b6cdf6d2999d22159f5cc0d7aa9bedc42b16d89"
    )
    with tarfile.open(path) as archive:
        entries = [m for m in archive if m.name.endswith(".graphml")]
        for low, high in [(50, 66), (67, 83), (84, 100)]:
            candidates = sorted(
                (m for m in entries if low <= int(m.name.split(".")[-2]) <= high),
                key=lambda m: m.name,
            )
            random.Random(4410 + low).shuffle(candidates)
            count = 0
            for member in candidates:
                g = nx.Graph(nx.read_graphml(archive.extractfile(member)))
                if nx.number_of_selfloops(g) or nx.is_planar(g):
                    continue
                yield member.name, g
                count += 1
                if count == 8:
                    break
            assert count == 8
    for n in (100, 250, 500):
        for typ, m in [("ER", 2), ("ER", 6), ("BA", 2), ("BA", 6)]:
            seed = n * 10 + m
            g = (
                nx.gnm_random_graph(n, n * m, seed=seed)
                if typ == "ER"
                else nx.barabasi_albert_graph(n, m, seed=seed)
            )
            yield f"stress/{typ}-{n}-{m}", nx.relabel_nodes(g, str)


def run(g, mode, seed):
    k.BlockOracle = Rebuild if mode == "rebuild" else ORACLE
    k.clear_cache()
    rng = random.Random(seed)
    starts = 0
    incumbent = frozenset()
    calls = {}

    def record(edges):
        nonlocal incumbent
        if len(edges) > len(incumbent) and time.monotonic() <= cap:
            incumbent = edges

    def observe(_, phase, edges):
        record(edges)

    start = time.monotonic()
    cap = start + CAP
    end = cap - 0.012
    if mode in REFS:
        forest = nx.minimum_spanning_tree(g)
        record(k.es(forest))
        labels = sorted(g)
        while time.monotonic() < end and len(incumbent) < g.size():
            starts += 1
            if mode == "ms_greedy":
                h = forest.copy()
                order = sorted(k.es(g) - k.es(h))
                rng.shuffle(order)
                for edge in order:
                    if time.monotonic() >= end:
                        break
                    h.add_edge(*edge)
                    if nx.is_planar(h):
                        if h.size() > len(incumbent):
                            record(k.es(h))
                    else:
                        h.remove_edge(*edge)
            else:
                perm = labels.copy()
                if starts > 1:
                    rng.shuffle(perm)
                mapping = dict(zip(labels, perm, strict=True))
                back = {v: u for u, v in mapping.items()}
                graph = nx.relabel_nodes(g, mapping)
                if mode == "ms_ldt":
                    h, _ = ldt(graph, end, 100)
                else:
                    h, _ = delta(graph, end, 100, seed=rng.randrange(2**32))
                record(frozenset(tuple(sorted((back[a], back[b]))) for a, b in h.edges))
    else:
        disabled = (
            OPS
            if mode == "portfolio"
            else [mode[4:]]
            if mode.startswith("off_")
            else []
        )
        h, meta = k.optimize(
            g,
            end,
            100,
            seed=seed,
            reuse=False,
            disabled=disabled,
            incumbent_observer=observe,
        )
        record(k.es(h))
        calls = {a: b["calls"] for a, b in meta["operators"].items()}
    t = time.monotonic() - start
    return {
        "mode": mode,
        "seed": seed,
        "seconds": t,
        "starts": starts,
        "operators": calls,
        "edges": sorted(incumbent),
    }


def main(path, out, worker, workers):
    if hasattr(os, "sched_setaffinity"):
        cpus = sorted(os.sched_getaffinity(0))
        os.sched_setaffinity(0, {cpus[worker % len(cpus)]})
    out.mkdir(exist_ok=True)
    dataset = list(graphs(path))
    if worker == 0:
        (out / "graphs.json").write_text(
            json.dumps({n: [list(g), sorted(k.es(g))] for n, g in dataset})
        )
    cells = list(itertools.product(dataset, [17, 53]))
    random.Random(4400).shuffle(cells)
    with (out / f"part{worker}.jsonl").open("x") as f:
        for i, ((name, g), seed) in enumerate(cells):
            if i % workers != worker:
                continue
            modes = MODES.copy()
            random.Random(i + 44).shuffle(modes)
            for mode in modes:
                row = run(g, mode, seed)
                row.update(graph=name, worker=worker)
                f.write(json.dumps(row, separators=(",", ":")) + "\n")
                f.flush()


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
