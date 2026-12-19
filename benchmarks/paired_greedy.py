"""Cold-cache API comparisons, alternating order. One independent unit per graph."""

import csv
import json
import platform
import sys
from pathlib import Path
from time import perf_counter_ns

import networkx as nx
import numpy
import scipy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algoritma import geometrik_kontrol, ornek
from kadapt import clear_cache
from sunucu import solve


def run(out):
    graphs = [(n, ornek(n)) for n in ["K5", "K3,3", "K6", "K5 + K3,3"]]
    graphs.extend(
        (f"ER12-{s}", nx.relabel_nodes(nx.gnp_random_graph(12, 0.5, seed=s), str))
        for s in range(3)
    )
    print(
        platform.platform(),
        sys.version,
        nx.__version__,
        numpy.__version__,
        scipy.__version__,
    )
    with out.open("x", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["graph", "seed", "position", "mode", "kept", "elapsed_ns", "edges"])
        for j, seed in enumerate([42, 43, 44, 45, 46]):
            for i, (name, g) in enumerate(graphs):
                modes = ["greedy", "kadapt"]
                if (i + j) % 2:
                    modes.reverse()
                for pos, mode in enumerate(modes):
                    clear_cache()
                    body = {
                        "nodes": list(g),
                        "edges": list(g.edges),
                        "mode": mode,
                        "seed": seed,
                        "budget": 1,
                        "iterations": 20,
                        "reuse": False,
                        "optimize": False,
                    }
                    t = perf_counter_ns()
                    result = solve(body)
                    elapsed = perf_counter_ns() - t
                    edges = result["final_edges"]
                    h = nx.Graph()
                    h.add_nodes_from(g)
                    h.add_edges_from(edges)
                    if (
                        h.size() != len(edges)
                        or any(not g.has_edge(*e) for e in edges)
                        or not nx.is_planar(h)
                        or geometrik_kontrol(h, result["positions"])
                    ):
                        raise RuntimeError((name, seed, mode))
                    w.writerow(
                        [
                            name,
                            seed,
                            pos,
                            mode,
                            len(edges),
                            elapsed,
                            json.dumps(edges, separators=(",", ":")),
                        ]
                    )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
