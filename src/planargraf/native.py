"""Boolean oracle only. A fresh Rust graph per call, with conversion timed."""

import rustworkx as rx


def native(h):
    ids = {v: i for i, v in enumerate(h)}
    graph = rx.PyGraph(multigraph=False)
    graph.add_nodes_from(list(h))
    graph.add_edges_from_no_data([(ids[a], ids[b]) for a, b in h.edges])
    return rx.is_planar(graph), None
