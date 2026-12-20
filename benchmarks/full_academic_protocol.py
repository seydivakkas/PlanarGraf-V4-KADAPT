"""R14.07: frozen complete academic protocol and separate fresh synthetic cohort."""

import argparse
import itertools
import json
import os
import platform
import statistics as st
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import networkx as nx
import numpy as np
import scipy

from benchmarks.academic_benchmark import (
    MODES,
    canonical,
    datasets,
    digest,
    execute,
    summarize,
    write_csv,
)
from benchmarks.audit_results import audit

SEEDS = (0, 1, 2, 3, 4)
BUDGETS = (0.25, 1.0, 3.0)
ITERATIONS = 100
ORDER_SEED = 2026


def fresh_datasets():
    """Frozen instances not measured in R14.01–06; not observed social networks."""
    cases = [
        (
            "WS-140701",
            nx.watts_strogatz_graph(40, 6, 0.35, seed=140701),
            "WS(n=40,k=6,p=.35,seed=140701)",
        ),
        (
            "RR-140702",
            nx.random_regular_graph(5, 42, seed=140702),
            "RR(n=42,d=5,seed=140702)",
        ),
        (
            "ER-140703",
            nx.gnp_random_graph(35, 0.23, seed=140703),
            "ER(n=35,p=.23,seed=140703)",
        ),
        (
            "BA-140704",
            nx.barabasi_albert_graph(38, 3, seed=140704),
            "BA(n=38,m=3,seed=140704)",
        ),
    ]
    return [
        (name, canonical(g), "fresh_synthetic", "NetworkX " + source)
        for name, g, source in cases
    ]


def require_complete(data, rows, seeds, budgets, modes):
    expected = set(itertools.product([x[0] for x in data], budgets, seeds, modes))
    keys = [(r["graph"], r["budget"], r["seed"], r["mode"]) for r in rows]
    if len(keys) != len(expected) or set(keys) != expected:
        raise ValueError("Incomplete or duplicate experiment matrix")
    if any(not r.get("valid") for r in rows):
        raise ValueError("Failed trials retained in runs.jsonl; no scientific summary")


def cohort_metrics(rows):
    """Descriptive endpoints; totals are size-weighted, graph means are not."""
    groups = {}
    for row in rows:
        groups.setdefault((row["budget"], row["mode"]), []).append(row)
    result = []
    for (budget, mode), group in sorted(groups.items()):
        graph_groups = {}
        for r in group:
            graph_groups.setdefault(r["graph"], []).append(r)
        result.append(
            {
                "budget": budget,
                "mode": mode,
                "runs": len(group),
                "graphs": len(graph_groups),
                "total_kept": sum(r["kept"] for r in group),
                "mean_graph_kept_fraction": st.mean(
                    st.mean(r["kept_fraction"] for r in g)
                    for g in graph_groups.values()
                ),
                "mean_seconds": st.mean(r["seconds"] for r in group),
                "median_seconds": st.median(r["seconds"] for r in group),
                "overruns": sum(r["budget_overrun"] > 0 for r in group),
                "reported_zero_gap": sum(r["gap"] == 0 for r in group),
                "mean_gap_when_reported": st.mean(
                    r["gap"] for r in group if r["gap"] is not None
                )
                if any(r["gap"] is not None for r in group)
                else None,
            }
        )
    return result


def graph_differences(rows, seeds, budgets, modes):
    by = {(r["graph"], r["budget"], r["seed"], r["mode"]): r for r in rows}
    result = []
    for name, budget, mode in itertools.product(
        sorted({r["graph"] for r in rows}), budgets, modes
    ):
        if mode == "kadapt":
            continue
        pairs = [
            (by[name, budget, s, "kadapt"], by[name, budget, s, mode]) for s in seeds
        ]
        result.append(
            {
                "graph": name,
                "budget": budget,
                "comparison": mode,
                "seed_pairs": len(pairs),
                "kadapt_mean_kept": st.mean(a["kept"] for a, b in pairs),
                "reference_mean_kept": st.mean(b["kept"] for a, b in pairs),
                "mean_edge_difference": st.mean(
                    a["kept"] - b["kept"] for a, b in pairs
                ),
                "mean_retention_difference": st.mean(
                    a["kept_fraction"] - b["kept_fraction"] for a, b in pairs
                ),
                "kadapt_mean_seconds": st.mean(a["seconds"] for a, b in pairs),
                "reference_mean_seconds": st.mean(b["seconds"] for a, b in pairs),
            }
        )
    return result


def run_cohort(out, data, seeds, budgets, modes, commit, tree, scope):
    out.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema": "planargraf-r14.07",
        "scope": scope,
        "git_commit": commit,
        "git_tree": tree,
        "python": sys.version,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "networkx": nx.__version__,
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "thread_environment": {
            k: os.environ.get(k)
            for k in (
                "PYTHONHASHSEED",
                "OMP_NUM_THREADS",
                "OPENBLAS_NUM_THREADS",
                "MKL_NUM_THREADS",
            )
        },
        "seeds": list(seeds),
        "budgets": list(budgets),
        "iterations": ITERATIONS,
        "modes": list(modes),
        "order_seed": ORDER_SEED,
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
        "protocol": "serial randomized paired cold-cache trials; nominal soft deadline; actual search elapsed; independent validation outside timer",
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = []
    expected = len(data) * len(seeds) * len(budgets) * len(modes)
    with (out / "runs.jsonl").open("w", encoding="utf-8") as stream:

        def emit(row):
            rows.append(row)
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
            stream.flush()
            if len(rows) % 100 == 0 or len(rows) == expected:
                print(f"{scope}: {len(rows)}/{expected} trials recorded", flush=True)

        execute(data, modes, seeds, budgets, ITERATIONS, emit, order_seed=ORDER_SEED)
    write_csv(out / "runs.csv", rows)
    require_complete(data, rows, seeds, budgets, modes)
    tests = summarize(rows, seeds)
    (out / "paired_statistics.json").write_text(
        json.dumps(tests, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    # Reconstruct every graph and validate all original edge lists, hashes and statistics.
    checked = audit(out, dataset_rows=data)
    if checked != expected:
        raise RuntimeError("Unexpected audit count")
    metrics = cohort_metrics(rows)
    (out / "cohort_metrics.json").write_text(
        json.dumps(metrics, indent=2, allow_nan=False), encoding="utf-8"
    )
    write_csv(
        out / "graph_differences.csv", graph_differences(rows, seeds, budgets, modes)
    )
    return {
        "scope": scope,
        "runs": checked,
        "graphs": len(data),
        "metrics": metrics,
        "tests": tests,
    }


def scientific_report(results, smoke):
    lines = [
        "# R14.07 scientific evidence",
        "",
        "SMOKE ONLY — not the full protocol."
        if smoke
        else "Complete frozen protocol; both cohorts audited.",
        "",
        "Nominal budgets are soft. Actual runtime and retained edges must be interpreted together.",
        "Each graph, not each seed, is a statistical unit. Holm adjustment is within each cohort over all reported tests.",
        "Original cohort includes development graphs; fresh cohort is a small synthetic stress test, not a representative random population.",
        "Zero reported gap is solver/bound evidence, not an independently reconstructed optimality proof.",
        "LDT and Delta are repository adaptations. A nonsignificant result is not proof of equality. No novelty or general superiority claim.",
        "",
    ]
    for c in results:
        lines += [
            "## " + c["scope"],
            f"Audited runs: {c['runs']}; graphs: {c['graphs']}.",
            "",
            "| Budget (s) | Condition | Total retained | Mean graph retention (%) | Mean actual ms | Overruns |",
            "|---:|---|---:|---:|---:|---:|",
        ]
        for r in c["metrics"]:
            lines.append(
                f"| {r['budget']:g} | {r['mode']} | {r['total_kept']} | {100 * r['mean_graph_kept_fraction']:.3f} | {1000 * r['mean_seconds']:.3f} | {r['overruns']}/{r['runs']} |"
            )
        lines += [
            "",
            "Primary quality comparisons (Balanced K-ADAPT minus reference):",
            "| Budget (s) | Reference | Mean difference (pp) | Graph wins/ties/losses | Holm p |",
            "|---:|---|---:|---|---:|",
        ]
        for r in c["tests"]:
            if r["comparison"] in ("ldt", "delta") and r["metric"] == "kept_fraction":
                lines.append(
                    f"| {r['budget']:g} | {r['comparison']} | {100 * r['mean_difference']:.3f} | {r['wins']}/{r['ties']}/{r['losses']} | {r['p_holm']:.6g} |"
                )
        lines += [
            "",
            "All other comparisons, including ablations and elapsed time, are in paired_statistics.json.",
            "",
        ]
    return "\n".join(lines) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True)
    p.add_argument("--smoke", action="store_true")
    a = p.parse_args(argv)
    original = datasets()
    fresh = fresh_datasets()
    if len(original) != 15 or len(fresh) != 4 or len(MODES) != 17:
        raise RuntimeError("Frozen protocol changed")
    if {digest(g) for _, g, _, _ in original} & {digest(g) for _, g, _, _ in fresh}:
        raise RuntimeError("Overlapping cohorts")
    seeds, budgets, modes = SEEDS, BUDGETS, MODES
    if a.smoke:
        original = [r for r in original if r[0] == "K5"]
        fresh = fresh[:1]
        seeds = (0,)
        budgets = (0.25,)
        modes = ("kadapt", "ldt", "delta")
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=Path(__file__).resolve().parents[1], text=True
    ).strip()
    tree = subprocess.check_output(
        ["git", "rev-parse", "HEAD^{tree}"],
        cwd=Path(__file__).resolve().parents[1],
        text=True,
    ).strip()
    if subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        cwd=Path(__file__).resolve().parents[1],
        text=True,
    ).strip():
        p.error("Tracked source must be clean")
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    results = []
    for name, data in [("original", original), ("fresh", fresh)]:
        results.append(
            run_cohort(out / name, data, seeds, budgets, modes, commit, tree, name)
        )
    total = sum(c["runs"] for c in results)
    if total != (6 if a.smoke else 4845):
        raise RuntimeError("Unexpected experiment count")
    (out / "scientific_results.json").write_text(
        json.dumps(
            {
                "smoke": a.smoke,
                "commit": commit,
                "cohorts": results,
                "audited_total": total,
            },
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )
    (out / "scientific_report.md").write_text(
        scientific_report(results, a.smoke), encoding="utf-8"
    )
    print(f"R14.07 AUDIT PASS: {total} actual trials", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
