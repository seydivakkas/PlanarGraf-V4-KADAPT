"""New topology-only inputs. rdatasets 0.2.10. No solver imported."""

import networkx as nx, rdatasets as rd, numpy as np, json
from pathlib import Path

data = {}


def save(name, g):
    g.remove_edges_from(list(nx.selfloop_edges(g)))
    h = nx.convert_node_labels_to_integers(g)
    print(name, len(h), h.size())
    data["test20/" + name] = [len(h), list(h.edges)]


for pkg, name, a, b, limit in [
    ("openintro", "seattlepets", "primary_breed", "zip_code", 1700),
    ("openintro", "smoking", "age", "region", None),
    ("openintro", "nba_players_19", "team", "number", None),
    ("openintro", "mlb_players_18", "team", "position", None),
    ("openintro", "hsb2", "read", "write", None),
    ("openintro", "evals", "age", "score", None),
    ("openintro", "fastfood", "restaurant", "total_fat", None),
    ("openintro", "tips", "n_peop", "tip", None),
    ("openintro", "nyc_marathon", "country", "division", None),
    ("openintro", "starbucks", "calories", "fat", None),
]:
    d = rd.data(pkg, name).iloc[:limit].dropna(subset=[a, b])
    g = nx.Graph()
    g.add_edges_from(((0, x), (1, y)) for x, y in zip(d[a], d[b]))
    save(name, g)
for pkg, name, a, b, limit, k in [
    ("openintro", "bdims", "bia_di", "bii_di", 507, 4),
    ("openintro", "possum", "head_l", "skull_w", 104, 5),
    ("openintro", "duke_forest", "price", "area", 98, 4),
    ("openintro", "ames", "area", "price", 1000, 3),
    ("MASS", "Rubber", "loss", "hard", 30, 5),
    ("MASS", "UScereal", "calories", "sodium", 65, 4),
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
Path("benchmarks/r1520.json").write_text(json.dumps(data, separators=(",", ":")))
