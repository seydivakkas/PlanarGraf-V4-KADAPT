"""R14: serial diagnostic profiling, separate from fair benchmark timings.

Run from repository root. No production optimizer changes. Wrappers call real
functions, are scoped to one diagnostic run, and must not be used concurrently.
"""

import argparse
import cProfile
import hashlib
import itertools
import json
import math
import platform
import pstats
import random
import statistics
import subprocess
import sys
import time
import zipfile
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import networkx as nx

import kadapt
from benchmarks.academic_benchmark import datasets, digest, trial
from kadapt import es, graph


def topology(g):
    blocks = sorted(
        (
            graph({v for e in b for v in e}, b)
            for b in nx.biconnected_component_edges(g)
        ),
        key=lambda b: (-len(b.edges), sorted(b)),
    )
    return blocks, [
        {"nodes": len(b), "edges": len(b.edges), "planar": nx.check_planarity(b)[0]}
        for b in blocks
    ]


def historic(path, name):
    """Read actual R13 artifact, keep provenance and require complete cells."""
    p = Path(path)
    with zipfile.ZipFile(p) as z:
        manifest = json.loads(z.read("manifest.json"))
        rows = [json.loads(line) for line in z.read("runs.jsonl").splitlines()]
    expected = set(
        itertools.product(
            [d["name"] for d in manifest["datasets"]],
            manifest["budgets"],
            manifest["seeds"],
            manifest["modes"],
        )
    )
    keys = [(v["graph"], v["budget"], v["seed"], v["mode"]) for v in rows]
    if (
        len(keys) != len(set(keys))
        or set(keys) != expected
        or not all(v["valid"] for v in rows)
    ):
        raise ValueError("Incomplete/invalid historical evidence")
    selected = [v for v in rows if v["graph"] == name]
    if not selected:
        raise ValueError("Historical graph missing")
    groups = defaultdict(list)
    for v in selected:
        groups[(v["budget"], v["mode"])].append(v)
    return {
        "artifact_sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        "manifest_commit": manifest.get("git_commit"),
        "total_runs": len(rows),
        "graph_runs": selected,
        "summary": [
            {
                "budget": b,
                "mode": m,
                "runs": len(v),
                "mean_kept": statistics.mean(x["kept"] for x in v),
                "mean_seconds": statistics.mean(x["seconds"] for x in v),
            }
            for (b, m), v in sorted(groups.items())
        ],
    }


def witness_probe(b, repeats):
    """Paired boolean vs certificate extraction on the same block."""
    rows = []
    for i in range(repeats):
        for flag in [False, True] if i % 2 == 0 else [True, False]:
            t = time.perf_counter()
            ok, w = nx.check_planarity(b, counterexample=flag)
            elapsed = time.perf_counter() - t
            if not ok and flag and (not es(w) <= es(b) or nx.check_planarity(w)[0]):
                raise RuntimeError("Invalid extracted witness")
            rows.append(
                {
                    "repeat": i,
                    "counterexample": flag,
                    "seconds": elapsed,
                    "planar": ok,
                    "witness_edges": len(w.edges) if flag and not ok else 0,
                }
            )
    return {
        "rows": rows,
        "median_boolean_seconds": statistics.median(
            r["seconds"] for r in rows if not r["counterexample"]
        ),
        "median_witness_seconds": statistics.median(
            r["seconds"] for r in rows if r["counterexample"]
        ),
    }


def diagnostic(g, budget, seed, iterations, profile_path=None):
    """Measure actual oracle calls and portfolio intervals; optionally cProfile.

    Nested NetworkX checks during witness extraction appear in cProfile.
    The lightweight oracle wrapper counts calls through the public nx entry.
    Neither timing mode is used as a fair performance estimate.
    """
    original_check = nx.check_planarity
    original_portfolio = kadapt.baseline_portfolio
    oracle = defaultdict(
        lambda: {"calls": 0, "seconds": 0.0, "max_seconds": 0.0, "nonplanar": 0}
    )
    portfolios = []
    phase = "outside_portfolio"

    def checked(h, *args, **kwargs):
        flag = bool(kwargs.get("counterexample", args[0] if args else False))
        t = time.perf_counter()
        result = original_check(h, *args, **kwargs)
        elapsed = time.perf_counter() - t
        rec = oracle[(phase, "witness" if flag else "boolean")]
        rec["calls"] += 1
        rec["seconds"] += elapsed
        rec["max_seconds"] = max(rec["max_seconds"], elapsed)
        rec["nonplanar"] += int(not result[0])
        return result

    def portfolio(b, incumbent, deadline, *args, **kwargs):
        nonlocal phase
        previous = phase
        phase = "portfolio"
        t = time.monotonic()
        try:
            best, records = original_portfolio(b, incumbent, deadline, *args, **kwargs)
            portfolios.append(
                {
                    "nodes": len(b),
                    "edges": len(b.edges),
                    "allocated_seconds": max(0.0, deadline - t),
                    "elapsed_seconds": time.monotonic() - t,
                    "initial_kept": len(incumbent),
                    "kept": len(best),
                    "candidates": records,
                }
            )
            return best, records
        finally:
            phase = previous

    kadapt.clear_cache()
    profiler = cProfile.Profile() if profile_path is not None else None
    with (
        patch.object(nx, "check_planarity", checked),
        patch.object(kadapt, "baseline_portfolio", portfolio),
    ):
        start = time.monotonic()
        if profiler:
            profiler.enable()
        try:
            h, meta = kadapt.optimize(
                g.copy(), start + budget, iterations, seed=seed, reuse=False
            )
        finally:
            if profiler:
                profiler.disable()
        elapsed = time.monotonic() - start
    if set(h) != set(g) or not es(h) <= es(g) or not original_check(h)[0]:
        raise RuntimeError("Invalid diagnostic result")
    functions = []
    if profiler:
        profiler.dump_stats(str(profile_path))
        stats = pstats.Stats(profiler)
        for (file, line, func), (primitive, total, self_time, cumulative, _) in sorted(
            stats.stats.items(), key=lambda item: -item[1][3]
        )[:40]:
            functions.append(
                {
                    "file": file,
                    "line": line,
                    "function": func,
                    "primitive_calls": primitive,
                    "total_calls": total,
                    "self_seconds": self_time,
                    "cumulative_seconds": cumulative,
                }
            )
    return {
        "budget": budget,
        "seed": seed,
        "profiled": profiler is not None,
        "seconds": elapsed,
        "kept": len(h.edges),
        "upper": meta["upper_bound"],
        "valid": True,
        "operators": meta["operators"],
        "counters": meta["counters"],
        "oracle": [dict(v, phase=k[0], kind=k[1]) for k, v in sorted(oracle.items())],
        "portfolios": portfolios,
        "blocks": meta["blocks"],
        "functions": functions,
    }


def isolate_block(g, b, budget, seed, iterations):
    """Diagnostic counterfactual, not a new solver policy or fair comparator.

    Give largest block the whole nominal budget and retain all other blocks
    only if they are individually planar. Verify assembled graph independently.
    """
    exterior = es(g) - es(b)
    outside = graph(g, exterior)
    if not nx.check_planarity(outside)[0]:
        return {"skipped": "nonplanar exterior"}
    t = time.monotonic()
    h, meta = kadapt.optimize(b, t + budget, iterations, seed=seed, reuse=False)
    elapsed = time.monotonic() - t
    combined = graph(g, es(h) | exterior)
    if not nx.check_planarity(combined)[0]:
        raise RuntimeError("Invalid isolated combination")
    return {
        "budget": budget,
        "seed": seed,
        "kept": len(combined.edges),
        "seconds": elapsed,
        "exterior_edges": len(exterior),
        "operators": sum(x["calls"] for x in meta["operators"].values()),
        "valid": True,
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--graph", default="les_miserables")
    p.add_argument("--budgets", default="0.25,1")
    p.add_argument("--seeds", default="0,1,2")
    p.add_argument("--iterations", type=int, default=100)
    p.add_argument("--probe-repeats", type=int, default=5)
    p.add_argument("--historic-zip")
    p.add_argument("--output", required=True)
    a = p.parse_args(argv)
    budgets = list(dict.fromkeys(map(float, a.budgets.split(","))))
    seeds = list(dict.fromkeys(map(int, a.seeds.split(","))))
    if (
        not budgets
        or any(not math.isfinite(b) or b <= 0 for b in budgets)
        or not seeds
        or a.iterations < 1
        or a.probe_repeats < 1
    ):
        p.error("Positive finite budgets, iterations, probe repeats required")
    all_graphs = {n: g for n, g, *_ in datasets()}
    if a.graph not in all_graphs:
        p.error("Unknown graph")
    g = all_graphs[a.graph]
    blocks, structure = topology(g)
    if not blocks:
        p.error("Graph has no edges")
    b = blocks[0]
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
    evidence = {
        "schema": "planargraf-r14",
        "commit": commit,
        "python": sys.version,
        "platform": platform.platform(),
        "networkx": nx.__version__,
        "graph": a.graph,
        "graph_sha256": digest(g),
        "n": len(g),
        "m": len(g.edges),
        "topology": structure,
        "budgets": budgets,
        "seeds": seeds,
        "iterations": a.iterations,
        "probe": witness_probe(b, a.probe_repeats),
        "unprofiled": [],
        "diagnostics": [],
        "isolated_block": [],
    }
    if a.historic_zip:
        evidence["historical"] = historic(a.historic_zip, a.graph)
    rng = random.Random(2026)
    for i, budget in enumerate(budgets):
        for seed in seeds:
            modes = ["kadapt", "ldt", "delta"]
            rng.shuffle(modes)
            for mode in modes:
                kadapt.clear_cache()
                evidence["unprofiled"].append(
                    dict(
                        trial(g, mode, seed, budget, a.iterations),
                        mode=mode,
                        budget=budget,
                        seed=seed,
                    )
                )
            evidence["diagnostics"].append(diagnostic(g, budget, seed, a.iterations))
            evidence["isolated_block"].append(
                isolate_block(g, b, budget, seed, a.iterations)
            )
        evidence["diagnostics"].append(
            diagnostic(g, budget, seeds[0], a.iterations, out / f"budget-{i}.prof")
        )
    (out / "profile.json").write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    print(
        f"R14 PROFILE PASS: {len(evidence['unprofiled'])} unprofiled, {len(evidence['diagnostics'])} diagnostic runs"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
