# R14.05 — Context-aware controller
Base 368946bb2de7a8271aad679d591e1a17fe57f435. PR #17 CI 10/10 PASS. Downloaded artifact 17000162024: 510 independently validated trials, 32 reproduced comparisons, Balanced 1350 vs Delta 1379 and LDT 1365; 18/30 overruns, no significant quality advantage. Artifact 16999234914: 32 paired portfolio runs, fixed 1148 vs adaptive 1171, 5 wins/9 ties/2 losses.

## Exploratory telemetry
Local portable source controller, kadapt and portfolio benchmark Git blob hashes match main. Sixteen legacy runs (Les Miserables, karate, ER-11, BA-11; .25/1 s; seeds 0/1) independently planar: batch 54 calls +17 edges; exchange 48 +5; destroy-repair 50 +6; hitting set 54 +0 edges/+3 bound tightening/20 certificates; guided delta 53 and multi-exchange 51 no edge gain; local/global ILP 84 MILP calls, no edge/bound gain. These are host-specific training/diagnostic observations, not general operator rankings.

## Policy
Contextual controller starts with cheap productive operator priors, uses a bounded reward and EMA plus exploration. Bound reward weight 1.1 when gap <=5% of original block edges, otherwise .45; certificate weight .12 for fewer than three known certificates otherwise .03. Stagnation after three non-improving steps boosts escape methods; two consecutive zero-contribution calls temporarily cool down an operator for three selections. If all eligible methods cool down, search ends and existing completion runs. ILP admission requires known certificates and remaining estimated minimum time; cumulative cap 20% of controller-stage budget for balanced, 55% exact, zero fast. Actual calls may overrun; no hard guarantee. All existing feasibility checks and mathematical bounds unchanged. Prior and constants heuristic, not optimized on held-out data. Legacy comparator retained and previous experiments pinned to legacy.

## Experiments
```bash
python benchmarks/controller_benchmark.py --output results/r14-controller --graph les_miserables --graph karate --graph ER-11 --graph BA-11 --budgets 0.25,1,3 --seeds 0,1,2
```
32 CI trials (4 graphs, 2 budgets, 2 seeds, 2 policies); fixed weighted blocks, budgeted witness and adaptive portfolio. Randomized serial pairs, cold cache; actual independently verified edges and bounds, full operator and controller summaries, decision trace, baseline/final retained edges, ILP time and overruns. No timing thresholds, no superiority claim. Local observations and test graphs overlap; later held-out benchmark required. No release.
