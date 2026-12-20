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
from arastirma import delta
from src.planargraf import multistart_ldt
from src.planargraf.core import validation_reserve
from src.planargraf.native import native

CAP = 0.250
OPS = "hitting_set guided_delta multi_exchange batch exchange destroy_repair ldt local_ilp global_ilp".split()
REFS = ["ms_greedy", "ms_ldt", "ms_delta"]
MODES = REFS + ["full", "nx_ldt", "portfolio"] + ["off_" + op for op in OPS]


def graphs(path):
    if (
        hashlib.sha256(path.read_bytes()).hexdigest()
        != "94f0b300a347d4856b37e4650b6cdf6d2999d22159f5cc0d7aa9bedc42b16d89"
    ):
        raise ValueError("Unexpected Rome archive")
    excluded = json.loads(Path(__file__).with_name("m03_excluded.json").read_text())
    used = set(excluded.values())
    with tarfile.open(path) as archive:
        entries = [m for m in archive if m.name.endswith(".graphml")]
        for low, high in [(50, 66), (67, 83), (84, 100)]:
            candidates = sorted(
                (m for m in entries if low <= int(m.name.split(".")[-2]) <= high),
                key=lambda m: m.name,
            )
            random.Random(204412 + low).shuffle(candidates)
            count = 0
            for member in candidates:
                g = nx.Graph(nx.read_graphml(archive.extractfile(member)))
                if nx.number_of_selfloops(g) or nx.is_planar(g):
                    continue
                key = hashlib.sha256(
                    json.dumps(sorted(sorted(e) for e in g.edges)).encode()
                ).hexdigest()
                if member.name in excluded or key in used:
                    continue
                used.add(key)
                yield member.name, g
                count += 1
                if count == 8:
                    break
            assert count == 8
    for n in (100, 250, 500):
        for typ, m in [("ER", 2), ("ER", 6), ("BA", 2), ("BA", 6)]:
            seed = 204412 + n * 10 + m
            g = (
                nx.gnm_random_graph(n, n * m, seed=seed)
                if typ == "ER"
                else nx.barabasi_albert_graph(n, m, seed=seed)
            )
            yield f"stress/{typ}-{n}-{m}", nx.relabel_nodes(g, str)


def run(g, mode, seed, scaled=False):
    k.clear_cache()
    rng = random.Random(seed)
    starts = 0
    calls = {}
    start = time.monotonic()
    cap = start + CAP
    reserve = validation_reserve(len(g)) if scaled else 0.012
    end = cap - reserve
    if mode in ("ms_ldt", "nx_ldt"):
        h, meta = multistart_ldt(
            g,
            cap,
            seed=seed,
            reserve=reserve,
            planarity_check=native if mode == "ms_ldt" else None,
        )
        starts = meta["iterations"]
    elif mode in ("ms_greedy", "ms_delta"):
        forest = nx.minimum_spanning_tree(g)
        h = forest
        labels = sorted(g)
        while time.monotonic() < end and h.size() < g.size():
            starts += 1
            if mode == "ms_greedy":
                candidate = forest.copy()
                order = sorted(k.es(g) - k.es(forest))
                rng.shuffle(order)
                for edge in order:
                    if time.monotonic() >= end:
                        break
                    candidate.add_edge(*edge)
                    if not native(candidate)[0]:
                        candidate.remove_edge(*edge)
            else:
                perm = labels.copy()
                if starts > 1:
                    rng.shuffle(perm)
                mapping = dict(zip(labels, perm, strict=True))
                back = {v: u for u, v in mapping.items()}
                graph = nx.relabel_nodes(g, mapping)
                trial, _ = delta(
                    graph, end, 100, seed=rng.randrange(2**32), planarity_check=native
                )
                candidate = nx.relabel_nodes(trial, back)
            if candidate.size() > h.size():
                h = candidate
        if not nx.is_planar(h):
            raise RuntimeError("Nonplanar reference")
    else:
        disabled = (
            OPS
            if mode == "portfolio"
            else [mode[4:]]
            if mode.startswith("off_")
            else []
        )
        h, meta = k.optimize(g, end, 100, seed=seed, reuse=False, disabled=disabled)
        calls = {a: b["calls"] for a, b in meta["operators"].items()}
    t = time.monotonic() - start
    if set(h) != set(g):
        raise RuntimeError("Missing vertex")
    return {
        "mode": mode,
        "seed": seed,
        "seconds": t,
        "starts": starts,
        "operators": calls,
        "edges": sorted(k.es(h)),
    }


def main(path, out, worker, workers, scaled=False):
    if hasattr(os, "sched_setaffinity"):
        cpus = sorted(os.sched_getaffinity(0))
        os.sched_setaffinity(0, {cpus[worker % len(cpus)]})
    if not 0 <= worker < workers:
        raise ValueError("Invalid worker")
    out.mkdir(exist_ok=True)
    dataset = list(graphs(path))
    if worker == 0:
        with (out / "graphs.json").open("x") as f:
            json.dump({n: [list(g), sorted(k.es(g))] for n, g in dataset}, f)
    cells = list(itertools.product(dataset, [107, 109]))
    random.Random(4400).shuffle(cells)
    with (out / f"part{worker}.jsonl").open("x") as f:
        for i, ((name, g), seed) in enumerate(cells):
            if i % workers != worker:
                continue
            modes = MODES.copy()
            random.Random(i + 44).shuffle(modes)
            for mode in modes:
                row = run(g, mode, seed, scaled)
                row.update(graph=name, worker=worker)
                f.write(json.dumps(row, separators=(",", ":")) + "\n")
                f.flush()


if __name__ == "__main__":
    if len(sys.argv) != 6 or sys.argv[5] not in ("fixed", "scaled"):
        sys.exit("m03.py ARCHIVE OUT WORKER WORKERS fixed|scaled")
    main(
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        int(sys.argv[3]),
        int(sys.argv[4]),
        sys.argv[5] == "scaled",
    )
