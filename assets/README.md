# Report assets

This directory is the report evidence bundle for the Game of 24 CoT/ToT-BFS reproduction. Every chart, diagram, report Markdown file, and generated data table needed to reuse the findings is kept here.

## Start here

- [`academic_report.md`](academic_report.md): report-ready narrative, findings, figures, and conclusion.
- [`methods_and_limitations.md`](methods_and_limitations.md): protocol, metrics, threats to validity, and reproduction instructions.
- [`metrics.md`](metrics.md): short metric ledger and denominator reconciliation.
- [`figures.html`](figures.html): offline-friendly chart/diagram gallery.
- [`test_summary.md`](test_summary.md) and [`test-results.xml`](test-results.xml): automated test evidence.

## Evidence files

- `metrics.json`: machine-readable metrics, confidence interval, provenance, and audit checks.
- `problem_results.csv`: seed-42 rank-aligned rows and one explicit unattempted record; all seed runs are in `../results/cot.json`.
- `oracle.py` and `test_oracle.py`: exact feasibility search and tests; witnesses are included in the per-problem CSV.
- `experiment_status.csv`: actual execution coverage by method/condition.
- `provenance.json`: input file digests, audit timestamp, and test environment.
- `build_assets.py`: standard-library asset generator; run from any directory with `python assets/build_assets.py`.
- `*.svg`: charts and architecture/data/control-flow diagrams.
- `*.mmd`: editable Mermaid source for the diagrams.
- `references.bib`: academic reference.
- `SHA256SUMS.txt`: checksums of generated package files (excluding the checksum file itself).

## Evidence boundary

Seed 42 has 99 completed CoT responses (74 valid); seed 1234 has 100 (69 valid); seed 2026 has no completed responses. Seed 42's saved benchmark hash differs from the current snapshot, although all 99 observed input tuples align. The seed-42 missing puzzle and the API-limited ToT attempt are recorded as missing, not failures. No ToT or ablation performance is measured. Missing values are kept distinct from failures and from zero performance. No new model calls are made by the asset generator.
