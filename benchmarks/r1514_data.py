"""rdatasets 0.2.10. Export only anonymized two-mode topologies."""

from pathlib import Path
import json
import networkx as nx
import rdatasets as rd

data = {}


def add(name, pairs):
    g = nx.Graph()
    for a, b in pairs:
        g.add_edge((0, a), (1, b))
    h = nx.convert_node_labels_to_integers(g)
    print(name, len(h), h.size())
    data["new/" + name] = [len(h), list(h.edges)]


d = rd.data("tidyr", "fish_encounters")
add("fish", zip(d.fish, d.station))
d = rd.data("modeldata", "tate_text").dropna(subset=["artist", "medium"])
add("tate", zip(d.artist, d.medium))
d = rd.data("modeldata", "stackoverflow").iloc[:700]
add(
    "roles",
    ((i, k) for i, row in d.iloc[:, 9:].iterrows() for k, v in row.items() if v == 1),
)
d = rd.data("lme4", "VerbAgg")
d = d[d.resp == "yes"]
add("responses", zip(d.id, d["item"]))
d = rd.data("openintro", "ames")
add("housing", zip(d.Neighborhood, d["Year.Built"]))
d = rd.data("mlmRev", "star")
d = d[d.id.isin(sorted(d.id.unique())[:800])]
add("school", zip(d.id, d.sch))
d = rd.data("openintro", "loans_full_schema").dropna(subset=["emp_title"])
d = d[d.emp_title.isin(d.emp_title.value_counts().head(250).index)]
add("jobs", zip(d.emp_title, d.state))
Path("benchmarks/r1514.json").write_text(json.dumps(data, separators=(",", ":")))
