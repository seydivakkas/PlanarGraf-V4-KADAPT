# R14.07 — Frozen academic benchmark
Baseline main: edef866752808809cfca27c074fdaddc10e22384. No production solver changes in R14.07. No release/tag.

## Prior evidence
PR #19 (head f52fbcdbad817de041dd716e69aaee9439db9079) CI 10/10 PASS. Regression artifact 17003671829 SHA256 bc947e34bf538fb82f90d02ec2d86d26e7657efe49ee2da32d2f472e2b5d83c3 independently verified: 128 final trials, 40 trace trials and 180 real checkpoints. At .25 s, fresh-to-R14.06 synthetic validation graphs: R13 exact 238, R14.05 259, LDT 264, Delta 250 total edges; at 1 s R13/R14.05 both 266. Development graphs .25 s: R13 282, R14.05 413, LDT 408, Delta 430. No overall quality/time superiority claim. These are prior observations, not R14.07 results.

## Frozen protocol
- Original 15 graphs × 5 seeds (0–4) × budgets .25/1/3 seconds × 17 existing conditions = 3825 actual trials.
- Fresh synthetic cohort: WS-140701, RR-140702, ER-140703, BA-140704, frozen parameters in source. These specific graphs were not measured in R14.01–06. 4 × 5 × 3 × 17 = 1020 extra trials. Separate inference; do not pool with original cohort or with the previous R14.06 validation graphs.
- Same serial host, same dependencies, fixed Python hash seed and one-thread numerical-library settings, cold cache, randomized paired condition order. Actual durations and overrun retained. Iteration semantics differ; nominal budget is soft.
- Original reference/LDT/Delta adaptations and ablation switch meanings unchanged. No new algorithm tuning based on fresh cohort. Incremental edit experiment is separate and not part of 3825.
- Complete-cell and independent planarity/hash/bound consistency audit; failed rows retained, no completed scientific report if audit fails. Audits check bounds for consistency, not independently prove every bound.
- 96 paired tests per cohort (3 budgets × 16 comparisons × 2 metrics), graph-level paired seed averages, exact sign-flip p and within-cohort Holm; bootstrap intervals descriptive. Four fresh graphs have minimum possible two-sided exact sign-flip p of 0.125 with all nonzero same-sign differences. Low power; no equivalence or general superiority conclusion from nonsignificance. Primary quality contrasts Balanced vs LDT/Delta, all other contrasts exploratory. Report total retained, graph-weighted retention, actual time, overruns and reported gaps.
- Full research workflow is separate from standard ten gates; runs on PR changes to research workflow/driver or manual dispatch, not on every main push. Raw evidence uploaded even on failed run. Full experiment is not assumed complete until artifact audit succeeds.

Run locally from tracked-clean checkout:
```bash
PYTHONHASHSEED=0 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 python benchmarks/full_academic_protocol.py --output results/r14-full
```
Use the same environment with `--smoke` for six actual trials only. Output directories must not exist. No mock timings or results.
