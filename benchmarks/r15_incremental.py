import json, sys, random
from pathlib import Path
from time import monotonic_ns
import networkx as nx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmarks.r15_core import graphs
from kadapt_v3_incremental import refine_incremental, solve_incremental, edges
from kadapt_v3_face import refine, solve_face


def run(files, out):
    data = {n: g for f, n, g in graphs()}
    rng = random.Random(1505)
    for i, path in enumerate(files):
        for line in open(path):
            r = json.loads(line)
            if r["mode"] != "replay":
                continue
            g = data[r["name"]]
            h = nx.Graph()
            h.add_nodes_from(g)
            h.add_edges_from(r["base"])
            row = {k: r[k] for k in ("name", "ms", "seed", "base")}
            row["repeat"] = i
            for mode in rng.sample(
                ["old", "full", "inc", "live04", "live05", "reserve"], 6
            ):
                start = monotonic_ns()
                if mode.startswith("live") or mode == "reserve":
                    fn = solve_face if mode == "live04" else solve_incremental
                    result, t, s = fn(
                        g,
                        r["ms"] * 10**6,
                        seed=r["seed"],
                        **(
                            {}
                            if mode == "live04"
                            else dict(reserve=0.2 if mode == "reserve" else 0)
                        )
                    )
                else:
                    fn = refine if mode == "old" else refine_incremental
                    result, t, s = fn(
                        g,
                        h,
                        start,
                        start + 10**10,
                        **({} if mode == "old" else dict(full=mode == "full"))
                    )
                elapsed = monotonic_ns() - start
                base = [x.edges for x in t if x.phase not in ("face", "incremental")]
                moves = [
                    sorted(x.edges) for x in t if x.phase in ("face", "incremental")
                ]
                if sorted(edges(result)) != (
                    moves[-1] if moves else sorted(base[-1] if base else edges(h))
                ):
                    raise ValueError(mode)
                row[mode] = dict(
                    ns=elapsed,
                    stats=s,
                    initial=sorted(base[-1]) if base else r["base"],
                    moves=moves,
                )
            if row["full"]["moves"] != row["inc"]["moves"]:
                raise ValueError("trajectory")
            print(json.dumps(row), file=out, flush=True)


if __name__ == "__main__":
    with open(sys.argv[1], "x") as out:
        run(sys.argv[2:], out)
