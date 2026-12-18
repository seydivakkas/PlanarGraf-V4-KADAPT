"""Frozen external cohort. rdatasets 0.2.10. Only topology leaves this script."""

from pathlib import Path
import networkx as nx, rdatasets as rd, json

data = {}


def add(key, links):
    g = nx.Graph()
    for u, v in links:
        g.add_edge((0, u), (1, v))
    g = nx.convert_node_labels_to_integers(g)
    data["test/" + key] = [len(g), list(g.edges)]
    print(key, len(g), g.size())


for key, x, y, limit in [
    ("birds", "opid", "state", 10000),
    ("seattlepets", "primary_breed", "zip_code", 4000),
    ("nba_players_19", "team", "number", None),
    ("epa2021", "division", "engine_displacement", None),
    ("evals", "prof_id", "cls_students", None),
    ("mlb_players_18", "name", "team", None),
    ("fastfood", "restaurant", "calories", None),
    ("oscars", "birth_pl", "oscar_yr", None),
    ("nyc_marathon", "country", "year", None),
    ("ucla_textbooks_f18", "subject_abbr", "textbook_isbn", None),
]:
    d = rd.data("openintro", key).iloc[:limit].dropna(subset=[x, y])
    add(key, zip(d[x], d[y]))
d = rd.data("ISLR", "Caravan").iloc[:800]
add(
    "insurance",
    (
        (i, c)
        for i, r in d.loc[:, "AWAPART":"ABYSTAND"].iterrows()
        for c, v in r.items()
        if v > 0
    ),
)
d = rd.data("ggplot2", "mpg")
add("mpg", zip(d.model, d.trans))
Path("benchmarks/r1515.json").write_text(json.dumps(data, separators=(",", ":")))
