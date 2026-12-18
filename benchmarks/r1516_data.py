"""New topology-only inputs. rdatasets 0.2.10. No solver imported."""

import networkx as nx, rdatasets as rd, numpy as np, json
from pathlib import Path

data = {}


def save(name, g):
    g.remove_edges_from(list(nx.selfloop_edges(g)))
    h = nx.convert_node_labels_to_integers(g)
    print(name, len(h), h.size())
    data["external/" + name] = [len(h), list(h.edges)]


for pkg, name, a, b, limit in [
    ("stevedata", "states_war", "ccode", "micnum", None),
    ("stevedata", "steves_clothes", "brand", "color", None),
    ("modeldata", "hotel_rates", "country", "agent", None),
    ("modeldata", "hpc_data", "protocol", "compounds", 1800),
    ("MASS", "Cars93", "Manufacturer", "Type", None),
    ("MASS", "cpus", "syct", "cach", None),
    ("ggplot2", "txhousing", "city", "sales", 1200),
    ("ggplot2", "diamonds", "carat", "depth", 3500),
    ("openintro", "earthquakes", "area", "year", None),
    ("openintro", "london_murders", "borough", "year", None),
    ("openintro", "births14", "mage", "weeks", None),
    ("plm", "Cigar", "state", "price", None),
]:
    d = rd.data(pkg, name).iloc[:limit].dropna(subset=[a, b])
    g = nx.Graph()
    g.add_edges_from(((0, x), (1, y)) for x, y in zip(d[a], d[b]))
    save(name, g)
for pkg, name, a, b, limit, k in [
    ("datasets", "quakes", "lat", "long", 300, 4),
    ("modeldata", "Sacramento", "latitude", "longitude", 350, 3),
    ("openintro", "fcid", "height", "num_of_adults", 100, 5),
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
d = rd.data("dplyr", "storms")
g = nx.Graph()
for _, group in d[d.year >= 2016].groupby(["year", "name"]):
    seq = list(zip(group.lat.round(), group.long.round()))
    g.add_edges_from(zip(seq, seq[1:]))
save("storms", g)
Path("benchmarks/r1516.json").write_text(json.dumps(data, separators=(",", ":")))
