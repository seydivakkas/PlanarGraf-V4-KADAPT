"""R14.06: same-host cumulative policies, exact historical source, actual checkpoint curves."""

import argparse
import itertools
import json
import math
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
R13 = "f4da7f2500032b1dc4af18d665907f498adffadf"
POLICIES = {
    "R13_policy": ("equal", "eager", "fixed", "legacy"),
    "R14.02": ("weighted", "eager", "fixed", "legacy"),
    "R14.03": ("weighted", "budgeted", "fixed", "legacy"),
    "R14.04": ("weighted", "budgeted", "adaptive", "legacy"),
    "R14.05": ("weighted", "budgeted", "adaptive", "contextual"),
}
MODES = ("R13_exact", *POLICIES, "ldt", "delta")


def corpus():
    sys.path.insert(0, str(ROOT))
    import networkx as nx

    from benchmarks.academic_benchmark import canonical, datasets

    original = {n: g for n, g, *_ in datasets()}
    rows = [
        ("les_miserables", "development", original["les_miserables"]),
        ("karate", "development", original["karate"]),
    ]
    # New graph instances, not used in R14.01–05 tuning. Synthetic, not real observations.
    for name, g in [
        ("WS-140601", nx.watts_strogatz_graph(36, 6, 0.35, seed=140601)),
        ("RR-140602", nx.random_regular_graph(5, 36, seed=140602)),
        ("ER-140603", nx.gnp_random_graph(32, 0.23, seed=140603)),
        ("DGM-4", nx.dorogovtsev_goltsev_mendes_graph(4)),
    ]:
        rows.append((name, "heldout_synthetic", canonical(g)))
    return rows


def worker(req):
    # No project import before setting source root: each condition has its own process.
    sys.path.insert(0, req["source"])
    import networkx as nx
    import numpy
    import scipy

    from arastirma import delta, ldt
    from kadapt import clear_cache, es, graph, optimize

    g = graph(req["nodes"], set(map(tuple, req["edges"])))
    E = es(g)
    points = []

    def observe(seconds, phase, kept):
        points.append(
            {
                "seconds": seconds,
                "phase": phase,
                "kept": len(kept),
                "edges": [list(e) for e in sorted(kept)],
            }
        )

    clear_cache()
    mode = req["mode"]
    budget = req["budget"]
    seed = req["seed"]
    iterations = req["iterations"]
    kwargs = {}
    if mode in POLICIES:
        kwargs = dict(
            zip(
                (
                    "block_budget",
                    "witness_policy",
                    "portfolio_policy",
                    "controller_policy",
                ),
                POLICIES[mode],
                strict=True,
            )
        )
        if req["trace"]:
            kwargs["incumbent_observer"] = observe
    start = time.monotonic()
    deadline = start + budget
    if mode == "ldt":
        h, meta = ldt(g, deadline, iterations)
    elif mode == "delta":
        h, meta = delta(g, deadline, iterations, seed=seed)
    else:
        h, meta = optimize(g, deadline, iterations, seed=seed, reuse=False, **kwargs)
    elapsed = time.monotonic() - start
    kept = es(h)
    upper = meta.get("upper_bound") if mode not in ("ldt", "delta") else None
    if set(h) != set(g) or not kept <= E or not nx.check_planarity(h)[0]:
        raise RuntimeError("Invalid final graph")
    if upper is not None and not len(kept) <= upper <= len(E):
        raise RuntimeError("Invalid bounds")
    last = -1
    last_t = -1.0
    for point in points:
        F = set(map(tuple, point["edges"]))
        if (
            not F <= E
            or len(F) != point["kept"]
            or not nx.check_planarity(graph(g, F))[0]
        ):
            raise RuntimeError("Invalid checkpoint")
        if point["kept"] < last or not last_t <= point["seconds"] <= elapsed:
            raise RuntimeError("Nonmonotone checkpoint")
        last = point["kept"]
        last_t = point["seconds"]
    if req["trace"] and (
        not points or points[-1]["phase"] != "final" or last != len(kept)
    ):
        raise RuntimeError("Missing final checkpoint")
    return {
        "kept": len(kept),
        "kept_fraction": len(kept) / max(1, len(E)),
        "upper": upper,
        "seconds": elapsed,
        "overrun_seconds": max(0.0, elapsed - budget),
        "kept_edges": [list(e) for e in sorted(kept)],
        "valid": True,
        "checkpoints": points,
        "environment": {
            "python": sys.version,
            "networkx": nx.__version__,
            "numpy": numpy.__version__,
            "scipy": scipy.__version__,
        },
    }


def run_trial(g, name, family, mode, budget, seed, iterations, r13_source, trace=False):
    from benchmarks.academic_benchmark import digest

    source = r13_source if mode == "R13_exact" else ROOT
    req = {
        "source": str(source),
        "mode": mode,
        "budget": budget,
        "seed": seed,
        "iterations": iterations,
        "nodes": sorted(g),
        "edges": sorted(tuple(sorted(e)) for e in g.edges),
        "trace": trace,
    }
    # Same hash seed, same interpreter, dependencies and serialized input; process
    # startup/imports excluded from each measured interval, all conditions serial.
    env = dict(
        os.environ,
        PYTHONHASHSEED="0",
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
    )
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--worker"],
        input=json.dumps(req),
        text=True,
        capture_output=True,
        env=env,
        timeout=max(60.0, budget * 20),
    )
    if proc.returncode:
        raise RuntimeError(mode + ": " + proc.stderr[-4000:])
    result = json.loads(proc.stdout)
    return dict(
        result,
        graph=name,
        family=family,
        graph_sha256=digest(g),
        n=len(g),
        m=len(g.edges),
        mode=mode,
        budget=budget,
        seed=seed,
        trace=trace,
    )


def pareto(rows):
    """Actual elapsed time / retained edges; compare only same graph and seed."""
    groups = defaultdict(list)
    for r in rows:
        groups[r["graph"], r["seed"]].append(r)
    return [
        {
            "graph": g,
            "seed": s,
            "front": [
                {k: r[k] for k in ("mode", "budget", "seconds", "kept")}
                for r in group
                if not any(
                    q["seconds"] <= r["seconds"]
                    and q["kept"] >= r["kept"]
                    and (q["seconds"] < r["seconds"] or q["kept"] > r["kept"])
                    for q in group
                )
            ],
        }
        for (g, s), group in sorted(groups.items())
    ]


def summary(rows):
    groups = defaultdict(dict)
    for r in rows:
        key = (r["graph"], r["family"], r["budget"], r["seed"])
        if r["mode"] in groups[key] or not r["valid"]:
            raise ValueError("Duplicate/invalid trial")
        groups[key][r["mode"]] = r
    metrics = defaultdict(list)
    for (g, f, b, _s), p in groups.items():
        if "R13_exact" not in p:
            raise ValueError("Missing historical reference")
        for mode, r in p.items():
            a = p["R13_exact"]
            metrics[g, f, b, mode].append((a, r))
    return [
        {
            "graph": g,
            "family": f,
            "budget": b,
            "mode": m,
            "pairs": len(p),
            "mean_kept": statistics.mean(r["kept"] for a, r in p),
            "mean_edge_gain": statistics.mean(r["kept"] - a["kept"] for a, r in p),
            "mean_seconds": statistics.mean(r["seconds"] for a, r in p),
            "overruns": sum(r["overrun_seconds"] > 0 for a, r in p),
            "wins": sum(r["kept"] > a["kept"] for a, r in p),
            "ties": sum(r["kept"] == a["kept"] for a, r in p),
            "losses": sum(r["kept"] < a["kept"] for a, r in p),
        }
        for (g, f, b, m), p in sorted(metrics.items())
    ]


def anytime(rows, grid):
    """Step function of observed feasible checkpoints, no extrapolation beyond final."""
    result = []
    for r in rows:
        for t in grid:
            if t > r["seconds"]:
                kept = None
            else:
                kept = max(
                    (p["kept"] for p in r["checkpoints"] if p["seconds"] <= t),
                    default=None,
                )
            result.append(
                {
                    "graph": r["graph"],
                    "family": r["family"],
                    "seed": r["seed"],
                    "mode": r["mode"],
                    "run_budget": r["budget"],
                    "seconds": t,
                    "kept": kept,
                }
            )
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True)
    p.add_argument("--r13-source", required=True)
    p.add_argument("--graph", action="append")
    p.add_argument("--budgets", default=".25,1,3")
    p.add_argument("--seeds", default="0,1,2")
    p.add_argument("--iterations", type=int, default=100)
    a = p.parse_args(argv)
    budgets = sorted(set(map(float, a.budgets.split(","))))
    seeds = sorted(set(map(int, a.seeds.split(","))))
    if (
        not budgets
        or any(not math.isfinite(b) or b <= 0 for b in budgets)
        or not seeds
        or a.iterations < 1
    ):
        p.error("Invalid budgets or seeds")
    r13 = Path(a.r13_source).resolve()
    # Require an actual checked-out historical revision, not a policy simulation.
    sha = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=r13, text=True
    ).strip()
    if (
        sha != R13
        or subprocess.check_output(
            ["git", "status", "--porcelain", "--untracked-files=no"], cwd=r13, text=True
        ).strip()
    ):
        p.error("R13 checkout must be exact and tracked files clean")
    data = corpus()
    if a.graph:
        if not set(a.graph) <= {n for n, _, _ in data}:
            p.error("Unknown graph")
        data = [x for x in data if x[0] in a.graph]
    from benchmarks.academic_benchmark import digest

    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    manifest = {
        "schema": "r14-regression",
        "commit": commit,
        "r13_commit": sha,
        "platform": platform.platform(),
        "budgets": budgets,
        "seeds": seeds,
        "iterations": a.iterations,
        "modes": MODES,
        "policies": POLICIES,
        "order_seed": 2026,
        "graphs": [
            {
                "name": n,
                "family": f,
                "sha256": digest(g),
                "nodes": len(g),
                "edges": len(g.edges),
            }
            for n, f, g in data
        ],
        "protocol": "isolated subprocess per trial, serial randomized pairs, imports excluded, cold cache; checkpoint runs separate",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    rng = random.Random(2026)
    rows = []
    traces = []
    with (out / "runs.jsonl").open("w", encoding="utf-8") as stream:
        for name, family, g in data:
            for b, s in itertools.product(budgets, seeds):
                modes = list(MODES)
                rng.shuffle(modes)
                for mode in modes:
                    r = run_trial(g, name, family, mode, b, s, a.iterations, r13)
                    rows.append(r)
                    stream.write(json.dumps(r, allow_nan=False) + "\n")
                    stream.flush()
    with (out / "anytime_runs.jsonl").open("w", encoding="utf-8") as stream:
        for name, family, g in data:
            for s in seeds:
                modes = list(POLICIES)
                rng.shuffle(modes)
                for mode in modes:
                    r = run_trial(
                        g, name, family, mode, max(budgets), s, a.iterations, r13, True
                    )
                    traces.append(r)
                    stream.write(json.dumps(r, allow_nan=False) + "\n")
                    stream.flush()
    expected = len(data) * len(budgets) * len(seeds) * len(MODES)
    if len(rows) != expected or len(traces) != len(data) * len(seeds) * len(POLICIES):
        raise RuntimeError("Incomplete experiment")
    for name, value in [
        ("summary", summary(rows)),
        ("pareto", pareto(rows)),
        ("anytime", anytime(traces, sorted({0.01, 0.025, 0.05, 0.1, *budgets}))),
    ]:
        (out / (name + ".json")).write_text(
            json.dumps(value, indent=2, allow_nan=False), encoding="utf-8"
        )
    print(f"R14.06 PASS: {len(rows)} final trials, {len(traces)} checkpoint trials")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        print(json.dumps(worker(json.load(sys.stdin)), allow_nan=False))
    else:
        raise SystemExit(main())
