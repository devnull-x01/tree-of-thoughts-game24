# Test and verification record

Executed from the repository root:

```text
python -m pytest -q --junitxml=assets/test-results.xml
```

**Result: 36 passed, 0 failed, 0 errors, 0 skipped** (total 36). Python 3.14.2; pytest JUnit record is included as `test-results.xml`.

Tests cover the exact arithmetic validator, CoT extraction and interfaces, ToT equation parsing/state logic/breadth pruning, evaluator metrics, benchmark utilities, and mocked runner integration. API-dependent behavior is tested with mocks; the test result does not imply live Groq availability or reproduce the paper's experimental results.

## Additional data audit

- All 100 benchmark rank labels were checked for contiguous ranks 901–1000.
- All 99 recorded CoT rows matched their benchmark number quadruple and rank order.
- All 99 expressions/statuses/reason labels were revalidated independently against the current exact validator.
- All 100 benchmark puzzles have an exact-oracle witness validated by the project evaluator.
- The one missing puzzle row is preserved explicitly in `problem_results.csv`.
- Cost, token, and time aggregates were recomputed from row data in `metrics.json`.
