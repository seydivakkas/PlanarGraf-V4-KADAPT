"""Audit R15.08 and compute paired, graph-clustered results."""

import json, itertools, sys, statistics as st
from pathlib import Path
from collections import Counter
import numpy as np
from scipy.stats import binomtest
import rustworkx as rx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmarks.r15_wall import cohort, MODES, BUDGETS, verify, nx


def cut(v, t):
    if v["ns"] <= t:
        return len(v["final"])
    return next((len(e) for ns, e in reversed(v["trace"]) if ns <= t), None)


def dominates(x, y):
    return (
        x["ns"] <= y["ns"]
        and len(x["final"]) >= len(y["final"])
        and (x["ns"] < y["ns"] or len(x["final"]) > len(y["final"]))
    )


def holm(ps):
    out = [0] * len(ps)
    top = 0
    for i, j in enumerate(sorted(range(len(ps)), key=ps.__getitem__)):
        top = max(top, min(1, ps[j] * (len(ps) - i)))
        out[j] = top
    return out


def audit(rows):
    data = dict(cohort())
    todo = set(itertools.product(data, BUDGETS, range(3)))
    count = 0
    for r in rows:
        todo.remove((r["name"], r["ms"], r["seed"]))
        g = data[r["name"]]
        ids = {x: i for i, x in enumerate(g)}
        if set(r["runs"]) != set(MODES):
            raise ValueError("methods")
        for v in r["runs"].values():
            last = kept = -1
            for t, e in v["trace"] + [[v["ns"], v["final"]]]:
                h = rx.PyGraph(multigraph=False)
                h.add_nodes_from(list(g))
                h.add_edges_from_no_data([(ids[x], ids[y]) for x, y in e])
                if not (
                    0 <= t <= v["ns"]
                    and last <= t
                    and kept <= len(e) == h.num_edges()
                    and all(g.has_edge(*a) for a in e)
                    and rx.is_planar(h)
                ):
                    raise ValueError((r["name"], r["ms"], t))
                last, kept = t, len(e)
                count += 1
        if r["cert"]["status"] != "timeout":
            h = nx.Graph()
            h.add_nodes_from(g)
            h.add_edges_from(r["runs"]["v7"]["final"])
            verify(g, h, r["cert"])
    if todo:
        raise ValueError("incomplete")
    return count


def compare(rows, ref):
    result = []
    for b in BUDGETS:
        a = [r for r in rows if r["ms"] == b]
        for m in MODES:
            pairs = []
            for r in a:
                x, y = r["runs"][m], r["runs"][ref]
                k = cut(x, y["ns"])
                if k is not None:
                    pairs.append((r["name"], k, len(y["final"])))
            diffs = [x - y for _, x, y in pairs]
            result.append(
                dict(
                    ms=b,
                    mode=m,
                    n=len(diffs),
                    kept=sum(x for _, x, y in pairs),
                    reference=sum(y for _, x, y in pairs),
                    wtl=[
                        sum(d > 0 for d in diffs),
                        diffs.count(0),
                        sum(d < 0 for d in diffs),
                    ],
                    mean_ms=st.mean(r["runs"][m]["ns"] for r in a) / 1e6,
                    overruns=sum(r["runs"][m]["ns"] > b * 1e6 for r in a),
                    dominates=sum(dominates(r["runs"][m], r["runs"][ref]) for r in a),
                    dominated=sum(dominates(r["runs"][ref], r["runs"][m]) for r in a),
                    frontier=sum(
                        not any(dominates(v, r["runs"][m]) for v in r["runs"].values())
                        for r in a
                    ),
                )
            )
            if m == "B":
                graph = {
                    n: [x - y for name, x, y in pairs if name == n] for n, g in cohort()
                }
                d = [st.mean(v) for v in graph.values() if len(v) == 3]
                w = sum(x > 0 for x in d)
                l = sum(x < 0 for x in d)
                p = binomtest(w, w + l).pvalue if w + l else 1
                ci = (
                    np.quantile(
                        np.random.default_rng(1508)
                        .choice(d, (10000, len(d)))
                        .mean(axis=1),
                        [0.025, 0.975],
                    ).tolist()
                    if d
                    else []
                )
                result[-1].update(graph_wtl=[w, d.count(0), l], p=p, ci=ci, graph=graph)
    tests = [r for r in result if r["mode"] == "B"]
    for r, p in zip(tests, holm([r["p"] for r in tests])):
        r["holm"] = p
    return result


if __name__ == "__main__":
    rows = list(map(json.loads, open(sys.argv[1])))
    print(
        json.dumps(
            dict(
                validated=audit(rows),
                proof=Counter(r["cert"]["status"] for r in rows),
                proof_ms=st.mean(r["proof_ns"] for r in rows) / 1e6,
                **{m: compare(rows, m) for m in ("delta", "native_delta")}
            ),
            indent=2,
        )
    )
