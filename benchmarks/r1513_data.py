"""rdatasets 0.2.10, topology only, no names or ratings exported."""

import json, networkx as nx, rdatasets as rd
from pathlib import Path

data = {}


def save(name, pairs):
    g = nx.Graph()
    for a, b in pairs:
        g.add_edge(("a", a), ("b", b))
    g = nx.convert_node_labels_to_integers(g)
    print(name, len(g), g.size())
    data[name] = [len(g), list(g.edges)]


df = rd.data("lme4", "InstEval")
df = df[df.s.isin(sorted(df.s.unique())[:100])]
save("evaluation", zip(df.s, df.d))
df = rd.data("tidyr", "billboard")
save(
    "billboard",
    (
        (i, int(x))
        for i, row in enumerate(df[["wk1", "wk2", "wk3", "wk4", "wk5"]].values)
        for x in row
        if x == x
    ),
)
df = rd.data("ratdat", "surveys").dropna(subset=["species_id"])
df = df[df.year.between(1980, 1989)]
save("survey", (((r.year, r.month, r.day), r.species_id) for r in df.itertuples()))
Path("benchmarks/r1513.json").write_text(json.dumps(data, separators=(",", ":")))
