# Game of 24: CoT vs. ToT-BFS — report-ready evidence

## Executive summary

This repository implements a partial reproduction of Yao et al. (2023), comparing a one-response chain-of-thought (CoT) solver with a Tree-of-Thoughts breadth-first search (ToT-BFS) solver on Game of 24. The available CoT evidence contains **143 independently verified solutions from 199 completed responses** across two observed seeds. Seed 42 achieved 74/99 (74.75%) and seed 1234 achieved 69/100 (69.00%). Seed 2026 has no completed responses. The seed-42 run missed one puzzle after HTTP 429. A ToT breadth-5 attempt also stopped at HTTP 429 before producing any completed problem response; the breadth ablation was not run. **No CoT-vs-ToT effect can be estimated.**

The saved CoT puzzle rows were aligned to benchmark ranks and revalidated independently against the checked-in expression validator: passed (199/199 across observed CoT seeds). These are partial CoT results from Groq `openai/gpt-oss-120b`, not a controlled replication of the paper's GPT-4 results.

**Benchmark provenance caveat:** seed 42 metadata records SHA-256 `59fb20ca5cb6c7dc81b3ed4853d02ca5dc5ded079ba151b6bf8bebbe6285789d`, while seed 1234 records `d5dd724754c4a700d34fc6989b92ee7a651f7d921cf0495b352e10c31aa47090` and the current snapshot records `d5dd724754c4a700d34fc6989b92ee7a651f7d921cf0495b352e10c31aa47090`. All 99 observed seed-42 number tuples align with the current benchmark, but the original full seed-42 input file is unavailable, so exact snapshot identity cannot be confirmed.

A separate deterministic exact-arithmetic enumeration found and validator-checked a valid witness for all 100 benchmark puzzles. This confirms the benchmark instances are feasible under the stated rules; it is not an LLM result.

## Research question and design

The motivating question is whether explicit search over intermediate arithmetic states can improve Game of 24 solving over a single CoT generation. The paper describes the task as 100 hard instances selected from 4nums ranks 901–1000, with ToT breadth 5 and up to three thought steps. The reproduction code uses model-generated candidate equations, exact rational state transitions, language-model state ratings, and breadth pruning.

The checked-in benchmark is a timestamped live 4nums snapshot (2026-12-19T15:37:33.565620+00:00), not the original frozen dataset. The run configuration recorded Groq model `openai/gpt-oss-120b`, temperature 0.7, and planned seeds 42, 1234, 2026. Python seeds do not seed provider generation.

## Results

| Measure | Observed value | Interpretation |
|---|---:|---|
| Benchmark puzzles | 100 | Ranks 901–1000 |
| Exact-oracle feasible | 100 / 100 | Enumeration audit; not model performance |
| Completed CoT responses | 199 / 300 planned across 3 seeds | Two seeds observed; one seed has no responses |
| Independently validated CoT solutions | 143 / 199 | Pooled descriptive count; see per-seed rates below |
| Cross-seed mean / SD | Not reported | Run metadata records different benchmark hashes |
| ToT-BFS breadth 5 | 0 completed responses | Attempt stopped at API limit; not 0% success |
| Breadth ablation 1 / 3 / 5 | Not run | No performance measurements |
| Prompt / completion tokens | 24,875 / 226,761 | Completed CoT calls across observed seeds |
| Estimated model usage cost | $0.16921 | Rate-based estimate, not billing |

### CoT results by seed

| Seed | Valid / completed | Complete-case rate | Coverage | Run status |
|---:|---:|---:|---:|---|
| 42 | 74/99 | 74.75% | 99.0% | partial_api_limit |
| 1234 | 69/100 | 69.00% | 100.0% | complete |
| 2026 | Not estimable | Not estimable | 0.0% | api_limit_before_first_response |

**Benchmark provenance caveat:** seed 42 metadata records SHA-256 `59fb20ca5cb6c7dc81b3ed4853d02ca5dc5ded079ba151b6bf8bebbe6285789d`, while seed 1234 records `d5dd724754c4a700d34fc6989b92ee7a651f7d921cf0495b352e10c31aa47090` and the current snapshot records `d5dd724754c4a700d34fc6989b92ee7a651f7d921cf0495b352e10c31aa47090`. All 99 observed seed-42 number tuples align with the current benchmark, but the original full seed-42 input file is unavailable, so exact snapshot identity cannot be confirmed. The seed-42 outcome breakdown is 2 invalid expression, 14 no expression, 9 number usage mismatch, 74 valid. Its single missing response is not treated as a solver failure.

For seed 42, the complete-case rate is 74/99 = 74.75%, with one missing puzzle; its benchmark-wide rate is bounded from 74% to 75% depending on that unknown outcome. Seed 1234 completed all 100 puzzles. These denominators are kept separate.

## Figures

![Complete-case CoT success rates for observed seeds; this is not a ToT comparison.](./cot_seed_comparison.svg)

![Observed CoT complete-case success rate, with descriptive Wilson interval.](./cot_success_rate.svg)

![Mutually exclusive outcome categories among 99 completed responses for seed 42.](./cot_outcomes.svg)

![Completed-response coverage for the 100-puzzle benchmark.](./cot_coverage.svg)

![Audited outcomes across benchmark ranks 901–1000.](./outcomes_by_rank.svg)

![Per-response latency for completed CoT attempts.](./runtime_by_rank.svg)

![Per-response prompt and completion token counts.](./tokens_by_rank.svg)

![Estimated input/output token cost using run-recorded rates.](./estimated_cost.svg)

![Execution coverage by experiment condition; not performance.](./experiment_coverage.svg)

![Published paper rates and local partial results, separated to avoid implying a controlled comparison.](./paper_context.svg)

## Interpretation

The CoT rates are descriptive results for this model/provider configuration. Only two of three planned seeds have observations, one is incomplete, and provider generation is not made deterministic by the Python seed. In addition, the saved seed-42 benchmark hash differs from the checked-in and seed-1234 hash; although its 99 observed number tuples align, exact identity of the original full input cannot be established. Cross-seed mean and SD are therefore not reported. Since ToT produced no completed problem responses, the central CoT-vs-ToT comparison cannot be estimated.

The paper's reported Game-of-24 rates (CoT 4%; ToT breadth 1: 45%; ToT breadth 5: 74%) are **published reference results**, not results from this project. Direct numerical comparisons are confounded by model version, provider, prompts, sampling, benchmark snapshot, and execution protocol. The local CoT score happens to be numerically close to the paper's ToT number; this does not constitute replication of that result.

## Reproducibility and evidence

- Primary run record: `../results/cot.json` (seed 42: 99 rows; seed 1234: 100 rows; seed 2026: no rows).
- Comparison summary and API-limited ToT attempt: `../results/comparison.json`.
- ToT runner record: `../results/tot.json` (breadth 5, seed 42; zero completed rows).
- Breadth ablation record: `../results/ablation.json`.
- Benchmark snapshot: `../data/game24_901_1000.json`.
- Code entry points: `../experiments/run_cot.py`, `../experiments/run_tot.py`, `../experiments/run_comparison.py`, `../experiments/run_ablation.py`.
- Exact solution checking: `../src/game24.py`; classification: `../src/evaluator.py`.
- Test command and results: see `test_summary.md` and `test-results.xml`.
- Complete machine-readable metrics: `metrics.json`; per-rank extract: `problem_results.csv`.
- Input hashes and runtime provenance: `provenance.json`.

## Conclusion

The software pipeline and exact evaluator are implemented and the test suite passes. The empirical reproduction remains incomplete: two CoT seeds have data (one partial), the third has none, and no ToT or ablation outcomes were completed. The defensible conclusion is limited to the observed CoT results and implementation verification; the relative effectiveness of ToT-BFS in this project remains unknown.

## Reference

Yao, S., Yu, D., Zhao, J., Shafran, I., Griffiths, T. L., Cao, Y., & Narasimhan, K. (2023). *Tree of Thoughts: Deliberate Problem Solving with Large Language Models*. NeurIPS 2023. https://arxiv.org/abs/2305.10601
