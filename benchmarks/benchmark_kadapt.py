"""Small exploratory paired benchmark. No claim of statistical superiority."""
from pathlib import Path
import csv
import sys
import networkx as nx

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sunucu import solve
from algoritma import ornek
from kadapt import clear_cache


def main():
    graphs = [
        (n, ornek(n)) for n in ['K5', 'K3,3', 'K6', 'K5 + K3,3']
    ] + [
        (f'ER12-{s}', nx.relabel_nodes(nx.gnp_random_graph(12, 0.5, seed=s), str))
        for s in range(3)
    ]
    rows = []
    for name, g in graphs:
        for mode in ('greedy', 'ldt', 'delta', 'delta_ilp', 'kadapt'):
            clear_cache()
            r = solve(dict(
                nodes=list(g),
                edges=list(g.edges),
                mode=mode,
                budget=1,
                iterations=20,
                reuse=False,
                optimize=False,
            ))
            rows.append(dict(
                graph=name,
                mode=mode,
                n=len(g),
                m=len(g.edges),
                kept=len(r['final_edges']),
                removed=len(r['removed']),
                upper=r['bound'],
                seconds=r['elapsed'],
                geometry_verified=r['geometry_verified'],
                budget_seconds=1,
            ))
    out_csv = Path(__file__).resolve().parent / 'benchmark_kadapt.csv'
    with open(out_csv, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f'{len(rows)} gerçek ölçüm kaydedildi: {out_csv}')


if __name__ == '__main__':
    main()
