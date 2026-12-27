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
- `problem_results.csv`: rank-aligned observed row and one explicit unattempted record.
- `oracle.py` and `test_oracle.py`: exact feasibility search and tests; witnesses are included in the per-problem CSV.
- `experiment_status.csv`: actual execution coverage by method/condition.
- `provenance.json`: input file digests, audit timestamp, and test environment.
- `build_assets.py`: standard-library asset generator; run from any directory with `python assets/build_assets.py`.
- `*.svg`: charts and architecture/data/control-flow diagrams.
- `*.mmd`: editable Mermaid source for the diagrams.
- `references.bib`: academic reference.
- `SHA256SUMS.txt`: checksums of generated package files (excluding the checksum file itself).

## Evidence boundary

There are 99 completed CoT responses for seed 42; 74 are valid by independent exact-arithmetic revalidation. The 100th puzzle has no solver result due to HTTP 429. ToT-BFS and the breadth ablation have no measured observations. Missing values are kept distinct from failures and from zero performance. No new model calls are made by the asset generator.
