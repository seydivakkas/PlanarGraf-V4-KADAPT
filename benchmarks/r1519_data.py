"""New topology-only inputs. rdatasets 0.2.10. No solver imported."""

import networkx as nx, rdatasets as rd, numpy as np, json
from pathlib import Path

data = {}


def save(name, g):
    g.remove_edges_from(list(nx.selfloop_edges(g)))
    h = nx.convert_node_labels_to_integers(g)
    print(name, len(h), h.size())
    data["test19/" + name] = [len(h), list(h.edges)]


for pkg, name, a, b, limit in [
    ("openintro", "nycflights", "tailnum", "dest", 1500),
    ("openintro", "loans_full_schema", "state", "emp_length", 2000),
    ("MASS", "bacteria", "ID", "week", None),
    ("MASS", "VA", "age", "Karn", None),
    ("MASS", "cabbages", "HeadWt", "VitC", None),
    ("MASS", "quine", "Age", "Days", None),
    ("MASS", "muscle", "Strip", "Conc", None),
    ("datasets", "co2", "Plant", "conc", None),
    ("datasets", "OrchardSprays", "rowpos", "colpos", None),
    ("MASS", "snails", "Temp", "Deaths", None),
]:
    d = rd.data(pkg, name).iloc[:limit].dropna(subset=[a, b])
    g = nx.Graph()
    g.add_edges_from(((0, x), (1, y)) for x, y in zip(d[a], d[b]))
    save(name, g)
for pkg, name, a, b, limit, k in [
    ("MASS", "GAGurine", "Age", "GAG", 314, 5),
    ("MASS", "Traffic", "day", "y", 184, 4),
    ("MASS", "mcycle", "times", "accel", 133, 4),
    ("MASS", "UScrime", "Ed", "M", 47, 5),
    ("MASS", "biopsy", "V1", "V2", 500, 3),
    ("openintro", "babies", "bwt", "gestation", 980, 3),
]:
    x = rd.data(pkg, name).iloc[:limit][[a, b]].dropna().to_numpy(float)
    x = (x - x.mean(0)) / x.std(0)
    g = nx.Graph()
    for i, v in enumerate(x):
        peers = [
            int(j) for j in np.argsort(((x - v) ** 2).sum(1), kind="stable") if i != j
        ]
        g.add_edges_from((i, j) for j in peers[:k])
    save(name, g)
Path("benchmarks/r1519.json").write_text(json.dumps(data, separators=(",", ":")))
