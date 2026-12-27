# Game of 24: Chain-of-Thought vs. Tree-of-Thoughts

This repository implements and evaluates Chain-of-Thought (CoT) and breadth-limited Tree-of-Thoughts (ToT-BFS) approaches to Game of 24. The work is an implementation-and-reproduction study based on Yao et al. (2023), not a claim that the paper's published numbers have been reproduced locally.

## Research question

Can breadth-limited search over intermediate arithmetic states improve independent Game of 24 success over a one-response CoT baseline? The repository implements both approaches and independently verifies every final expression using exact rational arithmetic.

## Evidence status

- CoT seed 42: 74 valid solutions from 99 completed responses (74.7% complete-case rate); 99/100 benchmark coverage; interrupted by HTTP 429.
- CoT seed 1234: 69 valid solutions from 100 completed responses (69.0%).
- CoT seed 2026: no completed responses.
- ToT-BFS breadth 5: no completed problems; live attempt stopped at HTTP 429 before the first completed response.
- Breadth ablation 1/3/5: implemented, but not empirically completed.

These are partial observations. They must not be interpreted as a controlled CoT-versus-ToT result.

## Architecture

- `src/game24.py` parses expressions with Python's AST and verifies exact Fraction values and operand multiplicity.
- `src/evaluator.py` independently classifies model attempts and derives summary metrics.
- `src/cot_solver.py` constructs prompts, extracts the final expression, and validates it independently.
- `src/tot_solver.py` expands exact remaining-number states, requests sampled state ratings, and retains the highest-scoring breadth-limited frontier.
- `src/llm_client.py` provides the Groq API boundary and normalizes provider failures.
- `experiments/` contains benchmark, runner, comparison, ablation, and figure generation entry points.
- `results/` contains preserved raw and aggregate experimental JSON records.
- `report/` contains the HTML academic report and print styles.
- `assets/` contains the report evidence bundle, Oracle audit, generated figures, metrics, and provenance.

## Requirements

- Python 3.10 or newer
- Packages in `requirements.txt`

## Installation

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

On Windows, activate with `.venv\Scripts\Activate.ps1` and copy `.env.example` with `Copy-Item`.

## Offline validation

No API key is needed for the offline suite:

```bash
python -m pytest -q
python assets/build_assets.py
python experiments/plot_results.py --comparison results/comparison.json --output report/assets/comparison.svg
```

The last two commands regenerate evidence and figures from checked-in records only; they do not make model requests.

## API configuration

Live experiments require a Groq API key and model access:

```text
GROQ_API_KEY=<your-key>
MODEL_ID=openai/gpt-oss-120b
TEMPERATURE=0.7
```

`OPENAI_API_KEY` is retained as a legacy fallback name, but requests are still sent to Groq. Never commit `.env` or credentials.

The Python `seed` only controls local Python random state. The Groq client does not pass a provider seed, so model sampling is not guaranteed to be reproducible.

## Run experiments

All runners default to `data/game24_901_1000.json`.

```bash
python -m experiments.run_cot --seed 42 --seed 1234 --seed 2026
python -m experiments.run_tot --breadth 5 --seed 42 --seed 1234 --seed 2026
python -m experiments.run_comparison --seed 42 --seed 1234 --seed 2026
python -m experiments.run_ablation --seed 42 --seed 1234 --seed 2026
```

Use `--output` or `--output-dir` to preserve alternative output files instead of replacing the default JSON record.

## Benchmark

`data/game24_901_1000.json` is a timestamped live snapshot of 4nums ranks 901-1000, not a frozen copy of the original paper's dataset. Its source URL and snapshot timestamp are recorded in the file and in generated provenance data.

Refresh it only when deliberately choosing a new snapshot:

```bash
python -m experiments.build_benchmark
```

## Report

Open `report/index.html` directly. The HTML is print-styled for browser PDF export. The report distinguishes implementation status, deterministic feasibility, partial measured observations, and unmeasured experiments.

## Limitations

- No live API key was used for this stabilization pass.
- Provider HTTP 429 responses interrupted historical runs.
- Seed 42 is missing one benchmark response and uses a saved benchmark hash that differs from the checked-in snapshot.
- Python seeds do not control provider sampling.
- The paper's model and benchmark setup are not reproduced exactly.

## Reference

Yao, S., Yu, D., Zhao, J., Shafran, I., Griffiths, T. L., Cao, Y., & Narasimhan, K. (2023). *Tree of Thoughts: Deliberate Problem Solving with Large Language Models*. NeurIPS 2023. https://arxiv.org/abs/2305.10601
