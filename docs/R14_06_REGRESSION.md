# R14.06 — Performance regression protocol
Base 032e866dd95af830199b335ca615ad9f14680790. PR #18 audit: 510 valid, 32 statistical comparisons; balanced 1376, Delta 1379, LDT 1366 (0.25 s, two seeds, 15 graphs), 18/30 balanced overruns. Controller comparison 32 valid trials, 1298 -> 1333 retained, 52 -> 5 MILP calls; no general quality superiority claim.

## Design
R13_exact executes actual tracked-clean commit f4da7f2500032b1dc4af18d665907f498adffadf. R13_policy uses the current code with equal/eager/fixed/legacy; this is not byte-identical historical code. Then cumulatively enable weighted blocks, budgeted witnesses, adaptive portfolio, contextual controller. LDT and Delta current references also run. All conditions isolated serial subprocesses, fixed hash seed and thread environment, same canonical input and nominal deadline, imports outside timer, cold cache. Actual elapsed and overruns are reported; no hard deadline. New held-out synthetic graph instances WS/RR/ER/DGM were not used in prior tuning; not representative of all graphs. Two development graphs reported separately. Default six graphs, three budgets, three seeds, eight conditions = 432 final trials, plus 90 separate instrumented checkpoint runs. CI four graphs, two budgets, two seeds = 128 final and 40 checkpoint trials.

## Anytime and Pareto
Optional observer collects globally feasible forest + verified block incumbent improvements (baseline, initial repair, operator, completion, final). Block independence means their union is planar. Every recorded edge set is independently checked after timer. Trace runs are separate because instrumentation changes runtime. Checkpoints are discrete, not continuous, no invented values before first or after final. Exact historical source has final trials only, not instrumented. Pareto front uses actual elapsed and retained edges within graph/seed; budget points are independent runs, not an anytime trajectory. Output JSONL contains raw edges, manifests, summaries, Pareto and sampled curves. Correctness, completeness and monotone checkpoints are hard gates; performance deltas and overruns are descriptive, not flaky CI thresholds. No release.

```bash
git worktree add --detach ../r13-reference f4da7f2500032b1dc4af18d665907f498adffadf
python benchmarks/performance_regression.py --r13-source ../r13-reference --output results/r14-regression
```
