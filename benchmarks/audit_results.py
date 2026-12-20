"""Fail closed on incomplete or inconsistent benchmark output."""

import argparse
import hashlib
import itertools
import json
import math
from pathlib import Path

import networkx as nx

if __package__:
    from .academic_benchmark import datasets, digest, es, graph, summarize
else:
    from academic_benchmark import datasets, digest, es, graph, summarize


def audit(path, dataset_rows=None):
    p = Path(path)
    manifest = json.loads((p / "manifest.json").read_text(encoding="utf-8"))
    rows = [
        json.loads(line)
        for line in (p / "runs.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    graphs = {
        name: g
        for name, g, _, _ in (datasets() if dataset_rows is None else dataset_rows)
    }
    expected = set(
        itertools.product(
            [d["name"] for d in manifest["datasets"]],
            manifest["budgets"],
            manifest["seeds"],
            manifest["modes"],
        )
    )
    seen = set()
    for d in manifest["datasets"]:
        g = graphs[d["name"]]
        if d["sha256"] != digest(g):
            raise ValueError("Dataset hash mismatch")
    for r in rows:
        k = (r["graph"], r["budget"], r["seed"], r["mode"])
        if k not in expected or k in seen or not r["valid"]:
            raise ValueError("Invalid/duplicate/unexpected run: " + str(k))
        seen.add(k)
        g = graphs[r["graph"]]
        kept = frozenset(map(tuple, r["kept_edges"]))
        if len(kept) != len(r["kept_edges"]):
            raise ValueError("Duplicate kept edge")
        if r["graph_sha256"] != digest(g) or r["n"] != len(g) or r["m"] != len(g.edges):
            raise ValueError("Input mismatch")
        if (
            not kept <= es(g)
            or len(kept) != r["kept"]
            or r["removed"] + r["kept"] != len(g.edges)
        ):
            raise ValueError("Edge mismatch")
        if (
            hashlib.sha256(json.dumps(sorted(kept)).encode()).hexdigest()
            != r["kept_sha256"]
        ):
            raise ValueError("Result hash mismatch")
        candidate = graph(g, kept)
        if nx.number_connected_components(g) != nx.number_connected_components(
            candidate
        ):
            raise ValueError("Component partition changed")
        if not nx.check_planarity(candidate)[0]:
            raise ValueError("Nonplanar result")
        if abs(r["kept_fraction"] - len(kept) / max(1, len(g.edges))) > 1e-12:
            raise ValueError("Fraction mismatch")
        if r["gap"] != (None if r["upper"] is None else r["upper"] - len(kept)):
            raise ValueError("Gap mismatch")
        if r["upper"] is not None and not r["kept"] <= r["upper"] <= r["m"]:
            raise ValueError("Bound mismatch")
        for field in ("seconds", "verification_seconds", "budget_overrun"):
            if not math.isfinite(r[field]) or r[field] < 0:
                raise ValueError("Invalid measurement")
        if abs(r["budget_overrun"] - max(0.0, r["seconds"] - r["budget"])) > 1e-9:
            raise ValueError("Overrun mismatch")
    if seen != expected:
        raise ValueError("Missing runs")
    saved = json.loads((p / "paired_statistics.json").read_text(encoding="utf-8"))
    if saved != summarize(rows, manifest["seeds"]):
        raise ValueError("Statistics mismatch")
    print(
        f"AUDIT PASS: {len(rows)} complete, independently planar results; {len(saved)} statistical comparisons"
    )
    return len(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output")
    a = p.parse_args()
    audit(a.output)
