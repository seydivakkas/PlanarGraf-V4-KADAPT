# V5 release acceptance

Version 5.0.0; research algorithm K-ADAPT V2. This is a release candidate, not a published release. Repository name and API mode names remain compatible. R01–R12 modules remain integrated.

## Observed R12 evidence

PR #12 benchmark workflow 49762957783, artifact 16981329507: 20/20 valid runs, zero failures; K5 all five modes retain nine edges. Karate (78 edges, 0.25 s budget, seeds 0/1): Delta 69/70, LDT 68/68, K-ADAPT 38/38, without hitting_set 38/38, greedy 33/33. No superiority claim. These are historical PR smoke results, not V5 results. Startup audit found witness extraction before baseline portfolio and a deletion phase able to consume the remaining search time. R13 defers witness extraction, prioritizes LDT/Delta with cheap boolean checks, and caps initial deletion phase. Changes need actual measurements.

## Acceptance

- Existing six Python gates, browser and benchmark smoke remain.
- V5 benchmark audit: 15 built-in graphs × 2 seeds × 17 conditions × 0.25 s = 510 actual runs. Each retained edge list is independently rechecked for input membership, planarity, counts and hash; paired statistics recomputed. Full 3,825-run research protocol is available via manual workflow input, not assumed executed. External manifest is not supported by the release audit (built-in dataset scope).
- Windows PR gate builds PyInstaller standalone EXE and launches it, exercises version endpoint, research HTML, K6 K-ADAPT/custom hybrid and verifies integration fields; extracts the portable archive and repeats the checks. SHA256SUMS and packages uploaded as CI artifacts. Python installation is required for the portable archive, not the EXE. No signing certificate provided; SmartScreen may warn.
- No release/tag is created on PR or main push. A matching version tag builds package and creates a draft release only; human review is needed to publish. Review all CI gates and benchmark evidence before tagging. Full experiment is not a requirement to claim functionality but is required before general performance conclusions.

## Remaining scientific limitations

Soft deadlines, numerical MILP evidence, curated graphs and independent research algorithm adaptations. No assertion of general speed/quality superiority, exact global optimum on all inputs, or complete dynamic planarity data structure. UI uses actual data, not fabricated measurements.
