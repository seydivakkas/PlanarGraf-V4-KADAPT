"""Paired legacy vs contextual controller scheduling, actual solver calls only."""

import argparse
import json
import math
import platform
import random
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import networkx as nx
import scipy

from benchmarks.academic_benchmark import datasets, digest, write_csv
from kadapt import clear_cache, es, optimize


def compare_trial(g, policy, seed, budget, iterations):
    clear_cache()
    g = g.copy()
    t = time.monotonic()
    h, r = optimize(
        g,
        t + budget,
        iterations,
        seed=seed,
        reuse=False,
        block_budget="weighted",
        witness_policy="budgeted",
        portfolio_policy="adaptive",
        controller_policy=policy,
    )
    elapsed = time.monotonic() - t
    kept = es(h)
    if set(h) != set(g) or not kept <= es(g) or not nx.check_planarity(h)[0]:
        raise RuntimeError("Invalid candidate")
    if not len(kept) <= r["upper_bound"] <= len(g.edges):
        raise RuntimeError("Invalid bound")
    return {
        "policy": policy,
        "kept": len(kept),
        "upper": r["upper_bound"],
        "kept_fraction": len(kept) / max(1, len(g.edges)),
        "seconds": elapsed,
        "overrun_seconds": max(0.0, elapsed - budget),
        "planarity_calls": r["counters"].get("planarity_calls", 0),
        "oracle_requests": r["counters"].get("oracle_requests", 0),
        "operator_calls": sum(v["calls"] for v in r["operators"].values()),
        "classification_seconds": r["block_budget"]["classification_seconds"],
        "preclassified_planar": r["block_budget"]["preclassified_planar"],
        "largest_block_allocated": r["blocks"][0]["budget"]["allocated_seconds"]
        if r["blocks"]
        else 0.0,
        "largest_block_kept": r["blocks"][0]["kept"] if r["blocks"] else 0,
        "witness_seconds": sum(b["witness_budget"]["seconds"] for b in r["blocks"])
        + r["counters"].get("legacy_witness_seconds", 0),
        "witness_internal_calls": r["counters"].get("witness_internal_calls", 0),
        "witness_unavailable": r["counters"].get("witness_unavailable", 0),
        "certificates": r["counters"].get("certificates", 0),
        "baseline_kept": r["baseline_lower_bound"],
        "portfolio_calls": sum(len(b["baseline_candidates"]) for b in r["blocks"]),
        "portfolio_records": [
            dict(x, block=b["block"])
            for b in r["blocks"]
            for x in b["baseline_candidates"]
        ],
        "operators": r["operators"],
        "controllers": [b["controller"] for b in r["blocks"]],
        "trace": r["trace"],
        "ilp_seconds": sum(
            v["seconds"] for n, v in r["operators"].items() if "ilp" in n
        ),
        "valid": True,
        "kept_edges": [list(e) for e in sorted(kept)],
    }


def paired_summary(rows):
    pairs = {}
    for r in rows:
        k = (r["graph"], r["budget"], r["seed"])
        pair = pairs.setdefault(k, {})
        if r["policy"] in pair or not r["valid"]:
            raise ValueError("Duplicate or invalid result")
        pair[r["policy"]] = r
    groups = {}
    for (name, budget, _seed), p in pairs.items():
        if set(p) != {"legacy", "contextual"}:
            raise ValueError("Incomplete pair")
        a, b = p["legacy"], p["contextual"]
        groups.setdefault((name, budget), []).append((a, b))
    result = []
    for (name, budget), p in sorted(groups.items()):
        diff = [b["kept"] - a["kept"] for a, b in p]
        result.append(
            {
                "graph": name,
                "budget": budget,
                "pairs": len(p),
                "legacy_kept": statistics.mean(a["kept"] for a, b in p),
                "contextual_kept": statistics.mean(b["kept"] for a, b in p),
                "mean_edge_gain": statistics.mean(diff),
                "legacy_seconds": statistics.mean(a["seconds"] for a, b in p),
                "contextual_seconds": statistics.mean(b["seconds"] for a, b in p),
                "legacy_overruns": sum(a["overrun_seconds"] > 0 for a, b in p),
                "contextual_overruns": sum(b["overrun_seconds"] > 0 for a, b in p),
                "legacy_largest_block_ms": 1000
                * statistics.mean(a["largest_block_allocated"] for a, b in p),
                "contextual_largest_block_ms": 1000
                * statistics.mean(b["largest_block_allocated"] for a, b in p),
                "legacy_witness_seconds": statistics.mean(
                    a["witness_seconds"] for a, b in p
                ),
                "contextual_witness_seconds": statistics.mean(
                    b["witness_seconds"] for a, b in p
                ),
                "legacy_certificates": statistics.mean(a["certificates"] for a, b in p),
                "contextual_certificates": statistics.mean(
                    b["certificates"] for a, b in p
                ),
                "legacy_baseline_kept": statistics.mean(
                    a["baseline_kept"] for a, b in p
                ),
                "contextual_baseline_kept": statistics.mean(
                    b["baseline_kept"] for a, b in p
                ),
                "legacy_ilp_seconds": statistics.mean(a["ilp_seconds"] for a, b in p),
                "contextual_ilp_seconds": statistics.mean(
                    b["ilp_seconds"] for a, b in p
                ),
                "legacy_search_gain": statistics.mean(
                    a["kept"] - a["baseline_kept"] for a, b in p
                ),
                "contextual_search_gain": statistics.mean(
                    b["kept"] - b["baseline_kept"] for a, b in p
                ),
                "wins": sum(d > 0 for d in diff),
                "ties": sum(d == 0 for d in diff),
                "losses": sum(d < 0 for d in diff),
            }
        )
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True)
    p.add_argument("--graph", action="append")
    p.add_argument("--budgets", default="0.25,1,3")
    p.add_argument("--seeds", default="0,1,2")
    p.add_argument("--iterations", type=int, default=100)
    a = p.parse_args(argv)
    budgets = list(dict.fromkeys(map(float, a.budgets.split(","))))
    seeds = list(dict.fromkeys(map(int, a.seeds.split(","))))
    if (
        not budgets
        or any(not math.isfinite(b) or b <= 0 for b in budgets)
        or not seeds
        or a.iterations < 1
    ):
        p.error("Positive finite budgets and iterations required")
    data = {n: g for n, g, *_ in datasets()}
    names = list(
        dict.fromkeys(
            a.graph or ["les_miserables", "karate", "K5 + K3,3", "Küp (planar)"]
        )
    )
    if not set(names) <= data.keys():
        p.error("Unknown graph")
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).resolve().parents[1],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    manifest = {
        "schema": "r14-controller",
        "commit": commit,
        "python": sys.version,
        "platform": platform.platform(),
        "networkx": nx.__version__,
        "scipy": scipy.__version__,
        "seeds": seeds,
        "budgets": budgets,
        "iterations": a.iterations,
        "order_seed": 2026,
        "graphs": {n: digest(data[n]) for n in names},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    rows = []
    rng = random.Random(2026)
    with (out / "runs.jsonl").open("w", encoding="utf-8") as stream:
        for name in names:
            for budget in budgets:
                for seed in seeds:
                    order = ["legacy", "contextual"]
                    rng.shuffle(order)
                    for policy in order:
                        r = dict(
                            compare_trial(
                                data[name], policy, seed, budget, a.iterations
                            ),
                            graph=name,
                            graph_sha256=manifest["graphs"][name],
                            seed=seed,
                            budget=budget,
                        )
                        rows.append(r)
                        stream.write(json.dumps(r, allow_nan=False) + "\n")
                        stream.flush()
    write_csv(
        out / "runs.csv",
        [{k: v for k, v in r.items() if k != "kept_edges"} for r in rows],
    )
    (out / "paired_summary.json").write_text(
        json.dumps(paired_summary(rows), indent=2, allow_nan=False), encoding="utf-8"
    )
    print(f"R14.05 PAIRED PASS: {len(rows)} independently validated trials")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
