"""R15.03. Replay at the externally timed Delta finish, never interpolate."""

import itertools
import json
import random
import sys
from pathlib import Path
from time import monotonic_ns

import networkx as nx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from arastirma import delta
from benchmarks.r15_core import BUDGETS, SEEDS, digest, graphs
from kadapt_v3_anytime import POLICIES, edges, solve_anytime


def measure(g, seed, ms, mode):
    graph = g.copy()
    history = []

    def observe(s):
        history.append((monotonic_ns() - start, s))

    start = monotonic_ns()
    if mode == "delta":
        h, _ = delta(graph, (start + ms * 10**6) / 1e9, 100, seed=seed)
    else:
        h, _ = solve_anytime(graph, ms * 10**6, mode, seed=seed, observer=observe)
    elapsed = monotonic_ns() - start
    if set(h) != set(g):
        raise ValueError("Missing vertices")
    return {
        "elapsed": elapsed,
        "edges": sorted(edges(h)),
        "history": [
            {"ns": t, "phase": s.phase, "edges": sorted(s.edges)} for t, s in history
        ],
    }


def run(path):
    rng = random.Random(1503)
    with path.open("x") as out:
        for family, name, g in graphs():
            for seed, ms in itertools.product(SEEDS, BUDGETS):
                row = {
                    "name": name,
                    "family": family,
                    "sha": digest(g),
                    "nodes": sorted(g),
                    "seed": seed,
                    "ms": ms,
                    "runs": {},
                }
                for mode in rng.sample(("delta", *POLICIES), 4):
                    row["runs"][mode] = measure(g, seed, ms, mode)
                print(json.dumps(row, separators=(",", ":")), file=out, flush=True)


def at(history, cut):
    return next((len(s["edges"]) for s in reversed(history) if s["ns"] <= cut), None)


def audit(path, extra=None):
    data = {name: (family, g) for family, name, g in graphs()}
    expected = set(itertools.product(data, SEEDS, BUDGETS))
    rows = []
    count = 0
    for line in path.open():
        r = json.loads(line)
        expected.remove((r["name"], r["seed"], r["ms"]))
        f, g = data[r["name"]]
        if (
            r["family"] != f
            or r["sha"] != digest(g)
            or r["nodes"] != sorted(g)
            or set(r["runs"]) != {"delta", *POLICIES}
        ):
            raise ValueError("Protocol mismatch")
        ref = r["runs"]["delta"]
        components = nx.number_connected_components(g)
        source = edges(g)
        for mode, v in r["runs"].items():
            history = v["history"]
            if type(v["elapsed"]) is not int or v["elapsed"] <= 0:
                raise ValueError("Invalid time")
            if mode == "delta":
                if history:
                    raise ValueError("Unexpected baseline trace")
                history = [{"ns": v["elapsed"], "edges": v["edges"]}]
            elif (
                not history
                or history[0]["phase"] != "forest"
                or history[-1]["edges"] != v["edges"]
            ):
                raise ValueError("Trace endpoints")
            last = -1
            kept = -1
            for i, s in enumerate(history):
                h = nx.Graph()
                h.add_nodes_from(g)
                h.add_edges_from(s["edges"])
                if not (
                    type(s["ns"]) is int
                    and 0 <= s["ns"] <= v["elapsed"]
                    and last <= s["ns"]
                    and kept < len(h.edges) == len(s["edges"])
                    and edges(h) <= source
                    and nx.check_planarity(h)[0]
                ):
                    raise ValueError("Invalid checkpoint")
                if mode != "delta":
                    if nx.number_connected_components(h) != components or (
                        i == 0 and len(h.edges) != len(g) - components
                    ):
                        raise ValueError("Spanning invariant")
                    count += 1
                if extra:
                    extra(h)
                kept, last = len(h.edges), s["ns"]
            if mode != "delta":
                rows.append(
                    (
                        f,
                        r["ms"],
                        mode,
                        at(history, ref["elapsed"]),
                        len(ref["edges"]),
                        kept,
                    )
                )
    if expected:
        raise ValueError("Incomplete pairs")
    print("snapshots", count)
    for f, b, m in itertools.product(sorted({r[0] for r in rows}), BUDGETS, POLICIES):
        group = [r[3:] for r in rows if r[:3] == (f, b, m)]
        paired = [(x, y) for x, y, _ in group if x is not None]
        print(
            f,
            b,
            m,
            "missing",
            len(group) - len(paired),
            "cut/ref",
            sum(x for x, y in paired),
            sum(y for x, y in paired),
            "W/T/L",
            sum(x > y for x, y in paired),
            sum(x == y for x, y in paired),
            sum(x < y for x, y in paired),
            "final",
            sum(z for x, y, z in group),
        )


if __name__ == "__main__":
    path = Path(sys.argv[1])
    if sys.argv[2:] == ["--run"]:
        run(path)
    audit(path)
