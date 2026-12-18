"""New topology-only inputs. rdatasets 0.2.10. No solver imported."""

import networkx as nx, rdatasets as rd, numpy as np, json
from pathlib import Path

data = {}


def save(name, g):
    g.remove_edges_from(list(nx.selfloop_edges(g)))
    h = nx.convert_node_labels_to_integers(g)
    print(name, len(h), h.size())
    data["test18/" + name] = [len(h), list(h.edges)]


for pkg, name, a, b, limit in [
    ("MASS", "nlschools", "class", "lang", None),
    ("MASS", "Sitka", "tree", "Time", None),
    ("MASS", "epil", "age", "y", None),
    ("MASS", "OME", "ID", "Loud", None),
    ("MASS", "cats", "Bwt", "Hwt", None),
    ("MASS", "painters", "Drawing", "Colour", None),
    ("datasets", "ChickWeight", "Time", "weight", None),
    ("datasets", "infert", "age", "parity", None),
    ("datasets", "morley", "Run", "Speed", None),
    ("MASS", "coop", "Lab", "Spc", None),
]:
    d = rd.data(pkg, name).iloc[:limit].dropna(subset=[a, b])
    g = nx.Graph()
    g.add_edges_from(((0, x), (1, y)) for x, y in zip(d[a], d[b]))
    save(name, g)
for pkg, name, a, b, limit, k in [
    ("MASS", "fgl", "RI", "Na", 214, 5),
    ("MASS", "gilgais", "pH00", "e30", 365, 5),
    ("MASS", "Pima.te", "glu", "bmi", 332, 5),
    ("datasets", "Theoph", "Time", "conc", 132, 4),
    ("datasets", "DNase", "conc", "density", 176, 3),
    ("MASS", "hills", "dist", "climb", 35, 5),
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
Path("benchmarks/r1518.json").write_text(json.dumps(data, separators=(",", ":")))
