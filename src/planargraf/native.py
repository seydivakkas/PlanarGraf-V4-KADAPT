"""Boolean checks only. Embeddings and final validation stay in NetworkX."""

import rustworkx as rx


def edge_checker(vertices):
    ids = {v: i for i, v in enumerate(vertices)}

    def planar(edges):
        graph = rx.PyGraph(multigraph=False)
        graph.add_nodes_from(list(ids))
        graph.add_edges_from_no_data([(ids[a], ids[b]) for a, b in edges])
        return rx.is_planar(graph)

    return planar


def native(h):
    return edge_checker(h)(h.edges), None
