# Methods, scoring, and limitations

## Benchmark

The checked-in JSON contains 100 four-number problems labeled with ranks 901–1000 from the 4nums difficulty-ranking page. The snapshot metadata records **2026-12-19T15:37:33.565620+00:00** and SHA-256 `d5dd724754c4a700d34fc6989b92ee7a651f7d921cf0495b352e10c31aa47090`. The original paper describes these ranks as its hard-task subset, but this repository's data is a timestamped live snapshot, not a preserved copy of the exact historical paper inputs.

An auxiliary exhaustive solver recursively combines every pair of remaining exact rational values under all ordered applications of `+`, `-`, `*`, and nonzero division. It produced a witness for each of the 100 instances; every witness was checked by the project's exact AST/Fraction validator. This is a deterministic benchmark-feasibility audit, not a model score.

## Solvers

### CoT

One prompt asks the model to reason step by step and end with a marked final expression. The implementation extracts that line and evaluates the extracted expression independently. One model request is made per attempted puzzle.

### ToT-BFS

Each search state contains exact rational values and an equation history. For a nonterminal state, one model response proposes candidate next equations. Syntactically parsed equations are recomputed exactly, operand use is checked against the remaining multiset, and resulting states are rated using three model judgments (`sure`, `maybe`, `impossible`) mapped to 1, 0.5, and 0. Their mean is the heuristic score. The highest-rated `breadth` states survive to the next level, for at most three arithmetic operations. A terminal expression is reconstructed and independently validated. This is the implemented procedure; it should not be assumed to be byte-for-byte identical to the paper's prompts or original code.

## Scoring and denominators

The validator accepts integer literals, unary signs, and `+ - * /` only; computes with exact rational arithmetic; rejects division by zero; requires every input operand exactly once as a multiset; and requires the exact value 24. The canonical complete-case metric is valid solutions divided by completed solver responses: 74/99 = 74.75%. API failures before a solver result are counted as missing outcomes and summarized separately. Benchmark coverage is 99/100 = 99.0%.

The 95% Wilson interval [65.4%, 82.3%] treats completed puzzle outcomes as binomial observations. It is descriptive only. Its assumptions do not model correlated puzzles, selection/missingness, provider/model sampling, or variation across seeds, and it must not be presented as a confidence interval over repeated experimental runs.

## Token and cost accounting

The experiment stored 12,375 prompt tokens and 119,330 completion tokens for the 99 completed responses. Cost is estimated using the rates recorded in run metadata (0.33 USD/million input tokens and 0.71 USD/million output tokens). This estimate is not an invoice or independent verification of the provider's actual charge.

## Missingness and experiment status

Seed 42 stopped after the provider returned HTTP 429 on the 100th request. Seeds 1234 and 2026 have no completed responses. The saved ToT and breadth-ablation records contain no runs. Therefore, no ToT success rate, comparative effect, confidence interval across seeds, or breadth-response curve can be calculated. Do not encode these as zero performance.

The raw run file stores 74/100 as a planned-benchmark percentage, while the comparison summary uses 74/99 complete-case responses. Both arithmetic values are correct for their denominators; this package names and reports those denominators explicitly to avoid conflation.

## Threats to validity

1. **Construct:** a constrained equation-proposal prompt/parser is one operationalization of a thought; it is not all possible ToT variants.
2. **Internal:** no randomized paired execution across methods is available; ToT was not run.
3. **External:** a live, mutable 4nums ranking snapshot may differ from the original task set.
4. **Model/provider:** Groq `openai/gpt-oss-120b` is not GPT-4; provider access, sampling behavior, and model availability can change.
5. **Reproducibility:** Python seeds are not sent to the provider, and only one seed has observations.
6. **Missing data:** one of 100 seed-42 requests and all later planned runs are missing after HTTP 429.
7. **Statistical precision:** the partial single-seed denominator does not support estimates of between-seed variability.
8. **Cost:** token rates provide an estimate only; billing may use different terms or discounts.

## Reproduction commands

From the repository root, configure Groq credentials and model access, then run:

```bash
python -m pytest -q
python -m experiments.run_cot --seed 42 --seed 1234 --seed 2026
python -m experiments.run_tot --breadth 5 --seed 42 --seed 1234 --seed 2026
python -m experiments.run_ablation --seed 42 --seed 1234 --seed 2026
```

These commands make live provider calls and can incur cost. The current assets do not rerun them; they analyze checked-in outputs. After producing new run files, update the asset-generation script's input assumptions if their schema or experiment record changes, then rebuild all derived assets.
