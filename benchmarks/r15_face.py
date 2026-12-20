"""Run with the archived R15.03 JSONL as first argument."""

import json
import sys
from pathlib import Path
from time import monotonic_ns

import networkx as nx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmarks.r15_core import digest, graphs
from kadapt_v3_face import edges, refine, solve_face


def run(path, out):
    data = {n: g for f, n, g in graphs()}
    for line in path.open():
        r = json.loads(line)
        g = data[r["name"]]
        if digest(g) != r["sha"]:
            raise ValueError("Source mismatch")
        for mode in ("live", "replay"):
            if mode == "live":
                t = monotonic_ns()
                h, trace, stats = solve_face(g, r["ms"] * 10**6, seed=r["seed"])
                elapsed = monotonic_ns() - t
                base = [s.edges for s in trace if s.phase != "face"][-1]
                trace = [s for s in trace if s.phase == "face"]
            else:
                start = nx.Graph()
                start.add_nodes_from(g)
                start.add_edges_from(r["runs"]["block_adaptive"]["edges"])
                base = edges(start)
                t = monotonic_ns()
                h, trace, stats = refine(g, start, t, t + 100_000_000)
                elapsed = monotonic_ns() - t
            prev = base
            moves = []
            for s in trace:
                if (
                    len(prev - s.edges) != 1
                    or len(s.edges - prev) != 2
                    or not s.edges <= edges(g)
                ):
                    raise ValueError("Bad swap")
                moves.append({"ns": s.ns, "edges": sorted(s.edges)})
                prev = s.edges
            if (
                edges(h) != prev
                or len(moves) != stats["accepted"]
                or stats["calls"] > 32
            ):
                raise ValueError("Invalid result")
            print(
                json.dumps(
                    dict(
                        mode=mode,
                        name=r["name"],
                        seed=r["seed"],
                        ms=r["ms"],
                        base=sorted(base),
                        moves=moves,
                        elapsed=elapsed,
                        **stats,
                    )
                ),
                file=out,
                flush=True,
            )


if __name__ == "__main__":
    with Path(sys.argv[2]).open("x") as out:
        run(Path(sys.argv[1]), out)
