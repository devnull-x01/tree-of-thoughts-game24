# Game of 24: CoT vs. ToT-BFS — report-ready evidence

## Executive summary

This repository implements a partial reproduction of Yao et al. (2023), comparing a one-response chain-of-thought (CoT) solver with a Tree-of-Thoughts breadth-first search (ToT-BFS) solver on Game of 24. The available empirical record contains **74 independently verified solutions from 99 completed CoT responses** on a 100-puzzle benchmark (seed 42). The observed complete-case rate is **74.75%**; response coverage is **99.0%**. One request ended with HTTP 429 before producing a solver response. **ToT-BFS and the breadth ablation have no measured runs**, so this repository cannot support a claim that ToT outperforms CoT.

The saved puzzle rows were aligned to benchmark ranks and revalidated independently against the checked-in expression validator: passed (99/99). The evaluation is a partial, single-seed result using Groq `openai/gpt-oss-120b`, not a controlled replication of the paper's GPT-4 results.

A separate deterministic exact-arithmetic enumeration found and validator-checked a valid witness for all 100 benchmark puzzles. This confirms the benchmark instances are feasible under the stated rules; it is not an LLM result.

## Research question and design

The motivating question is whether explicit search over intermediate arithmetic states can improve Game of 24 solving over a single CoT generation. The paper describes the task as 100 hard instances selected from 4nums ranks 901–1000, with ToT breadth 5 and up to three thought steps. The reproduction code uses model-generated candidate equations, exact rational state transitions, language-model state ratings, and breadth pruning.

The checked-in benchmark is a timestamped live 4nums snapshot (2026-12-19T15:37:33.565620+00:00), not the original frozen dataset. The run configuration recorded Groq model `openai/gpt-oss-120b`, temperature 0.7, and seed 42. Python seeds do not seed provider generation.

## Results

| Measure | Observed value | Interpretation |
|---|---:|---|
| Benchmark puzzles | 100 | Ranks 901–1000 |
| Exact-oracle feasible | 100 / 100 | Enumeration audit; not model performance |
| Completed CoT responses | 99 / 100 | 99.0% response coverage |
| Independently validated solutions | 74 / 99 | 74.75% among completed responses |
| Wilson 95% interval | [65.4%, 82.3%] | Descriptive binomial interval only; not seed uncertainty |
| Unattempted | 1 | API 429; outcome unknown |
| ToT-BFS breadth 5 | Not measured | No observations; not a 0% success rate |
| Breadth ablation 1 / 3 / 5 | Not measured | No observations |
| Prompt / completion tokens | 12,375 / 119,330 | Recorded from completed calls |
| Estimated model usage cost | $0.08881 | Rate-based estimate, not billing |
| Mean per-response time | 9.23 s | Row durations; runner total includes overhead |

Outcome classification among completed attempts: 74 valid, 14 with no extractable final expression, 9 operand-multiset mismatches, and 2 invalid expressions. No observed result was classified as a mathematically wrong target with otherwise valid syntax and operands. The missing 100th response is not treated as a solver failure.

`results/cot.json` labels the full planned-denominator rate as 74.0% (74/100), while `results/comparison.json` reports the completed-case rate as 74.747...% (74/99). This package reports the latter as the observed solver rate and explicitly reports 99% coverage. If the unattempted case were hypothetically scored as a failure or success, the benchmark-wide proportion would range from 74% to 75%; that is a missing-outcome bound, not a second observed estimate.

## Figures

![Observed CoT complete-case success rate, with descriptive Wilson interval.](./cot_success_rate.svg)

![Mutually exclusive outcome categories among 99 completed responses.](./cot_outcomes.svg)

![Completed-response coverage for the 100-puzzle benchmark.](./cot_coverage.svg)

![Audited outcomes across benchmark ranks 901–1000.](./outcomes_by_rank.svg)

![Per-response latency for completed CoT attempts.](./runtime_by_rank.svg)

![Per-response prompt and completion token counts.](./tokens_by_rank.svg)

![Estimated input/output token cost using run-recorded rates.](./estimated_cost.svg)

![Execution coverage by experiment condition; not performance.](./experiment_coverage.svg)

![Published paper rates and local partial results, separated to avoid implying a controlled comparison.](./paper_context.svg)

## Interpretation

The 74.75% figure is a descriptive result for one partially completed seed and this particular live benchmark snapshot/model/provider configuration. It is not evidence of a general model success probability, and the Wilson interval does not incorporate seed variability, dependence among puzzle outcomes, model sampling, or provider changes. Since only one seed produced observations and all ToT calls are absent, neither cross-seed uncertainty nor the central CoT-vs-ToT comparison can be estimated.

The paper's reported Game-of-24 rates (CoT 4%; ToT breadth 1: 45%; ToT breadth 5: 74%) are **published reference results**, not results from this project. Direct numerical comparisons are confounded by model version, provider, prompts, sampling, benchmark snapshot, and execution protocol. The local CoT score happens to be numerically close to the paper's ToT number; this does not constitute replication of that result.

## Reproducibility and evidence

- Primary run record: `../results/cot.json` (seed 42; 99 completed rows).
- Planned comparison and unavailable ToT result: `../results/comparison.json`.
- ToT runner record: `../results/tot.json`.
- Breadth ablation record: `../results/ablation.json`.
- Benchmark snapshot: `../data/game24_901_1000.json`.
- Code entry points: `../experiments/run_cot.py`, `../experiments/run_tot.py`, `../experiments/run_comparison.py`, `../experiments/run_ablation.py`.
- Exact solution checking: `../src/game24.py`; classification: `../src/evaluator.py`.
- Test command and results: see `test_summary.md` and `test-results.xml`.
- Complete machine-readable metrics: `metrics.json`; per-rank extract: `problem_results.csv`.
- Input hashes and runtime provenance: `provenance.json`.

## Conclusion

The software pipeline and exact evaluator are implemented and the test suite passes. The empirical reproduction is incomplete: only 99 CoT calls from one seed are available, and no ToT or ablation data exist. The defensible conclusion is therefore limited to the observed partial CoT results and implementation verification; the relative effectiveness of ToT-BFS in this project remains unknown.

## Reference

Yao, S., Yu, D., Zhao, J., Shafran, I., Griffiths, T. L., Cao, Y., & Narasimhan, K. (2023). *Tree of Thoughts: Deliberate Problem Solving with Large Language Models*. NeurIPS 2023. https://arxiv.org/abs/2305.10601
