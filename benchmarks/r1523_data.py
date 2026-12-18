"""New topology-only inputs. rdatasets 0.2.10. No solver imported."""

import networkx as nx, rdatasets as rd, numpy as np, json
from pathlib import Path

data = {}


def save(name, g):
    g.remove_edges_from(list(nx.selfloop_edges(g)))
    h = nx.convert_node_labels_to_integers(g)
    print(name, len(h), h.size())
    data["test23/" + name] = [len(h), list(h.edges)]


for pkg, name, a, b, limit in [
    ("AER", "CPS1988", "wage", "experience", 3200),
    ("AER", "CollegeDistance", "score", "unemp", 2000),
    ("carData", "SLID", "wages", "age", 4200),
    ("carData", "Chile", "population", "age", None),
    ("carData", "Davis", "weight", "height", None),
    ("carData", "Salaries", "yrs.since.phd", "yrs.service", None),
    ("survival", "flchain", "age", "kappa", 1600),
    ("survival", "colon", "nodes", "age", None),
    ("survival", "veteran", "age", "karno", None),
    ("MASS", "Pima.tr", "glu", "bp", None),
]:
    d = rd.data(pkg, name).iloc[:limit].dropna(subset=[a, b])
    g = nx.Graph()
    g.add_edges_from(((0, x), (1, y)) for x, y in zip(d[a], d[b]))
    save(name, g)
for pkg, name, a, b, limit, k in [
    ("survival", "rotterdam", "age", "pgr", 900, 3),
    ("carData", "Mroz", "lwg", "inc", 753, 3),
    ("carData", "Wells", "arsenic", "distance", 1100, 3),
    ("carData", "Prestige", "education", "income", 102, 4),
    ("carData", "UN98", "tfr", "lifeFemale", 207, 4),
    ("carData", "Highway1", "rate", "len", 39, 5),
    ("survival", "pbc", "age", "time", 418, 4),
    ("survival", "heart", "start", "stop", 172, 4),
    ("survival", "mgus2", "age", "hgb", 1000, 3),
    ("MASS", "beav2", "time", "temp", 100, 3),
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
Path("benchmarks/r1523.json").write_text(json.dumps(data, separators=(",", ":")))
