from __future__ import annotations

import json
from pathlib import Path

from assets.oracle import exact_solution
from src.game24 import validate_expression


ROOT = Path(__file__).resolve().parent.parent


def test_exact_oracle_finds_and_validates_a_fractional_solution() -> None:
    numbers = [1, 3, 4, 6]
    expression = exact_solution(numbers)

    assert expression is not None
    assert validate_expression(expression, numbers).valid


def test_exact_oracle_reports_an_obviously_unsolvable_input() -> None:
    assert exact_solution([1, 1, 1, 1]) is None


def test_every_checked_in_benchmark_problem_has_a_valid_oracle_witness() -> None:
    benchmark = json.loads(
        (ROOT / "data" / "game24_901_1000.json").read_text(encoding="utf-8")
    )

    assert len(benchmark["problems"]) == 100
    for problem in benchmark["problems"]:
        expression = exact_solution(problem["numbers"])
        assert expression is not None, problem["rank"]
        assert validate_expression(expression, problem["numbers"]).valid, problem["rank"]
