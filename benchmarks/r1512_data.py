"""Rebuild topology-only inputs using libpysal 4.15.1, pyshp and rdatasets 0.2.10."""

import json, itertools
from pathlib import Path
from importlib.util import find_spec
from collections import defaultdict
import networkx as nx, shapefile, rdatasets as rd

data = {}


def save(key, g):
    g.remove_edges_from(list(nx.selfloop_edges(g)))
    g = nx.convert_node_labels_to_integers(g)
    data["large/" + key] = [len(g), list(g.edges)]
    print(key, len(g), g.size())


root = Path(find_spec("libpysal").origin).parent
for key in ["tokyomet262", "streets"]:
    r = shapefile.Reader(str(next(root.rglob(key + ".shp"))))
    g = nx.Graph()
    points = defaultdict(set)
    for i, shape in enumerate(r.shapes()):
        if key == "tokyomet262":
            g.add_node(i)
            for p in shape.points:
                points[tuple(p)].add(i)
        else:
            for a, b in zip(shape.parts, list(shape.parts[1:]) + [len(shape.points)]):
                nx.add_path(g, list(map(tuple, shape.points[a:b])))
    for ids in points.values():
        g.add_edges_from(itertools.combinations(sorted(ids), 2))
    save(key, g)
df = rd.data("nycflights13", "flights").dropna(subset=["arr_time", "tailnum"])
df = df[(df.month == 1) & (df.day <= 3)]
g = nx.Graph()
g.add_edges_from(zip(df.tailnum, df.dest))
save("aircraft", g)
df = rd.data("plyr", "baseball")
df = df[df.year.between(1980, 1989)]
g = nx.Graph()
g.add_edges_from(zip(df.id, df.team))
save("roster", g)
Path("benchmarks/r1512.json").write_text(json.dumps(data, separators=(",", ":")))
