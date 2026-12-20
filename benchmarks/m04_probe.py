"""Paired, end-to-end LDT+ probe, including conversion and final NetworkX check."""

import json
import random
import sys
import time
from pathlib import Path

import networkx as nx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.planargraf import multistart_ldt
from src.planargraf.native import native


def probe(folder):
    data = json.loads((folder / "graphs.json").read_text())
    rng = random.Random(404)
    with (folder / "probe.jsonl").open("x") as f:
        for n, (nodes, edges) in data.items():
            g = nx.Graph()
            g.add_nodes_from(nodes)
            g.add_edges_from(edges)
            for seed in [71, 72]:
                order = [native, None]
                rng.shuffle(order)
                for check in order:
                    start = time.monotonic()
                    h, report = multistart_ldt(
                        g, start + 0.25, seed=seed, planarity_check=check
                    )
                    elapsed = time.monotonic() - start
                    assert (
                        nx.is_planar(h)
                        and set(g) == set(h)
                        and all(g.has_edge(*e) for e in h.edges)
                    )
                    assert nx.number_connected_components(
                        h
                    ) == nx.number_connected_components(g)
                    f.write(
                        json.dumps(
                            {
                                "graph": n,
                                "seed": seed,
                                "native": bool(check),
                                "ms": elapsed * 1000,
                                "starts": report["iterations"],
                                "edges": sorted(h.edges),
                            }
                        )
                        + "\n"
                    )
                    f.flush()


if __name__ == "__main__":
    probe(Path(sys.argv[1]))
