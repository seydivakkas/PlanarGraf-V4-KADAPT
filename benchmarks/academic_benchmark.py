"""R12: reproducible, paired, soft-budget MPS experiments (no drawing or HTTP)."""

import argparse
import csv
import hashlib
import itertools
import json
import math
import platform
import random
import statistics as st
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import networkx as nx
import numpy as np
import scipy

from algoritma import ornek
from arastirma import delta, ldt
from kadapt import clear_cache, es, graph, greedy_seed, optimize

ABLATIONS = (
    "hitting_set",
    "guided_delta",
    "multi_exchange",
    "local_ilp",
    "global_ilp",
    "baselines",
    "memory",
    "cache",
    "exchange",
    "destroy_repair",
    "ldt",
)
MODES = ("greedy", "ldt", "delta", "kadapt_fast", "kadapt", "kadapt_exact") + tuple(
    "without_" + x for x in ABLATIONS
)


def canonical(g):
    if g.is_directed() or g.is_multigraph() or nx.number_of_selfloops(g):
        raise ValueError("Simple undirected graph required")
    labels = {v: str(v) for v in g}
    if len(set(labels.values())) != len(g):
        raise ValueError("Node label collision")
    return graph(labels.values(), es(nx.relabel_nodes(g, labels)))


def digest(g):
    data = json.dumps(
        [sorted(g), sorted(es(g))], ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(data.encode()).hexdigest()


def datasets():
    rows = []

    def add(name, g, family, source):
        rows.append((name, canonical(g), family, source))

    add(
        "karate",
        nx.karate_club_graph(),
        "real_social",
        "Zachary karate club; NetworkX karate_club_graph; unweighted topology",
    )
    add(
        "davis",
        nx.davis_southern_women_graph(),
        "real_social",
        "Davis et al. Southern Women; NetworkX davis_southern_women_graph; bipartite affiliation",
    )
    add(
        "florentine",
        nx.florentine_families_graph(),
        "real_social",
        "Florentine marriage network; NetworkX florentine_families_graph",
    )
    add(
        "les_miserables",
        nx.les_miserables_graph(),
        "literary",
        "Les Miserables character co-occurrence; NetworkX les_miserables_graph; unweighted topology",
    )
    for name in ("K5", "K3,3", "K6", "K5 + K3,3", "Küp (planar)"):
        add(name, ornek(name), "reference", "PlanarGraf built-in reference graph")
    for seed in (11, 23, 37):
        add(
            "ER-" + str(seed),
            nx.gnp_random_graph(24, 0.30, seed=seed),
            "synthetic_er",
            "NetworkX G(n=24,p=.30), graph seed " + str(seed),
        )
        add(
            "BA-" + str(seed),
            nx.barabasi_albert_graph(30, 3, seed=seed),
            "synthetic_ba",
            "NetworkX BA(n=30,m=3), graph seed " + str(seed),
        )
    return rows


def load_external(manifest):
    """Optional offline JSON manifest with local GraphML or plain edge-list files."""
    path = Path(manifest).resolve()
    items = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for item in items:
        if not all(
            isinstance(item.get(k), str) and item[k].strip()
            for k in ("name", "path", "format", "source")
        ):
            raise ValueError("External dataset needs name/path/format/source")
        f = path.parent / item["path"]
        if item["format"] == "graphml":
            g = nx.read_graphml(f)
        elif item["format"] == "edgelist":
            g = nx.read_edgelist(f, create_using=nx.Graph(), data=False)
        else:
            raise ValueError("Unsupported external dataset format")
        rows.append(
            (
                item["name"],
                canonical(g),
                "external",
                item["source"]
                + "; file SHA256 "
                + hashlib.sha256(f.read_bytes()).hexdigest(),
            )
        )
    return rows


def trial(g, mode, seed, budget, iterations, reuse=False):
    # Common canonical graph copy and imports outside the timed interval.
    g = g.copy()
    E = es(g)
    calls = 0

    def oracle(h, witness=False):
        nonlocal calls
        calls += 1
        return nx.check_planarity(h, counterexample=witness)

    started = time.monotonic()
    deadline = started + budget
    meta = {}
    upper = None
    if mode == "greedy":
        fallback = es(nx.minimum_spanning_tree(g))

        def check(F, witness=False):
            ok, c = oracle(graph(g, F), witness)
            return ok, es(c) if not ok and witness else frozenset()

        h = graph(g, greedy_seed(g, fallback, deadline, check))
    elif mode == "ldt":
        h, meta = ldt(g, deadline, iterations, planarity_check=oracle)
    elif mode == "delta":
        h, meta = delta(g, deadline, iterations, seed=seed, planarity_check=oracle)
    else:
        disabled = (
            [mode.removeprefix("without_")] if mode.startswith("without_") else []
        )
        strategy = {"kadapt_fast": "fast", "kadapt_exact": "exact"}.get(
            mode, "balanced"
        )
        h, meta = optimize(
            g,
            deadline,
            iterations,
            strategy=strategy,
            seed=seed,
            reuse=reuse,
            disabled=disabled,
        )
        upper = meta["upper_bound"]
        calls = meta["counters"].get("planarity_calls", 0)
    elapsed = time.monotonic() - started
    t = time.monotonic()
    kept = es(h)
    valid = (
        set(h) == set(g)
        and kept <= E
        and nx.check_planarity(h)[0]
        and nx.number_connected_components(g) == nx.number_connected_components(h)
    )
    verification_seconds = time.monotonic() - t
    if not valid:
        raise RuntimeError("Invalid MPS candidate")
    if upper is not None and not len(kept) <= upper <= len(E):
        raise RuntimeError("Invalid reported bound")
    counters = meta.get("counters", {})
    return {
        "kept": len(kept),
        "removed": len(E) - len(kept),
        "kept_fraction": len(kept) / max(1, len(E)),
        "upper": upper,
        "gap": None if upper is None else upper - len(kept),
        "seconds": elapsed,
        "verification_seconds": verification_seconds,
        "budget_overrun": max(0.0, elapsed - budget),
        "planarity_calls": calls,
        "oracle_requests": counters.get("oracle_requests", calls),
        "milp_calls": counters.get("milp_calls", 0),
        "certificates": counters.get("certificates", 0),
        "optimal_blocks_reused": counters.get("optimal_blocks_reused", 0),
        "valid": True,
        "kept_edges": [list(e) for e in sorted(kept)],
        "kept_sha256": hashlib.sha256(json.dumps(sorted(kept)).encode()).hexdigest(),
    }


def execute(rows, modes, seeds, budgets, iterations, emit, order_seed=2026):
    # Randomized order within each paired graph/seed/budget cell, serial CPU use.
    order_rng = random.Random(order_seed)
    order = 0
    for name, g, family, _source in rows:
        for budget in budgets:
            for seed in seeds:
                conditions = list(modes)
                order_rng.shuffle(conditions)
                for mode in conditions:
                    order += 1
                    row = {
                        "graph": name,
                        "graph_sha256": digest(g),
                        "family": family,
                        "n": len(g),
                        "m": len(g.edges),
                        "seed": seed,
                        "budget": budget,
                        "iterations": iterations,
                        "mode": mode,
                        "order": order,
                    }
                    clear_cache()
                    try:
                        row.update(trial(g, mode, seed, budget, iterations))
                    except Exception as e:
                        row.update(valid=False, error=type(e).__name__ + ": " + str(e))
                    emit(row)


def edit_sequence():
    g = canonical(nx.karate_club_graph())
    yield "initial", g.copy()
    a, b = sorted(es(g))[0]
    g.remove_edge(a, b)
    yield "delete", g.copy()
    g.add_edge(a, b)
    yield "restore", g.copy()
    u, v = next(
        (u, v) for u, v in itertools.combinations(sorted(g), 2) if not g.has_edge(u, v)
    )
    g.add_edge(u, v)
    yield "add", g.copy()


def incremental_trials(seeds, budgets, iterations, emit):
    # Separate experiment: warm cache history is deliberate and isolated by sequence.
    for budget in budgets:
        for seed in seeds:
            conditions = [False, True]
            random.Random(seed).shuffle(conditions)
            for reuse in conditions:
                clear_cache()
                for step, g in edit_sequence():
                    if not reuse:
                        clear_cache()
                    row = {
                        "graph": "karate_edit_" + step,
                        "graph_sha256": digest(g),
                        "family": "incremental",
                        "n": len(g),
                        "m": len(g.edges),
                        "seed": seed,
                        "budget": budget,
                        "iterations": iterations,
                        "mode": "warm" if reuse else "cold",
                        "step": step,
                    }
                    try:
                        row.update(
                            trial(g, "kadapt", seed, budget, iterations, reuse=reuse)
                        )
                    except Exception as e:
                        row.update(valid=False, error=type(e).__name__ + ": " + str(e))
                    emit(row)


def sign_flip(values, seed=2026):
    """Two-sided paired sign-flip test on graph-level means, not seed rows."""
    if not values:
        return None
    observed = abs(sum(values))
    tolerance = 1e-12
    if len(values) <= 16:
        count = sum(
            abs(sum(x * s for x, s in zip(values, signs, strict=True)))
            >= observed - tolerance
            for signs in itertools.product((-1, 1), repeat=len(values))
        )
        return count / (2 ** len(values))
    rng = random.Random(seed)
    count = 0
    for _ in range(10000):
        count += (
            abs(sum(x * rng.choice((-1, 1)) for x in values)) >= observed - tolerance
        )
    return (count + 1) / 10001


def bootstrap_ci(values, seed=2026):
    if len(values) < 2:
        return None
    rng = random.Random(seed)
    means = sorted(st.mean(rng.choices(values, k=len(values))) for _ in range(2000))
    return [means[49], means[1949]]


def summarize(rows, seeds):
    """Full seed pairs required per graph. Holm over all reported tests."""
    valid = {
        (r["graph"], r["budget"], r["seed"], r["mode"]): r
        for r in rows
        if r.get("valid")
    }
    graphs = sorted({r["graph"] for r in rows})
    budgets = sorted({r["budget"] for r in rows})
    modes = sorted({r["mode"] for r in rows if r["mode"] != "kadapt"})
    results = []
    for budget in budgets:
        for mode in modes:
            for metric in ("kept_fraction", "seconds"):
                values = []
                missing = []
                for g in graphs:
                    pairs = [
                        (
                            valid.get((g, budget, s, "kadapt")),
                            valid.get((g, budget, s, mode)),
                        )
                        for s in seeds
                    ]
                    if not all(a is not None and b is not None for a, b in pairs):
                        missing.append(g)
                        continue
                    # Positive means K-ADAPT has more retained edges or lower time.
                    values.append(
                        st.mean(
                            (a[metric] - b[metric])
                            if metric == "kept_fraction"
                            else (b[metric] - a[metric])
                            for a, b in pairs
                        )
                    )
                results.append(
                    {
                        "budget": budget,
                        "comparison": mode,
                        "metric": metric,
                        "graphs": len(values),
                        "missing_graphs": missing,
                        "mean_difference": st.mean(values) if values else None,
                        "median_difference": st.median(values) if values else None,
                        "ci95_bootstrap": bootstrap_ci(values),
                        "p_raw": sign_flip(values),
                        "wins": sum(v > 1e-12 for v in values),
                        "ties": sum(abs(v) <= 1e-12 for v in values),
                        "losses": sum(v < -1e-12 for v in values),
                    }
                )
    tested = sorted(
        (r for r in results if r["p_raw"] is not None), key=lambda r: r["p_raw"]
    )
    previous = 0.0
    for i, r in enumerate(tested):
        previous = max(previous, min(1.0, (len(tested) - i) * r["p_raw"]))
        r["p_holm"] = previous
    return results


def write_csv(path, rows):
    fields = sorted({k for row in rows for k in row})
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        if fields:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True)
    p.add_argument("--seeds", default="0,1,2,3,4")
    p.add_argument("--budgets", default="0.25,1,3")
    p.add_argument("--iterations", type=int, default=100)
    p.add_argument("--modes", default=",".join(MODES))
    p.add_argument("--graph", action="append")
    p.add_argument("--external-manifest")
    p.add_argument("--incremental", action="store_true")
    args = p.parse_args(argv)
    seeds = list(dict.fromkeys(map(int, args.seeds.split(","))))
    budgets = list(dict.fromkeys(map(float, args.budgets.split(","))))
    modes = list(dict.fromkeys(args.modes.split(",")))
    if (
        not seeds
        or not budgets
        or any(not math.isfinite(x) or x <= 0 for x in budgets)
        or args.iterations < 1
    ):
        p.error("Positive finite budgets and iterations required")
    if "kadapt" not in modes or any(x not in MODES for x in modes):
        p.error("Include kadapt and valid modes")
    data = datasets() + (
        load_external(args.external_manifest) if args.external_manifest else []
    )
    if args.graph:
        if not set(args.graph) <= {x[0] for x in data}:
            p.error("Unknown graph name")
        data = [x for x in data if x[0] in args.graph]
    if len({x[0] for x in data}) != len(data):
        p.error("Duplicate graph name")
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=False)
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).resolve().parents[1],
            text=True,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    manifest = {
        "schema": "planargraf-r12",
        "python": sys.version,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "networkx": nx.__version__,
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "git_commit": commit,
        "seeds": seeds,
        "budgets": budgets,
        "iterations": args.iterations,
        "modes": modes,
        "order_seed": 2026,
        "datasets": [
            {
                "name": n,
                "family": f,
                "source": s,
                "sha256": digest(g),
                "n": len(g),
                "m": len(g.edges),
            }
            for n, g, f, s in data
        ],
        "protocol": "serial, cold block cache, common nominal soft deadline, no HTTP/drawing; independent validation timed separately",
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = []
    with (out / "runs.jsonl").open("w", encoding="utf-8") as f:

        def emit(row):
            rows.append(row)
            f.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
            f.flush()

        execute(data, modes, seeds, budgets, args.iterations, emit)
    write_csv(out / "runs.csv", rows)
    summary = summarize(rows, seeds)
    (out / "paired_statistics.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    edits = []
    if args.incremental:
        with (out / "incremental.jsonl").open("w", encoding="utf-8") as f:

            def emit_edit(row):
                edits.append(row)
                f.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
                f.flush()

            incremental_trials(seeds, budgets, args.iterations, emit_edit)
        write_csv(out / "incremental.csv", edits)
    failures = sum(not r["valid"] for r in rows + edits)
    print(
        f"{len(rows)} paired runs, {len(edits)} incremental runs, {failures} failures: {out}"
    )
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
