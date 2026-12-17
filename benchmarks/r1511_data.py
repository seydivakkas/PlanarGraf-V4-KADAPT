"""Optional regeneration with libpysal 4.15.1 data files, rdatasets 0.2.10 and scikit-network 0.33.5."""

from pathlib import Path
import json, networkx as nx, rdatasets as rd
from importlib.util import find_spec
from sknetwork import data

graphs = {}


def add(name, g):
    g.remove_edges_from(list(nx.selfloop_edges(g)))
    graphs[name] = [list(map(str, g)), [[str(u), str(v)] for u, v in g.edges]]


for f in [
    nx.karate_club_graph,
    nx.davis_southern_women_graph,
    nx.florentine_families_graph,
]:
    add("legacy/" + f.__name__, f())
for f in [data.painters, data.art_philo_science, data.movie_actor]:
    a = f()
    off = a.shape[0] if f == data.movie_actor else 0
    g = nx.Graph()
    g.add_nodes_from(range(off + a.shape[1]))
    g.add_edges_from((int(i), int(j) + off) for i, j in zip(*a.nonzero()))
    add("legacy/" + f.__name__, g)
for path in sorted(Path(find_spec("libpysal").origin).parent.rglob("*.gal")):
    if path.stem not in [
        "states48",
        "mexico",
        "columbus",
        "stl",
        "sids2",
        "virginia_queen",
        "10740_queen",
        "baltim_q",
    ]:
        continue
    lines = iter(path.read_text().splitlines())
    n = int(next(lines).split()[-1 if path.stem not in ("baltim_q", "sids2") else 1])
    g = nx.Graph()
    for _ in range(n):
        u, k = next(lines).split()
        g.add_node(u)
        adj = next(lines).split()
        assert len(adj) == int(k)
        g.add_edges_from((u, v) for v in adj)
    assert len(g) == n
    add("geo/" + path.stem, g)
df = rd.data("nycflights13", "flights").dropna(subset=["arr_time"])
for field in ["origin", "carrier"]:
    g = nx.Graph()
    g.add_edges_from(("src_" + u, v) for u, v in zip(df[field], df.dest))
    add("flight/" + field, g)
df = rd.data("plyr", "baseball").sort_values(["id", "year", "stint"])
df["prev"] = df.groupby("id").team.shift()
for year in range(1880, 2000, 10):
    part = df[df.year.between(year, year + 9)]
    g = nx.Graph()
    g.add_nodes_from(part.team)
    g.add_edges_from(zip(part.prev.dropna(), part.loc[part.prev.notna(), "team"]))
    add("sport/" + str(year), g)
assert len(graphs) == 28
Path("benchmarks/r1511.json").write_text(json.dumps(graphs, separators=(",", ":")))
