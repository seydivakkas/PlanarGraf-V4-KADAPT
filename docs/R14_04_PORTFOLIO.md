# R14.04 — Adaptive baseline portfolio
Base 5de7f18a339515b58321612abed1bee4d0143004. PR #16 10/10 PASS. Independently audited artifact 16999708022 (510 valid, 32 comparisons) and 16999722807 (24 valid paired runs). Balanced 1340 retained vs Delta 1379 and LDT 1364; 18/30 Balanced overruns. Les Miserables 133/133 at 0.25 s, Delta 164/164. Witness comparison: 111 -> 133 at 0.25 s; 142 -> 158.5 at 1 s. No statistically significant edge-quality superiority.

## Policy
Keep the initial 45% share unchanged. Fixed is historical LDT, Delta, multistart, greedy equal remaining shares. Adaptive explores enabled methods with a weighted ~55% of initial portfolio time, then prioritizes measured feasible candidate quality above initial incumbent plus marginal gain per normalized elapsed cost. Prior weights 1.3, 1.2 or 1.5 (Delta for >=80 edges), .65, .4 are heuristic motivated by diagnostic observations, not tuned on a held-out set. At most two calls per enabled method; exploit can give a longer continuous slice. No transfer of learned weights between graphs. Retain only independently verified candidates; no bound changes. Greedy fallback does not count as new quality. Existing mandatory validation and in-flight oracle calls may exceed slices. Historical R14.02/03 comparator scripts pin fixed portfolio.

## Real experiments
```bash
python benchmarks/portfolio_benchmark.py --output results/r14-portfolio --budgets 0.25,1,3 --seeds 0,1,2
```
Default 72 trials (four graphs); CI 32 trials (Les Miserables, karate, K5+K3,3, ER-11). Same graph, seed, iteration cap, nominal budget, weighted block and budgeted witness policies. Cold cache, serial randomized pair order, independent planarity verification. Raw edge lists, method observations, baseline and final quality, actual elapsed and overruns, paired summary. This is exploratory, not superiority proof or identical actual wall time. No release.
