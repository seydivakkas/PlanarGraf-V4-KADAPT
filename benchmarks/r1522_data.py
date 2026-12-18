"""New topology-only inputs. rdatasets 0.2.10. No solver imported."""

import networkx as nx, rdatasets as rd, numpy as np, json
from pathlib import Path

data = {}


def save(name, g):
    g.remove_edges_from(list(nx.selfloop_edges(g)))
    h = nx.convert_node_labels_to_integers(g)
    print(name, len(h), h.size())
    data["test22/" + name] = [len(h), list(h.edges)]


for pkg, name, a, b, limit in [
    ("openintro", "resume", "job_ad_id", "years_experience", 3200),
    ("openintro", "acs12", "age", "income", None),
    ("openintro", "census", "state_fips_code", "age", 400),
    ("MASS", "genotype", "Litter", "Mother", None),
]:
    d = rd.data(pkg, name).iloc[:limit].dropna(subset=[a, b])
    g = nx.Graph()
    g.add_edges_from(((0, x), (1, y)) for x, y in zip(d[a], d[b]))
    save(name, g)
for pkg, name, a, b, limit, k in [
    ("openintro", "yrbss", "height", "weight", 1200, 3),
    ("openintro", "reddit_finance", "2020_gross_inc", "2020_housing_exp", 1000, 3),
    ("openintro", "email", "num_char", "line_breaks", 850, 3),
    ("openintro", "mlbbat10", "at_bat", "hit", 700, 3),
    (
        "openintro",
        "pm25_2011_durham",
        "daily_mean_pm2_5_concentration",
        "daily_aqi_value",
        420,
        4,
    ),
    ("MASS", "beav1", "time", "temp", 114, 4),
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
Path("benchmarks/r1522.json").write_text(json.dumps(data, separators=(",", ":")))
