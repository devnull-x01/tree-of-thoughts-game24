# Metrics ledger

## CoT results by seed

| Seed | Valid / completed | Complete-case rate | Coverage |
|---:|---:|---:|---:|
| 42 | 74/99 | 74.75% | 99.0% |
| 1234 | 69/100 | 69.00% | 100.0% |
| 2026 | — | — | 0.0% |

Cross-seed mean and SD are not reported because the saved seed records have different benchmark hashes; see `metrics.json` and the report's provenance caveat. Seed 42 Wilson 95% interval: **65.38%–82.27%**; it is not an interval across random seeds.

## Seed-42 outcome classification

| Validator outcome | Count | Share of 99 completed |
|---|---:|---:|
| `invalid_expression` | 2 | 2.02% |
| `no_expression` | 14 | 14.14% |
| `number_usage_mismatch` | 9 | 9.09% |
| `valid` | 74 | 74.75% |

## Exact benchmark feasibility

The auxiliary exact oracle found a valid witness for all 100 of 100 benchmark puzzles. The witnesses are included in `problem_results.csv`. This checks that all benchmark rows are solvable under the game rules; it is not an LLM accuracy metric.

## Runtime and usage (seed 42)

| Quantity | Value |
|---|---:|
| Row-level duration sum | 913.938 s |
| Runner elapsed time (includes overhead) | 948.617 s |
| Mean / median row duration | 9.232 / 7.437 s |
| Prompt tokens | 12,375 |
| Completion tokens | 119,330 |
| Estimated input cost | $0.004084 |
| Estimated output cost | $0.084724 |
| Estimated total cost | **$0.088808** |

Cost estimate uses rates saved in the run metadata; actual provider billing is not verified.

Across both observed CoT seeds: 24,875 prompt tokens, 226,761 completion tokens, and estimated cost $0.16921.

## Missing-data and denominator reconciliation

For CoT seed 42, `results/cot.json` has 74/100 by the planned denominator and 74/99 among completed responses. The unattempted puzzle outcome is unknown; the benchmark-wide proportion is bounded from 74% to 75%. Seed 1234 is complete at 69/100. Seed 2026 has no observations.

The ToT breadth-5 attempt stopped at HTTP 429 before any completed response. Breadth ablation was not run. Both remain unmeasured, not zero.

## Integrity checks

- Benchmark rows and rank sequence: passed
- Attempt to benchmark alignment: passed (199/199 across observed CoT seeds)
- Independent expression revalidation: passed (199/199 across observed CoT seeds)
- Stored solved labels: passed
- Stored reason labels: passed
- Exact oracle witnesses: passed (100/100)
- Tot is unmeasured not zero performance: True
- Observed cot benchmark hashes match: False
