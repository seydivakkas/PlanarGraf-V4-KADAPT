"""New topology-only inputs. rdatasets 0.2.10. No solver imported."""

import networkx as nx, rdatasets as rd, numpy as np, json
from pathlib import Path

data = {}


def save(name, g):
    g.remove_edges_from(list(nx.selfloop_edges(g)))
    h = nx.convert_node_labels_to_integers(g)
    print(name, len(h), h.size())
    data["test21/" + name] = [len(h), list(h.edges)]


for pkg, name, a, b, limit in [
    ("openintro", "epa2021", "division", "city_mpg", 600),
    ("openintro", "ncbirths", "mage", "weeks", None),
    ("openintro", "satgpa", "sat_v", "sat_m", 500),
    ("openintro", "mariokart", "duration", "n_bids", None),
    ("openintro", "birds", "operator", "state", 700),
    ("openintro", "oscars", "age", "birth_mo", None),
    ("openintro", "mlb", "team", "position", None),
    ("openintro", "ucla_textbooks_f18", "subject", "course_numeric", None),
]:
    d = rd.data(pkg, name).iloc[:limit].dropna(subset=[a, b])
    g = nx.Graph()
    g.add_edges_from(((0, x), (1, y)) for x, y in zip(d[a], d[b]))
    save(name, g)
for pkg, name, a, b, limit, k in [
    ("openintro", "exam_grades", "exam1", "exam2", 233, 4),
    ("openintro", "gpa", "gpa", "studyweek", 55, 4),
    ("MASS", "anorexia", "Prewt", "Postwt", 72, 4),
    ("MASS", "whiteside", "Temp", "Gas", 56, 5),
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
Path("benchmarks/r1521.json").write_text(json.dumps(data, separators=(",", ":")))
