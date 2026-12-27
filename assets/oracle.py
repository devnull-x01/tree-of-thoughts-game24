"""Small exact-arithmetic oracle for checking benchmark feasibility."""

from __future__ import annotations

from fractions import Fraction


def exact_solution(numbers: list[int]) -> str | None:
    """Return one exact expression using every input once, or None if absent."""

    def search(values: list[tuple[Fraction, str]]) -> str | None:
        if len(values) == 1:
            return values[0][1] if values[0][0] == 24 else None

        for left_index in range(len(values)):
            for right_index in range(left_index + 1, len(values)):
                left, left_expr = values[left_index]
                right, right_expr = values[right_index]
                remaining = [
                    value for index, value in enumerate(values)
                    if index not in (left_index, right_index)
                ]
                candidates = [
                    (left + right, f"({left_expr} + {right_expr})"),
                    (left * right, f"({left_expr} * {right_expr})"),
                    (left - right, f"({left_expr} - {right_expr})"),
                    (right - left, f"({right_expr} - {left_expr})"),
                ]
                if right != 0:
                    candidates.append((left / right, f"({left_expr} / {right_expr})"))
                if left != 0:
                    candidates.append((right / left, f"({right_expr} / {left_expr})"))

                for result, expression in candidates:
                    solution = search([*remaining, (result, expression)])
                    if solution is not None:
                        return solution
        return None

    return search([(Fraction(number), str(number)) for number in numbers])
