"""Read edge evidence directly. No solver imports."""

import hashlib
import json
import sys
from itertools import product
from pathlib import Path
from statistics import mean, median

import networkx as nx
from scipy.stats import binomtest

operators = "hitting_set guided_delta multi_exchange batch exchange destroy_repair ldt local_ilp global_ilp".split()
refs = ["ms_greedy", "ms_ldt", "ms_delta"] + ["off_" + op for op in operators]
modes = refs + ["full", "nx_ldt", "portfolio"]


def audit(root):
    if not __debug__:
        raise RuntimeError("Assertions required")
    data = json.loads((root / "graphs.json").read_text())
    assert len(data) == 36 and sum(n.startswith("rome/") for n in data) == 24
    assert sum(n.startswith("stress/") for n in data) == 12
    excluded = json.loads(Path(__file__).with_name("m03_excluded.json").read_text())
    used = set(excluded.values())
    graphs = {}
    for n, (nodes, edges) in data.items():
        g = nx.Graph()
        g.add_nodes_from(nodes)
        g.add_edges_from(edges)
        assert (
            g.size() == len(edges)
            and len(g) == len(nodes)
            and not nx.number_of_selfloops(g)
        )
        if n.startswith("rome/"):
            key = hashlib.sha256(
                json.dumps(sorted(sorted(e) for e in edges)).encode()
            ).hexdigest()
            assert key not in used and n not in excluded and not nx.is_planar(g)
            used.add(key)
        graphs[n] = g
    rows = {}

    for part in sorted(root.glob("part*.jsonl")):
        for row in map(json.loads, part.open()):
            n, s, m = row["graph"], row["seed"], row["mode"]
            assert (n, s, m) not in rows and 0 < row["seconds"] < 100
            g = graphs[n]
            h = nx.Graph()
            h.add_nodes_from(g)
            h.add_edges_from(row["edges"])
            assert h.size() == len(row["edges"]) and all(
                g.has_edge(*e) for e in h.edges
            )
            assert nx.is_planar(h), (n, s, m)
            assert nx.number_connected_components(h) == nx.number_connected_components(
                g
            ), (n, s, m)
            row["score"] = len(row["edges"]) if row["seconds"] <= 0.250 else 0
            rows[n, s, m] = row
    assert set(rows) == set(product(data, [107, 109], modes))
    print("validated", len(rows), "component count changes", 0)
    for family in ["rome", "stress"]:
        names = [n for n in data if n.startswith(family + "/")]
        result = {}
        for mode in modes:
            picks = [rows[n, s, mode] for n in names for s in (107, 109)]
            totals = [len(row["edges"]) for row in picks]
            diffs = [
                mean(
                    rows[n, s, "full"]["score"] - rows[n, s, mode]["score"]
                    for s in (107, 109)
                )
                for n in names
            ]
            w = sum(x > 0 for x in diffs)
            losses = sum(x < 0 for x in diffs)
            result[mode] = {
                "kept": sum(totals),
                "on_time_kept": sum(row["score"] for row in picks),
                "median_ms": round(1000 * median(row["seconds"] for row in picks), 3),
                "late": sum(row["seconds"] > 0.25 for row in picks),
                "full_wtl": [w, len(names) - w - losses, losses],
                "full_gain": mean(diffs),
                "p": binomtest(w, w + losses, alternative="greater").pvalue
                if w + losses
                else 1,
            }
        adj = 0
        for i, m in enumerate(sorted(refs, key=lambda m: result[m]["p"])):
            adj = max(adj, min(1, result[m]["p"] * (len(refs) - i)))
            result[m]["holm"] = adj
        counts = {
            op: sum(
                rows[n, s, "full"]["operators"].get(op, 0)
                for n in names
                for s in [107, 109]
            )
            for op in operators
        }
        passed = [
            op
            for op in operators
            if all(
                result[m]["holm"] < 0.05 and result[m]["full_gain"] > 0
                for m in [*refs[:3], "off_" + op]
            )
        ]
        # Separate two-sided family for the packaged quick path.
        quick = {}
        for m in ("ms_greedy", "ms_delta", "full", "nx_ldt"):
            ds = [
                mean(
                    rows[n, s, "ms_ldt"]["score"] - rows[n, s, m]["score"]
                    for s in (107, 109)
                )
                for n in names
            ]
            w = sum(d > 0 for d in ds)
            loss = sum(d < 0 for d in ds)
            quick[m] = {
                "wtl": [w, len(ds) - w - loss, loss],
                "p": binomtest(w, w + loss).pvalue if w + loss else 1,
                "gain": mean(ds),
            }
        adj = 0
        for i, m in enumerate(sorted(quick, key=lambda m: quick[m]["p"])):
            adj = max(adj, min(1, quick[m]["p"] * (len(quick) - i)))
            quick[m]["holm"] = adj
        print(family, counts, passed, quick)
        for m, r in result.items():
            print(
                m,
                r["kept"],
                r["on_time_kept"],
                r["median_ms"],
                r["late"],
                r["full_wtl"],
                round(r.get("holm", 1), 4),
            )
        (root / (family + ".json")).write_text(
            json.dumps(
                {"metrics": result, "calls": counts, "passed": passed, "quick": quick},
                indent=2,
            )
        )


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
