"""Verify packaged-core outputs against the same inputs and summarize by graph."""

import json
import sys
from pathlib import Path
from statistics import mean

import networkx as nx
from scipy.stats import binomtest


def audit(folder):
    if not __debug__:
        raise RuntimeError("Assertions required")
    graphs = json.loads((folder / "graphs.json").read_text())
    results = {}
    for row in map(json.loads, (folder / "probe.jsonl").open()):
        name = row["graph"]
        key = (name, row["seed"], row["native"])
        assert key not in results
        nodes, edges = graphs[name]
        g = nx.Graph()
        g.add_nodes_from(nodes)
        g.add_edges_from(edges)
        h = nx.Graph()
        h.add_nodes_from(nodes)
        h.add_edges_from(row["edges"])
        assert nx.is_planar(h) and h.size() == len(row["edges"])
        assert all(g.has_edge(*e) for e in h.edges)
        assert nx.number_connected_components(g) == nx.number_connected_components(h)
        results[key] = row
    assert len(results) == 144 and len(graphs) == 36
    for family in ["rome", "stress"]:
        names = [n for n in graphs if n.startswith(family + "/")]
        for native in [False, True]:
            cases = [results[n, i, native] for n in names for i in (71, 72)]
            print(
                family,
                native,
                len(cases),
                sum(len(r["edges"]) for r in cases),
                sum(r["starts"] for r in cases),
                sum(r["ms"] > 250 for r in cases),
            )
        d = [
            mean(
                len(results[n, i, True]["edges"]) - len(results[n, i, False]["edges"])
                for i in (71, 72)
            )
            for n in names
        ]
        w = sum(x > 0 for x in d)
        losses = sum(x < 0 for x in d)
        print(
            "native W/T/L",
            w,
            len(d) - w - losses,
            losses,
            "p raw",
            binomtest(w, w + losses).pvalue if w + losses else 1,
        )


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
