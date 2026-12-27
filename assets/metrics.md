# Metrics ledger

## Primary observed metric

**CoT seed 42 complete-case accuracy: 74/99 = 74.7475%.**  
Benchmark response coverage: 99/100 = 99.0%. One puzzle was unattempted after an API error. It is missing, not a solver failure.

Wilson 95% descriptive interval: **65.38%–82.27%**. It is not an interval across random seeds. Only seed 42 has observations.

## Classification of completed responses

| Validator outcome | Count | Share of 99 completed |
|---|---:|---:|
| `invalid_expression` | 2 | 2.02% |
| `no_expression` | 14 | 14.14% |
| `number_usage_mismatch` | 9 | 9.09% |
| `valid` | 74 | 74.75% |

## Exact benchmark feasibility

The auxiliary exact oracle found a valid witness for all 100 of 100 benchmark puzzles. The witnesses are included in `problem_results.csv`. This checks that all benchmark rows are solvable under the game rules; it is not an LLM accuracy metric.

## Runtime and usage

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

## Missing-data and denominator reconciliation

`results/cot.json` records 74/100 = 74.0% (planned 100-problem denominator). `results/comparison.json` records 74/99 = 74.747...% (completed-response denominator). The report uses 74/99 for observed solver success and separately reports 99% response coverage. On a benchmark-wide denominator with the missing value unknown, the possible rate is 74%–75%; that bound is not an observed estimate.

ToT-BFS breadth 5 and breadth 1/3/5 ablation: **not measured**. Their success rates are `null`/N/A, not zero.

## Integrity checks

- Benchmark rows and rank sequence: passed
- Attempt to benchmark alignment: passed (99/99)
- Independent expression revalidation: passed (99/99)
- Stored solved labels: passed
- Stored reason labels: passed
- Exact oracle witnesses: passed (100/100)
- Tot is unmeasured not zero performance: True
