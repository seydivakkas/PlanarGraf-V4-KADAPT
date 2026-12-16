# R14.1 — Performance diagnosis (not a production policy change)

Base main f4da7f2500032b1dc4af18d665907f498adffadf. Evidence: PR #13 workflow 49765283811, artifact 16982138443, 510 valid trials. Les Misérables has 77 vertices, 254 edges, 21 biconnected blocks; 54 vertices / 227 edges in largest block; remaining 27 edges in planar blocks. At 0.25 s, seeds 0/1: K-ADAPT 80/80, LDT 143/143, Delta 157/156. All K-ADAPT ablations on this graph retain 80 edges. Balanced has one witness, no MILP calls.

## Observed local diagnosis

Portable source used for local measurements: kadapt.py Git blob c2123f6c3108b3e414ad2f7f58a29f08ef751e19, arastirma.py ddd22ab2b1133c1a80b7571a8f10f5b790c72df4, academic_benchmark.py a222cc1976e176dc05470286e00947f4e2decdcd match main. Python 3.13 / NetworkX 3.6.1 (different host from CI). These are exploratory local measurements, not same-host formal benchmarks.

- Allocation: largest block 89.37% of edges receives 1/21 remaining time, theoretical 11.9 ms of 250 ms before overhead. Portfolio receives 45% then four shares. Three lightweight local diagnostic runs recorded 4.11, 4.80, 4.69 ms allocated to its portfolio and 80 retained edges; zero adaptive operator calls in each.
- Witness extraction: five public boolean checks on largest block took 0.429, 0.195, 0.216, 0.264, 0.181 ms; five counterexample checks 99.563, 105.359, 123.875, 98.120, 99.661 ms. Median ~0.216 vs ~99.661 ms. A cProfile 0.25 s run used 316.65 ms overall, 294 ms in get_counterexample (inclusive, not additive), 24 top-level checks and 264 recursive check_planarity calls. One expensive call can consume the block allocation. Profiling changes deadlines and outcomes.
- Unprofiled local retained edges, seeds 0/1/2 at .25 s: K-ADAPT 80/80/80, LDT 113/136/143, Delta 160/161/148. At 1 s: K-ADAPT 101/94/101, LDT 158/158/158, Delta 164/164/164.
- Diagnostic isolation: largest block alone with full .25 s, then adding the 27 planar exterior edges, produced 111/111/111 edges (357.6/328.9/333.81 ms, all over nominal budget). At 1 s it produced 138/137/141 (1048.7/1065.07/1034.32 ms), 4–5 adaptive calls. This is a counterfactual, not a deployed policy or fair speed comparison.

## Profiler

```bash
python benchmarks/performance_profiler.py --output results/r14-local --historic-zip v5-benchmark-evidence.zip
python -m pstats results/r14-local/budget-0.prof
```

The JSON has actual unprofiled paired solver trials, lightweight diagnostic public oracle counts/times and portfolio allocations, optional cProfile captures (separate runs), biconnected topology, isolated block experiment, witness probes and historical artifact provenance. All reported candidates are independently validated. No fabricated timings or timing assertions. The scoped wrappers call real functions; single-threaded diagnostic only, not for server use. Inclusive cProfile times overlap; do not sum them. The wrappers do not capture every internal NetworkX call; use cProfile for nested work. The isolated-block experiment is skipped when the exterior is nonplanar. Raw local measurements depend on host/load/versions and soft deadline behavior.

## Next experiments (not implemented here)

R14.2 preclassify planar blocks; allocate only to nonplanar blocks, with edge/size-aware weights and a minimum floor. Compare equal vs weighted allocation with the same original graph and budget. R14.3 gate expensive witness extraction by remaining budget, preserve boolean-first feasible completion and learn certificates only when justified; keep correctness/upper bounds. R14.4 optimize portfolio allocation, then investigate controller reward only after adaptive operators actually run. Evaluate 0.25/1/3 s, same host, randomized paired repetitions and record quality, actual time, internal planarity costs and budget overrun. No superiority claim or release.
