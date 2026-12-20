"""Small exploratory paired benchmark. No claim of statistical superiority."""

import csv
import sys
from pathlib import Path

import networkx as nx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from algoritma import ornek
from kadapt import clear_cache
from sunucu import solve


def main():
    graphs = [(n, ornek(n)) for n in ["K5", "K3,3", "K6", "K5 + K3,3"]] + [
        (f"ER12-{s}", nx.relabel_nodes(nx.gnp_random_graph(12, 0.5, seed=s), str))
        for s in range(3)
    ]
    rows = []
    for name, g in graphs:
        for mode in ("greedy", "ldt", "delta", "delta_ilp", "kadapt"):
            clear_cache()
            r = solve(
                {
                    "nodes": list(g),
                    "edges": list(g.edges),
                    "mode": mode,
                    "budget": 1,
                    "iterations": 20,
                    "reuse": False,
                    "optimize": False,
                }
            )
            rows.append(
                {
                    "graph": name,
                    "mode": mode,
                    "n": len(g),
                    "m": len(g.edges),
                    "kept": len(r["final_edges"]),
                    "removed": len(r["removed"]),
                    "upper": r["bound"],
                    "seconds": r["elapsed"],
                    "geometry_verified": r["geometry_verified"],
                    "budget_seconds": 1,
                }
            )
    out_csv = Path("benchmark_kadapt_run.csv")
    with open(out_csv, "x", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} gerçek ölçüm kaydedildi: {out_csv}")


if __name__ == "__main__":
    main()
