# R12 — Academic benchmark protocol

Run from the repository root:

```bash
python benchmarks/academic_benchmark.py --output results/r12-smoke --graph K5 --seeds 42 --budgets 0.25 --modes kadapt,greedy,ldt,delta
python benchmarks/academic_benchmark.py --output results/r12-full --incremental
```

The default design has 15 graphs, five seeds, three budgets and 17 conditions (3,825 runs). It may take hours. Output directories must not already exist. The CLI returns nonzero if any actual run fails and retains the raw failure rows.

## Data and fairness

Karate club, Southern Women and Florentine marriage networks are real historical social/affiliation networks shipped with NetworkX; Les Miserables is a literary co-occurrence network, not an observed social network. Reference graphs and ER/BA synthetic families are explicitly tagged. We compare unweighted topology only. Graph hashes, sources, version and runtime environment are in manifest.json. Optional --external-manifest reads an offline JSON array of {name,path,format,source} entries (GraphML or plain unweighted edge list); file and normalized graph hashes are recorded. This is not a published MPS benchmark corpus or a representative sample of all graphs.

All cold runs are serial and use the same canonical graph, nominal soft search deadline, seed and iteration setting per paired cell. Condition order is seeded and randomized. Greedy is the repository's budgeted Kuratowski greedy policy; LDT and Delta are repository adaptations, not author implementations. Deterministic methods ignore the search seed. Iteration semantics differ. No HTTP, drawing or geometry time in search measurement; mandatory solver validation counts in measured search, additional independent planarity/edge-subset validation is timed separately. Oracle counts are top-level calls, not internal counterexample extraction operations. Actual elapsed time and budget overrun are reported, not forced equal. All cold runs disable cross-run block cache. Incremental warm/cold edit-sequence runs are separate and not pooled with cold inference.

## Ablation and statistics

Each without_* condition disables exactly the named existing switch relative to balanced K-ADAPT. memory disables certificate prefilter, not learning; cache disables oracle memo reads, not all memory; ldt affects baseline and adaptive LDT. Baselines disables the initial portfolio. Adaptive controller decisions may consequently change. No claim of isolated causal contribution or speedup. Incremental experiment has separate warm/cold sequence records; it is not a standalone statistical proof.

Raw runs.jsonl and runs.csv contain every run; paired_statistics.json uses graph-level mean differences across complete seed pairs, so five runs on one graph do not count as five independent graphs. Missing or failed graph pairs are listed. Positive differences favor K-ADAPT (more retained fraction or lower time). Report mean/median, graph-level wins/ties/losses, graph bootstrap percentile interval (2,000 samples, descriptive), two-sided paired sign-flip p (exact up to 16 graphs, seeded Monte Carlo thereafter), Holm adjustment over all reported budget/condition/metric tests. The sign-flip test assumes symmetry under the null, and graph independence/generalizability is limited by curated dataset selection. Intervals are not multiplicity-adjusted. Do not infer scientific superiority from smoke runs or p-values alone; report effect sizes, raw rows, failures and actual budgets. No measured results are bundled as R12 claims.

Existing benchmarks/benchmark_kadapt.py and CSV are historical exploratory results, not R12 measurements.
