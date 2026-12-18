"""Fit one prototype per nonplanar historical graph. No R15.16 test inputs."""

from r1515 import data
import networkx as nx, json, statistics, math, hashlib
from pathlib import Path
from collections import defaultdict


def features(g):
    n, m = len(g), g.size()
    mean = 2 * m / n
    cv = math.sqrt(sum((d - mean) ** 2 for _, d in g.degree()) / n) / mean
    return [
        math.log(n),
        math.log(m),
        math.log1p(cv),
        sum(d <= 2 for _, d in g.degree()) / n,
        1.5 * int(nx.is_bipartite(g)),
    ]


if __name__ == "__main__":
    gs = data()
    values = defaultdict(list)
    for platform in ["linux15", "windows15"]:
        for n, s, r in map(json.loads, open(platform + "/raw.jsonl")):
            a = r["portfolio"]["stats"]["runs"]
            d = len(r["delta"]["final"])
            b = len(r["router"]["final"])
            row = {
                "delta_gain": max(0, d - b),
                "router_gain": max(0, b - d),
                "router_cost": r["router"]["ns"] / 1e6,
            }
            for k in ["delta", "dfs"]:
                if k in a and a[k]["complete"]:
                    row[k + "_cost"] = a[k]["ns"] / 1e6
                    if k == "dfs":
                        row["dfs_gain"] = max(0, a[k]["kept"] - max(b, d))
            values[n].append(row)
    model = []
    for n, g in sorted(gs.items()):
        if nx.is_planar(g):
            continue
        rows = values[n]
        assert len(rows) == 6
        stats = {}
        for k in sorted(set().union(*rows)):
            x = [r[k] for r in rows if k in r]
            stats[k] = round(
                (statistics.median(x) if k.endswith("cost") else statistics.mean(x)), 6
            )
        model.append([[round(x, 6) for x in features(g)], stats])
    path = Path("r1516_model.json")
    path.write_text(json.dumps(model, separators=(",", ":")))
    print(len(model), hashlib.sha256(path.read_bytes()).hexdigest())
