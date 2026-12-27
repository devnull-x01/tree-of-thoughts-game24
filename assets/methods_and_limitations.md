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

The validator accepts integer literals, unary signs, and `+ - * /` only; computes with exact rational arithmetic; rejects division by zero; requires every input operand exactly once as a multiset; and requires the exact value 24. Complete-case rates are reported separately by seed: seed 42 is 74/99 = 74.75%, and seed 1234 is 69/100 = 69.00%. API failures before a solver result are missing outcomes, not failures. Seed 42 coverage is 99/100 = 99.0%; seed 1234 coverage is 100%.

The seed-42 95% Wilson interval [65.4%, 82.3%] treats completed puzzle outcomes as binomial observations. It is descriptive only. It does not model correlated puzzles, selection/missingness, provider/model sampling, or variation across seeds, and must not be presented as a confidence interval over repeated experimental runs. Cross-seed mean and SD are not reported because the saved seed metadata records different benchmark hashes.

## Token and cost accounting

Across completed CoT runs, the experiment stored 24,875 prompt tokens and 226,761 completion tokens. Cost is estimated using the rates recorded in run metadata (0.33 USD/million input tokens and 0.71 USD/million output tokens). The estimated total is $0.16921; this is not an invoice or independent verification of the provider's actual charge.

## Missingness and experiment status

Seed 42 completed 99 of 100 responses; seed 1234 completed 100; seed 2026 has no completed responses. A ToT breadth-5 run for seed 42 was attempted but the provider returned HTTP 429 before a completed problem response. No breadth-ablation run was completed. Therefore, no ToT success rate, comparative effect, or breadth-response curve can be calculated. Do not encode missing conditions as zero performance.

For seed 42, planned-benchmark and complete-case denominators are 74/100 and 74/99 respectively. Both are correct for their denominators; this package reports them distinctly.

## Threats to validity

1. **Construct:** a constrained equation-proposal prompt/parser is one operationalization of a thought; it is not all possible ToT variants.
2. **Internal:** no randomized paired execution across methods is available; the ToT attempt ended at HTTP 429 before a completed problem response.
3. **External:** a live, mutable 4nums ranking snapshot may differ from the original task set.
4. **Model/provider:** Groq `openai/gpt-oss-120b` is not GPT-4; provider access, sampling behavior, and model availability can change.
5. **Reproducibility:** Python seeds are not sent to the provider; only two seeds have observations.
6. **Missing data:** seed 42 has one missing response, seed 2026 has none, and ToT/ablation outcomes were blocked by HTTP 429.
7. **Benchmark provenance:** seed 42 records a different benchmark hash from the current snapshot and seed 1234; its 99 observed number tuples align, but the original full input file is unavailable.
8. **Statistical precision:** two observed CoT seeds do not support reliable estimates of between-seed variability.
9. **Cost:** token rates provide an estimate only; billing may use different terms or discounts.

## Resume commands

The commands below target missing/incomplete conditions only and write to separate files so they do not replace the saved seed-42/seed-1234 CoT results. Run them only after the Groq quota resets:

```bash
python -m experiments.run_cot --seed 2026 --output results/cot_seed_2026_resume.json
python -m experiments.run_tot --breadth 5 --seed 42 --seed 1234 --seed 2026 --output results/tot_resume.json
python -m experiments.run_ablation --seed 42 --seed 1234 --seed 2026 --output results/ablation_resume.json
```

These commands make live provider calls and can incur cost or exhaust free-tier quotas. They stop at the first provider error. Review and merge new run records into the canonical files under `results/` before rebuilding assets with `python assets/build_assets.py`; the asset generator itself makes no network calls.
