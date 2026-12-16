# R14.02 — Complexity-aware block budget

PR #14 profiler artifact 16982747968 (SHA256 2fa5b172c929182b1841647f0fe2332df4c7578a572e9f0d6d6f31992549cf39) confirms: Les Misérables 21 blocks, 20 planar, largest 227/254 edges. Portfolio allocation 4.719 ms; median boolean 0.310 ms vs witness 117.687 ms; no adaptive operator calls. Unprofiled seed 0 at 0.25 s: equal policy retained 80, LDT 144, Delta 154. Isolation retained 111 but took 328 ms.

## Policy

- Identical cached optimal blocks: no search; retain cached evidence and final global verification.
- Preclassify other blocks using simple-graph fact n<=4 or a real boolean oracle. Planar originals retain every edge and receive zero search allocation.
- Nonplanar weight = m + 2*max(0,m-(3n-6)), minimum 1. Recompute available time at block entry, distribute proportionally among remaining weights. A block gets no more than remaining nominal time. All classification overhead consumes original deadline. No hard wall-clock guarantee: mandatory validation and an in-flight oracle may overrun.
- Preserve old equal policy for controlled comparisons. No witness extraction, portfolio or controller policy change.
- Report per-block classification, weight, allocated and actual seconds (including postprocessing); zero-weight blocks still have bookkeeping costs. Preclassification counts included in global oracle counters. Existing cache and bounds remain valid; final combined graph checked independently.

## Run experiment

```bash
python benchmarks/block_budget_benchmark.py --output results/r14-budget-full --budgets 0.25,1,3 --seeds 0,1,2
```

Default: four graphs, three budgets, three seeds, two policies = 72 trials. CI: three graphs, two budgets, two seeds, two policies = 24 trials. Serial, randomized paired order, cold cache, identical strategy and iterations; no profiler, drawing or HTTP in measured time. Every result validated independently outside timer; raw retained edges, manifest and paired descriptive statistics saved. This isolates scheduling-policy package (classification plus weighting), not their individual effects. No timing threshold or superiority requirement in CI. Full research matrix and same-host replication needed before general conclusions. No release.
