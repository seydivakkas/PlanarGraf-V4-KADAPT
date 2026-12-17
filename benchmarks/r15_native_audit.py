import json, sys, itertools, statistics as st
from pathlib import Path
from scipy.stats import binomtest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmarks.r15_native import cohort, MODES, CAP, nx, edges


def at(v, t):
    if v["ns"] <= t:
        return len(v["final"])
    return next((len(e) for ns, e in reversed(v["trace"]) if ns <= t), 0)


def stats(d):
    w = sum(x > 0 for x in d)
    l = sum(x < 0 for x in d)
    return [w, len(d) - w - l, l]


def audit(rows):
    data = dict(cohort())
    todo = set(itertools.product(data, range(5)))
    count = 0
    for r in rows:
        todo.remove((r["name"], r["seed"]))
        g = data[r["name"]]
        if set(r["runs"]) != set(MODES):
            raise ValueError("methods")
        for v in r["runs"].values():
            last = kept = -1
            for t, e in v["trace"] + [[v["ns"], v["final"]]]:
                h = nx.Graph()
                h.add_nodes_from(g)
                h.add_edges_from(e)
                if not (
                    0 <= t <= v["ns"]
                    and t >= last
                    and kept <= len(h.edges) == len(e)
                    and edges(h) <= edges(g)
                    and nx.check_planarity(h)[0]
                ):
                    raise ValueError(r["name"])
                last, kept = t, len(e)
                count += 1
    if todo:
        raise ValueError("missing")
    a = [r["runs"] for r in rows]
    print("records", count)
    for m in MODES:
        print(
            m,
            st.mean(r[m]["ns"] for r in a) / 1e6,
            sum(len(r[m]["final"]) for r in a),
            sum(r[m]["ns"] > CAP for r in a),
        )
    for mode in ("strict", "actual", "fixed", "fixed_trace", "seed_strict"):
        diffs = {n: [] for n in data}
        totals = [0, 0]
        for row in rows:
            r = row["runs"]
            t = r["delta"]["ns"]
            if mode != "actual":
                t = CAP if mode.startswith("fixed") else min(CAP, t)
            x = at(r["seed" if mode == "seed_strict" else "D"], t)
            y = (
                at(r["delta_trace"], CAP)
                if mode == "fixed_trace"
                else len(r["delta"]["final"])
            )
            if not x or not y:
                print("missing scored zero", mode, row["name"], row["seed"], x, y)
            totals[0] += x
            totals[1] += y
            diffs[row["name"]].append(x - y)
        w, t, l = stats([sum(v) for v in diffs.values()])
        print(
            mode,
            totals,
            stats(sum(diffs.values(), [])),
            [w, t, l],
            binomtest(w, w + l).pvalue if w + l else 1,
        )
        if mode == "strict":
            print({n: sum(v) for n, v in diffs.items()})
    print(
        "completed strict wins",
        sum(
            r["D"]["ns"] <= min(CAP, r["delta"]["ns"])
            and len(r["D"]["final"]) > len(r["delta"]["final"])
            for r in a
        ),
    )
    print("gain", sum(len(r["D"]["final"]) - r["D"]["meta"]["seed_kept"] for r in a))


if __name__ == "__main__":
    audit(list(map(json.loads, open(sys.argv[1]))))
