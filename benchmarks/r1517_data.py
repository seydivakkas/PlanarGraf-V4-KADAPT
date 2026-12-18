"""New topology-only inputs. rdatasets 0.2.10. No solver imported."""

import networkx as nx, rdatasets as rd, numpy as np, json
from pathlib import Path

data = {}


def save(name, g):
    g.remove_edges_from(list(nx.selfloop_edges(g)))
    h = nx.convert_node_labels_to_integers(g)
    print(name, len(h), h.size())
    data["new/" + name] = [len(h), list(h.edges)]


for pkg, name, a, b, limit in [
    ("datasets", "mtcars", "hp", "mpg", None),
    ("datasets", "airquality", "Wind", "Temp", None),
    ("MASS", "survey", "Pulse", "Height", None),
    ("MASS", "Melanoma", "age", "year", None),
    ("ggplot2", "mpg", "manufacturer", "trans", None),
    ("ggplot2", "economics", "psavert", "uempmed", None),
    ("datasets", "faithful", "eruptions", "waiting", None),
    ("datasets", "iris", "Sepal.Length", "Sepal.Width", None),
    ("MASS", "birthwt", "age", "lwt", None),
    ("MASS", "Aids2", "age", "diag", 1400),
]:
    d = rd.data(pkg, name).iloc[:limit].dropna(subset=[a, b])
    g = nx.Graph()
    g.add_edges_from(((0, x), (1, y)) for x, y in zip(d[a], d[b]))
    save(name, g)
for pkg, name, a, b, limit, k in [
    ("MASS", "Boston", "rm", "medv", 506, 4),
    ("datasets", "rock", "area", "peri", 48, 5),
    ("datasets", "swiss", "Education", "Agriculture", 47, 4),
    ("MASS", "crabs", "FL", "RW", 200, 5),
    ("ggplot2", "midwest", "area", "poptotal", 437, 4),
    ("datasets", "attenu", "mag", "dist", 182, 3),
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
Path("benchmarks/r1517.json").write_text(json.dumps(data, separators=(",", ":")))
