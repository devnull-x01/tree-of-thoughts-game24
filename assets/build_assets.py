#!/usr/bin/env python3
"""Rebuild report assets from the checked-in benchmark and experiment outputs."""

from __future__ import annotations

import csv
import hashlib
import html
import json
import math
import statistics
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
BENCHMARK = ROOT / "data" / "game24_901_1000.json"
COT_RESULTS = ROOT / "results" / "cot.json"
COMPARISON = ROOT / "results" / "comparison.json"
TOT_RESULTS = ROOT / "results" / "tot.json"
ABLATION_RESULTS = ROOT / "results" / "ablation.json"
TEST_XML = OUT / "test-results.xml"


def read_json(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def wilson_interval(successes: int, trials: int, z: float = 1.959963984540054):
    if trials == 0:
        return None
    p = successes / trials
    denominator = 1 + z * z / trials
    center = (p + z * z / (2 * trials)) / denominator
    half_width = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denominator
    return [center - half_width, center + half_width]


def load_and_audit():
    from assets.oracle import exact_solution
    from src.evaluator import evaluate_attempt

    benchmark = read_json(BENCHMARK)
    ranked = benchmark["problems"]
    cot_runs = read_json(COT_RESULTS)
    run = next(item for item in cot_runs if item.get("seed") == 42)
    rows = run["rows"]
    if len(ranked) != 100 or len(rows) != 99:
        raise ValueError(f"Expected a 100-problem benchmark and 99 observed rows; got {len(ranked)} and {len(rows)}.")

    cot_seed_metrics = []
    seen_cot_seeds = set()
    for cot_run in cot_runs:
        seed = int(cot_run["seed"])
        if seed in seen_cot_seeds:
            raise ValueError(f"Duplicate CoT run for seed {seed}.")
        seen_cot_seeds.add(seed)
        seed_rows = cot_run["rows"]
        if len(seed_rows) > len(ranked):
            raise ValueError(f"CoT seed {seed} has more rows than the benchmark.")
        verdicts = []
        for index, row in enumerate(seed_rows):
            numbers = [int(value) for value in ranked[index]["numbers"]]
            if [int(value) for value in row["numbers"]] != numbers:
                raise ValueError(f"CoT seed {seed} row {index} does not align with benchmark rank {901 + index}.")
            verdict = evaluate_attempt(row.get("expression"), numbers, target=24)
            if (verdict.status.value == "valid") != bool(row["solved"]):
                raise ValueError(f"CoT seed {seed} solved label disagrees at rank {901 + index}.")
            if verdict.reason != row["reason"]:
                raise ValueError(f"CoT seed {seed} reason disagrees at rank {901 + index}.")
            if row.get("prompt_tokens") is None or row.get("completion_tokens") is None:
                raise ValueError(f"CoT seed {seed} has missing token usage at rank {901 + index}.")
            verdicts.append(verdict)

        successes_for_seed = sum(verdict.status.value == "valid" for verdict in verdicts)
        stored_success_count = cot_run.get("success_count")
        if stored_success_count is not None and successes_for_seed != int(stored_success_count):
            raise ValueError(f"CoT seed {seed} success count disagrees with row-level revalidation.")
        prompt_tokens_for_seed = sum(int(row["prompt_tokens"]) for row in seed_rows)
        completion_tokens_for_seed = sum(int(row["completion_tokens"]) for row in seed_rows)
        if len(seed_rows) == len(ranked):
            status = "complete"
        elif seed_rows and cot_run.get("api_errors"):
            status = "partial_api_limit"
        elif not seed_rows and cot_run.get("api_errors"):
            status = "api_limit_before_first_response"
        else:
            status = "not_run"
        cot_seed_metrics.append({
            "seed": seed,
            "run_started_utc": cot_run.get("metadata", {}).get("run_started_utc"),
            "provider": cot_run.get("metadata", {}).get("provider"),
            "model_id": cot_run.get("metadata", {}).get("model_id"),
            "benchmark_sha256": cot_run.get("metadata", {}).get("benchmark_sha256"),
            "attempts": len(seed_rows),
            "successes": successes_for_seed if seed_rows else None,
            "success_rate_percent": successes_for_seed / len(seed_rows) * 100 if seed_rows else None,
            "coverage_percent": len(seed_rows) / len(ranked) * 100,
            "prompt_tokens": prompt_tokens_for_seed,
            "completion_tokens": completion_tokens_for_seed,
            "total_tokens": prompt_tokens_for_seed + completion_tokens_for_seed,
            "estimated_cost_usd": cot_run.get("estimated_cost_usd", 0.0),
            "status": status,
            "api_errors": cot_run.get("api_errors", []),
        })
    cot_seed_metrics.sort(key=lambda item: item["seed"])
    observed_seed_rates = [
        item["success_rate_percent"]
        for item in cot_seed_metrics
        if item["success_rate_percent"] is not None
    ]
    observed_benchmark_hashes = {
        item["benchmark_sha256"]
        for item in cot_seed_metrics
        if item["attempts"] and item["benchmark_sha256"]
    }
    benchmark_hashes_match = len(observed_benchmark_hashes) <= 1
    total_revalidated_rows = sum(item["attempts"] for item in cot_seed_metrics)

    normalized = []
    oracle_witnesses = 0
    for index, problem in enumerate(ranked):
        rank = int(problem["rank"])
        if rank != 901 + index:
            raise ValueError(f"Benchmark rank sequence is not contiguous at row {index}.")
        numbers = [int(value) for value in problem["numbers"]]
        if len(numbers) != 4:
            raise ValueError(f"Invalid benchmark row at rank {rank}: expected four numbers.")
        oracle_expression = exact_solution(numbers)
        if oracle_expression is None or evaluate_attempt(oracle_expression, numbers).status.value != "valid":
            raise ValueError(f"Exact arithmetic oracle did not validate a witness at rank {rank}.")
        oracle_witnesses += 1
        if index >= len(rows):
            normalized.append({
                "rank": rank,
                "numbers": numbers,
                "oracle_expression": oracle_expression,
                "attempt_status": "not_attempted_api_error",
                "solved": None,
                "expression": "",
                "reason": "api_error_before_result",
                "elapsed_seconds": None,
                "prompt_tokens": None,
                "completion_tokens": None,
            })
            continue

        row = rows[index]
        if [int(value) for value in row["numbers"]] != numbers:
            raise ValueError(f"Observed row {index} does not align with benchmark rank {rank}.")
        verdict = evaluate_attempt(row.get("expression"), numbers, target=24)
        if (verdict.status.value == "valid") != bool(row["solved"]):
            raise ValueError(f"Stored solved label disagrees with independent validation at rank {rank}.")
        if verdict.reason != row["reason"]:
            raise ValueError(f"Stored validation reason disagrees at rank {rank}.")
        normalized.append({
            "rank": rank,
            "numbers": numbers,
            "oracle_expression": oracle_expression,
            "attempt_status": verdict.reason,
            "solved": bool(row["solved"]),
            "expression": row.get("expression") or "",
            "reason": verdict.reason,
            "elapsed_seconds": float(row["elapsed_seconds"]),
            "prompt_tokens": row.get("prompt_tokens"),
            "completion_tokens": row.get("completion_tokens"),
        })

    observed = normalized[:len(rows)]
    successes = sum(row["solved"] is True for row in observed)
    times = [row["elapsed_seconds"] for row in observed]
    prompt_tokens = [row["prompt_tokens"] for row in observed if row["prompt_tokens"] is not None]
    completion_tokens = [row["completion_tokens"] for row in observed if row["completion_tokens"] is not None]
    metadata = run["metadata"]
    comparison = read_json(COMPARISON)
    tot = read_json(TOT_RESULTS)
    ablation = read_json(ABLATION_RESULTS)

    if successes != int(run["success_count"]):
        raise ValueError("Stored run success count disagrees with row-level revalidation.")
    if len(prompt_tokens) != len(observed) or len(completion_tokens) != len(observed):
        raise ValueError("Token usage is missing for at least one completed response.")

    expected_cost = (
        sum(prompt_tokens) * metadata["pricing_usd_per_million_tokens"]["input"]
        + sum(completion_tokens) * metadata["pricing_usd_per_million_tokens"]["output"]
    ) / 1_000_000
    reason_counts = Counter(row["reason"] for row in observed)
    metrics = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "study": {
            "title": "Chain-of-Thought vs Tree-of-Thoughts BFS on Game of 24",
            "status": "partial_reproduction",
            "paper": "Yao et al. (2023), arXiv:2305.10601",
            "benchmark_source": benchmark["source_url"],
            "benchmark_snapshot_utc": benchmark["snapshot_utc"],
            "benchmark_rank_range": benchmark["rank_range"],
            "benchmark_sha256": sha256(BENCHMARK),
            "provider": metadata["provider"],
            "model_id": metadata["model_id"],
            "temperature": metadata["temperature"],
            "run_started_utc": metadata["run_started_utc"],
            "seed": 42,
            "planned_seeds": [42, 1234, 2026],
            "observed_seeds": [item["seed"] for item in cot_seed_metrics if item["attempts"]],
        },
        "coverage": {
            "benchmark_problems": len(ranked),
            "completed_attempts": len(observed),
            "unattempted": len(ranked) - len(observed),
            "completion_rate_percent": len(observed) / len(ranked) * 100,
            "coverage_adjusted_success_lower_bound_percent": successes / len(ranked) * 100,
            "coverage_adjusted_success_upper_bound_percent": (successes + len(ranked) - len(observed)) / len(ranked) * 100,
        },
        "benchmark_feasibility": {
            "exactly_solvable": oracle_witnesses,
            "total_problems": len(ranked),
            "solvable_percent": oracle_witnesses / len(ranked) * 100,
            "method": "Exhaustive recursive pair-combination with +, -, *, / over Fraction values; every witness is checked with the project's exact expression validator.",
            "interpretation": "Deterministic feasibility audit only; not a language-model result or performance comparison.",
        },
        "observed_cot_seed_42": {
            "successes": successes,
            "failures": len(observed) - successes,
            "attempts": len(observed),
            "success_rate_percent": successes / len(observed) * 100,
            "wilson_95_percent_interval": wilson_interval(successes, len(observed)),
            "wilson_interval_interpretation": "Descriptive binomial interval; not a seed-variability interval and not adjusted for dependence or model/provider uncertainty.",
            "outcomes_by_reason": dict(sorted(reason_counts.items())),
            "mean_elapsed_seconds_per_attempt": statistics.mean(times),
            "median_elapsed_seconds_per_attempt": statistics.median(times),
            "min_elapsed_seconds": min(times),
            "max_elapsed_seconds": max(times),
            "sum_row_elapsed_seconds": sum(times),
            "runner_elapsed_seconds": run["elapsed_seconds"],
            "mean_prompt_tokens_per_attempt": statistics.mean(prompt_tokens),
            "mean_completion_tokens_per_attempt": statistics.mean(completion_tokens),
            "prompt_tokens": sum(prompt_tokens),
            "completion_tokens": sum(completion_tokens),
            "total_tokens": sum(prompt_tokens) + sum(completion_tokens),
            "estimated_cost_usd": expected_cost,
            "estimated_input_cost_usd": sum(prompt_tokens) * metadata["pricing_usd_per_million_tokens"]["input"] / 1_000_000,
            "estimated_output_cost_usd": sum(completion_tokens) * metadata["pricing_usd_per_million_tokens"]["output"] / 1_000_000,
            "cost_rates_usd_per_million_tokens": metadata["pricing_usd_per_million_tokens"],
            "cost_source": metadata["pricing_source"],
        },
        "observed_cot_by_seed": cot_seed_metrics,
        "cot_seed_summary": {
            "observed_seed_count": len(observed_seed_rates),
            "benchmark_hashes_match": benchmark_hashes_match,
            "mean_success_rate_percent": statistics.mean(observed_seed_rates) if observed_seed_rates and benchmark_hashes_match else None,
            "population_sd_success_rate_percentage_points": statistics.pstdev(observed_seed_rates) if len(observed_seed_rates) > 1 and benchmark_hashes_match else None,
            "interpretation": "Not reported because observed seed records have different benchmark hashes." if not benchmark_hashes_match else "Descriptive across observed seeds only; two seeds are insufficient for a reliable estimate of seed variability.",
        },
        "planned_experiments": {
            "tot_bfs_breadth_5": {
                "attempts": len(tot.get("rows", [])),
                "status": tot.get("status", "unknown"),
                "solved_rate_percent": None,
            },
            "tot_bfs_breadth_ablation": {
                "planned_breadths": ablation.get("planned_breadths", [1, 3, 5]),
                "runs": len(ablation.get("runs", [])),
                "status": ablation.get("status", "unknown"),
                "solved_rate_percent": None,
            },
            "comparison_summary_status": comparison.get("cot", {}).get("status"),
            "provider_errors": [
                error
                for cot_run in cot_runs
                for error in cot_run.get("api_errors", [])
            ] + tot.get("api_errors", []),
        },
        "audit_checks": {
            "benchmark_rows_and_rank_sequence": "passed",
            "attempt_to_benchmark_alignment": f"passed ({total_revalidated_rows}/{total_revalidated_rows} across observed CoT seeds)",
            "independent_expression_revalidation": f"passed ({total_revalidated_rows}/{total_revalidated_rows} across observed CoT seeds)",
            "stored_solved_labels": "passed",
            "stored_reason_labels": "passed",
            "exact_oracle_witnesses": f"passed ({oracle_witnesses}/{len(ranked)})",
            "tot_is_unmeasured_not_zero_performance": True,
            "observed_cot_benchmark_hashes_match": benchmark_hashes_match,
        },
        "denominator_note": (
            "For CoT seed 42, 74/100 is the planned-denominator percentage and 74/99 is the "
            "complete-case percentage; response coverage is 99/100. Seed 1234 completed 69/100. "
            "The missing seed-42 result is not silently counted as a solver failure."
        ),
    }
    return metrics, normalized, run


def write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_csv(path: Path, rows, fieldnames) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def svg_text(x, y, value, size=16, anchor="start", fill="#1b2a36", weight="normal"):
    return (
        f'<text x="{x}" y="{y}" font-family="Arial, Helvetica, sans-serif" '
        f'font-size="{size}" text-anchor="{anchor}" fill="{fill}" font-weight="{weight}">'
        f'{html.escape(str(value))}</text>'
    )


def svg_start(width, height, title, description):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">'
        f'<title id="title">{html.escape(title)}</title>'
        f'<desc id="desc">{html.escape(description)}</desc>'
        '<rect width="100%" height="100%" fill="#ffffff"/>'
        '<style>text{font-family:Arial,Helvetica,sans-serif}.muted{fill:#586976}</style>'
        f'{svg_text(width/2, 34, title, 22, "middle", weight="bold")}'
    )


def svg_end():
    return "</svg>\n"


def save_svg(name, content):
    (OUT / name).write_text(content + svg_end(), encoding="utf-8")


def chart_outcomes(metrics):
    counts = metrics["observed_cot_seed_42"]["outcomes_by_reason"]
    labels = {
        "valid": "Valid solution",
        "no_expression": "No extractable expression",
        "number_usage_mismatch": "Operand-use mismatch",
        "invalid_expression": "Invalid expression",
    }
    colors = {"valid": "#17805d", "no_expression": "#d58b14", "number_usage_mismatch": "#bc4c45", "invalid_expression": "#744da0"}
    total = metrics["observed_cot_seed_42"]["attempts"]
    width, height = 900, 390
    out = [svg_start(width, height, "CoT outcomes among completed responses", f"{total} completed responses; each bar is a mutually exclusive outcome.")]
    out.append(svg_text(width / 2, 64, f"Seed 42 · N={total} completed responses · benchmark coverage 99/100", 14, "middle", "#586976"))
    x0, maxw = 270, 480
    for i, (key, label) in enumerate(labels.items()):
        y = 112 + i * 62
        n = counts.get(key, 0)
        bar = maxw * n / total
        out.extend([
            svg_text(x0 - 18, y + 21, label, 15, "end"),
            f'<rect x="{x0}" y="{y}" width="{bar:.2f}" height="30" rx="4" fill="{colors[key]}"/>',
            svg_text(x0 + bar + 12, y + 21, f"{n} ({n/total*100:.1f}%)", 15),
        ])
    out.append(svg_text(width / 2, 365, "Failures are classified by the independent validator; the API-aborted 100th puzzle is excluded.", 12, "middle", "#586976"))
    save_svg("cot_outcomes.svg", "".join(out))


def chart_coverage(metrics):
    width, height = 900, 330
    coverage = metrics["coverage"]
    out = [svg_start(width, height, "CoT execution coverage", "99 benchmark puzzles received a completed response; one was unattempted after an API error.")]
    out.append(svg_text(width/2, 66, "Seed 42 · 100 benchmark puzzles", 14, "middle", "#586976"))
    x0, y, barw = 120, 126, 660
    completed = barw * coverage["completed_attempts"] / coverage["benchmark_problems"]
    out.extend([
        f'<rect x="{x0}" y="{y}" width="{barw}" height="48" rx="6" fill="#e6ebef"/>',
        f'<rect x="{x0}" y="{y}" width="{completed}" height="48" rx="6" fill="#315a7d"/>',
        svg_text(x0 + completed/2, y + 31, "99 completed", 16, "middle", "#ffffff", "bold"),
        svg_text(x0 + completed + 16, y + 31, "1 unattempted", 14, "start", "#52616c"),
        svg_text(width/2, 230, "Coverage: 99/100 = 99.0%", 20, "middle", weight="bold"),
        svg_text(width/2, 267, "The missing outcome is unknown, not a measured solver failure.", 14, "middle", "#586976"),
    ])
    save_svg("cot_coverage.svg", "".join(out))


def chart_success(metrics):
    data = metrics["observed_cot_seed_42"]
    rate = data["success_rate_percent"]
    lo, hi = [v * 100 for v in data["wilson_95_percent_interval"]]
    width, height = 900, 340
    x0, x1, y = 120, 780, 165
    px = lambda pct: x0 + (x1-x0) * pct / 100
    out = [svg_start(width, height, "Observed CoT success rate", "74 valid solutions among 99 completed seed-42 attempts, with Wilson 95 percent descriptive interval.")]
    out.append(svg_text(width/2, 67, "Seed 42 only; interval does not represent seed-to-seed uncertainty", 14, "middle", "#586976"))
    out.append(f'<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" stroke="#cbd3d9" stroke-width="8" stroke-linecap="round"/>')
    out.append(f'<line x1="{px(lo)}" y1="{y}" x2="{px(hi)}" y2="{y}" stroke="#315a7d" stroke-width="10" stroke-linecap="round"/>')
    out.append(f'<line x1="{px(lo)}" y1="{y-13}" x2="{px(lo)}" y2="{y+13}" stroke="#315a7d" stroke-width="3"/>')
    out.append(f'<line x1="{px(hi)}" y1="{y-13}" x2="{px(hi)}" y2="{y+13}" stroke="#315a7d" stroke-width="3"/>')
    out.append(f'<circle cx="{px(rate)}" cy="{y}" r="11" fill="#17805d" stroke="white" stroke-width="3"/>')
    for tick in range(0, 101, 20):
        tx = px(tick)
        out.extend([f'<line x1="{tx}" y1="{y+20}" x2="{tx}" y2="{y+27}" stroke="#52616c"/>', svg_text(tx, y+49, f"{tick}%", 12, "middle", "#586976")])
    out.append(svg_text(width/2, 282, f"{data['successes']}/{data['attempts']} = {rate:.2f}%  ·  Wilson 95% interval [{lo:.1f}%, {hi:.1f}%]", 17, "middle", weight="bold"))
    out.append(svg_text(width/2, 310, "Descriptive binomial interval only; no independent-seed estimate is available.", 12, "middle", "#586976"))
    save_svg("cot_success_rate.svg", "".join(out))


def chart_rank_outcomes(rows):
    width, height = 1100, 270
    x0, x1, y = 70, 1030, 140
    colors = {"valid": "#17805d", "no_expression": "#d58b14", "number_usage_mismatch": "#bc4c45", "invalid_expression": "#744da0", "not_attempted_api_error": "#b8c1c8"}
    out = [svg_start(width, height, "Outcome by benchmark rank", "One mark per puzzle ranked 901 through 1000; final gray mark was not attempted.")]
    out.append(svg_text(width/2, 63, "One fixed benchmark ordering; rank does not imply random sampling", 13, "middle", "#586976"))
    step = (x1-x0)/(len(rows)-1)
    for i, row in enumerate(rows):
        x = x0 + i*step
        color = colors[row["attempt_status"]]
        out.append(f'<line x1="{x:.1f}" y1="{y-22}" x2="{x:.1f}" y2="{y+22}" stroke="{color}" stroke-width="7"/>')
    for rank in (901, 920, 940, 960, 980, 1000):
        x=x0+(rank-901)*step
        out.extend([f'<line x1="{x:.1f}" y1="{y+28}" x2="{x:.1f}" y2="{y+34}" stroke="#71808a"/>',svg_text(x,y+54,rank,12,"middle","#586976")])
    legend = [("valid","Valid"),("no_expression","No expression"),("number_usage_mismatch","Operand mismatch"),("invalid_expression","Invalid syntax"),("not_attempted_api_error","Unattempted")]
    lx=95
    for key,label in legend:
        out.append(f'<rect x="{lx}" y="222" width="13" height="13" fill="{colors[key]}"/>')
        out.append(svg_text(lx+19,234,label,12))
        lx += [115,160,180,150,0][legend.index((key,label))]
    save_svg("outcomes_by_rank.svg", "".join(out))


def chart_runtime(rows, metrics):
    observed = [row for row in rows if row["elapsed_seconds"] is not None]
    maxv = max(row["elapsed_seconds"] for row in observed)
    maxaxis = math.ceil(maxv / 5) * 5
    width,height=1100,430
    x0,x1,y0,y1=75,1040,350,95
    px=lambda i:x0+(x1-x0)*i/max(len(rows)-1,1)
    py=lambda v:y0-(y0-y1)*v/maxaxis
    out=[svg_start(width,height,"Per-problem CoT response time",f"Elapsed time for {len(observed)} completed API attempts; rank 1000 was unattempted.")]
    out.append(svg_text(width/2,63,"Per-row timings; aggregate runner duration also includes orchestration overhead",13,"middle","#586976"))
    for t in range(0,maxaxis+1,5):
        yy=py(t)
        out.extend([f'<line x1="{x0}" y1="{yy}" x2="{x1}" y2="{yy}" stroke="#e6ebef"/>',svg_text(x0-12,yy+4,f"{t}s",11,"end","#586976")])
    for i,row in enumerate(rows):
        if row["elapsed_seconds"] is None: continue
        color="#17805d" if row["solved"] else "#bc4c45"
        elapsed = row["elapsed_seconds"]
        out.append(f'<circle cx="{px(i):.1f}" cy="{py(elapsed):.1f}" r="3.1" fill="{color}"/>')
    median=metrics["observed_cot_seed_42"]["median_elapsed_seconds_per_attempt"]
    out.append(f'<line x1="{x0}" y1="{py(median)}" x2="{x1}" y2="{py(median)}" stroke="#315a7d" stroke-width="2" stroke-dasharray="7 5"/>')
    out.append(svg_text(x1-4,py(median)-8,f"median {median:.2f}s",12,"end","#315a7d","bold"))
    for rank in (901,920,940,960,980,1000):
        out.append(svg_text(px(rank-901),y0+25,rank,11,"middle","#586976"))
    out.append(svg_text(width/2,415,"Benchmark rank",12,"middle","#586976"))
    save_svg("runtime_by_rank.svg","".join(out))


def chart_tokens(rows):
    observed=[r for r in rows if r["prompt_tokens"] is not None]
    maxv=max(r["completion_tokens"]+r["prompt_tokens"] for r in observed)
    maxaxis=math.ceil(maxv/500)*500
    width,height=1100,430
    x0,x1,y0,y1=75,1040,350,95
    step=(x1-x0)/len(rows)
    scale=(y0-y1)/maxaxis
    out=[svg_start(width,height,"Token usage by attempted puzzle","Stacked per-problem token counts: prompt tokens in blue, completion tokens in green; last puzzle was unattempted.")]
    out.append(svg_text(width/2,63,"All prompt token counts are 125; completion token counts vary by response",13,"middle","#586976"))
    for t in range(0,maxaxis+1,500):
        yy=y0-t*scale
        out.extend([f'<line x1="{x0}" y1="{yy}" x2="{x1}" y2="{yy}" stroke="#e6ebef"/>',svg_text(x0-12,yy+4,t,11,"end","#586976")])
    bw=max(1,step*.7)
    for i,row in enumerate(rows):
        if row["prompt_tokens"] is None: continue
        x=x0+i*step
        ph=row["prompt_tokens"]*scale
        ch=row["completion_tokens"]*scale
        out.append(f'<rect x="{x:.1f}" y="{y0-ph:.1f}" width="{bw:.1f}" height="{ph:.1f}" fill="#315a7d"/>')
        out.append(f'<rect x="{x:.1f}" y="{y0-ph-ch:.1f}" width="{bw:.1f}" height="{ch:.1f}" fill="#68a88d"/>')
    out.extend([f'<rect x="{x0}" y="390" width="13" height="13" fill="#315a7d"/>',svg_text(x0+20,402,"Prompt",12),f'<rect x="{x0+100}" y="390" width="13" height="13" fill="#68a88d"/>',svg_text(x0+120,402,"Completion",12),svg_text(width/2,425,"Benchmark rank",12,"middle","#586976")])
    save_svg("tokens_by_rank.svg","".join(out))


def chart_cost(metrics):
    data=metrics["observed_cot_seed_42"]
    items=[("Input",data["estimated_input_cost_usd"],"#315a7d"),("Output",data["estimated_output_cost_usd"],"#68a88d")]
    total=data["estimated_cost_usd"]
    width,height=900,340
    scale=610/max(v for _,v,_ in items)
    out=[svg_start(width,height,"Estimated token cost by direction","Estimated from recorded token counts and the pricing rates recorded in experiment metadata; not provider billing.")]
    out.append(svg_text(width/2,66,"Groq published rates captured in run metadata; estimates may differ from invoiced cost",13,"middle","#586976"))
    for i,(label,val,color) in enumerate(items):
        y=120+i*65
        bar=val*scale
        out.extend([svg_text(205,y+22,label,15,"end"),f'<rect x="225" y="{y}" width="{bar:.2f}" height="32" rx="4" fill="{color}"/>',svg_text(238+bar,y+22,f"${val:.5f}",15)])
    out.append(svg_text(width/2,280,f"Estimated total: ${total:.5f} · {data['prompt_tokens']:,} input + {data['completion_tokens']:,} output tokens",16,"middle",weight="bold"))
    save_svg("estimated_cost.svg","".join(out))


def chart_seed_rates(metrics):
    entries = [item for item in metrics["observed_cot_by_seed"] if item["attempts"]]
    width, height = 900, max(300, 120 + len(entries) * 70)
    x0, maxw = 250, 500
    out = [svg_start(width, height, "CoT success rate by observed seed", "Complete-case success rates for seeds with completed responses; unobserved seeds are omitted, not scored as zero.")]
    out.append(svg_text(width/2,64,"Two observed seeds with different recorded benchmark hashes; not a cross-seed estimate",13,"middle","#586976"))
    for i, item in enumerate(entries):
        y = 110 + i * 70
        rate = item["success_rate_percent"]
        bar = maxw * rate / 100
        label = f"CoT seed {item['seed']}"
        note = f"{item['successes']}/{item['attempts']} · {rate:.2f}%"
        out.extend([
            svg_text(x0-15,y+22,label,15,"end"),
            f'<rect x="{x0}" y="{y}" width="{bar:.2f}" height="32" rx="4" fill="#315a7d"/>',
            svg_text(x0+bar+12,y+22,note,14),
        ])
    out.append(svg_text(width/2,height-25,"Complete-case rates; missing responses are excluded, not counted as failures.",12,"middle","#586976"))
    save_svg("cot_seed_comparison.svg","".join(out))


def chart_status(statuses):
    entries = [
        (row["condition"], int(row["completed_responses"]), row["status"])
        for row in statuses
    ]
    width, height = 1180, max(430, 150 + len(entries) * 34)
    x0, maxw = 400, 500
    out=[svg_start(width,height,"Experiment execution coverage (not success rate)","Completed responses out of 100 for each planned seed-condition; zero coverage is not zero solver performance.")]
    out.append(svg_text(width/2,64,"Counts are response coverage, not success rates; API-limited runs stop without imputing failures",13,"middle","#586976"))
    for i,(label,n,status) in enumerate(entries):
        y=100+i*34
        bar=maxw*n/100
        fill = "#315a7d" if n else "#c8d0d6"
        out.extend([svg_text(x0-15,y+19,label,11,"end"),f'<rect x="{x0}" y="{y}" width="{max(bar,2)}" height="22" rx="3" fill="{fill}"/>',svg_text(x0+bar+10,y+17,f"{n}/100 · {status}",11)])
    out.append(svg_text(width/2,height-20,"A zero-response condition is unmeasured; it does not imply zero solver accuracy.",12,"middle","#586976"))
    save_svg("experiment_coverage.svg","".join(out))


def chart_paper_context(metrics):
    width,height=1000,430
    out=[svg_start(width,height,"Published paper results and this partial run","Two separately labeled studies with different models and execution conditions; do not interpret as a controlled head-to-head comparison.")]
    out.append(svg_text(width/2,64,"Context only — model, provider, prompts, and benchmark snapshot differ",13,"middle","#586976"))
    out.append('<line x1="500" y1="95" x2="500" y2="385" stroke="#d6dde2" stroke-width="2"/>')
    out.append(svg_text(250,108,"Yao et al. (2023), reported",17,"middle",weight="bold"))
    out.append(svg_text(750,108,"This repository, observed",17,"middle",weight="bold"))
    left=[("CoT (single)",4,"#315a7d"),("ToT BFS, breadth 1",45,"#6f9ab6"),("ToT BFS, breadth 5",74,"#17805d")]
    for i,(label,value,color) in enumerate(left):
        y=142+i*62
        barw=300*value/100
        out.extend([svg_text(205,y+20,label,13,"end"),f'<rect x="220" y="{y}" width="{barw:.1f}" height="25" rx="3" fill="{color}"/>',svg_text(228+barw,y+18,f"{value}%",13)])
    rate=metrics["observed_cot_seed_42"]["success_rate_percent"]
    seed_1234 = next(item for item in metrics["observed_cot_by_seed"] if item["seed"] == 1234)
    out.extend([
        svg_text(750,148,"CoT, seed 42",14,"middle"),
        f'<rect x="595" y="160" width="{300*rate/100:.1f}" height="32" rx="5" fill="#315a7d"/>',
        svg_text(750,181,f"{rate:.2f}% · {metrics['observed_cot_seed_42']['successes']}/99",13,"middle","#ffffff","bold"),
        svg_text(750,225,"CoT, seed 1234",14,"middle"),
        f'<rect x="595" y="237" width="{300*seed_1234["success_rate_percent"]/100:.1f}" height="32" rx="5" fill="#6f9ab6"/>',
        svg_text(750,258,f"{seed_1234['success_rate_percent']:.2f}% · {seed_1234['successes']}/{seed_1234['attempts']}",13,"middle","#ffffff","bold"),
        svg_text(750,302,"ToT-BFS breadth 5: API limit before result",13,"middle","#8c4d21","bold"),
        svg_text(750,329,"Breadth ablation: not run (quota)",13,"middle","#8c4d21","bold"),
        svg_text(width/2,370,"Reference rates are the paper's findings; repository rates are a different, partial evaluation.",12,"middle","#586976"),
    ])
    save_svg("paper_context.svg","".join(out))


def diagram_svg(name,title,subtitle,width,height,nodes,edges,groups=()):
    out=[svg_start(width,height,title,subtitle)]
    for group in groups:
        x,y,w,h,label=group
        out.extend([f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#f7f9fb" stroke="#9aa9b3" stroke-width="2" stroke-dasharray="8 5"/>',svg_text(x+16,y+25,label,14,weight="bold")])
    out.append('<defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="9" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z" fill="#536b7b"/></marker></defs>')
    for edge in edges:
        x1,y1,x2,y2,label=edge
        out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#536b7b" stroke-width="2" marker-end="url(#arrow)"/>')
        if label:
            out.append(svg_text((x1+x2)/2,(y1+y2)/2-7,label,11,"middle","#425866"))
    for node in nodes:
        x,y,w,h,title,lines,fill=node
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="#315a7d" stroke-width="2"/>')
        out.append(svg_text(x+w/2,y+27,title,15,"middle",weight="bold"))
        for i,line in enumerate(lines):
            out.append(svg_text(x+w/2,y+49+i*18,line,12,"middle","#40515d"))
    save_svg(name,"".join(out))


def make_diagrams():
    diagram_svg("c4_context.svg","C4 — System context","People, external services, and the research-reproduction system",1050,480,[
        (35,190,190,105,"Researcher",["Runs experiments; reviews evidence"],"#edf3f8"),
        (360,150,320,180,"Game of 24 Reproduction",["Python CLI · CoT and ToT-BFS","validation · metrics · report assets"],"#dceaf4"),
        (815,65,200,105,"Groq API",["Hosted language-model inference"],"#f8eddf"),
        (815,300,200,105,"4nums source",["Live benchmark refresh only"],"#f8eddf"),
    ],[
        (225,240,360,240,"CLI options, credentials"),(680,205,815,125,"Prompts and responses"),(815,345,680,275,"Ranks 901–1000")
    ])
    diagram_svg("c4_containers.svg","C4 — Container view","Logical runtime and data containers inside the local project",1150,670,[
        (30,280,170,100,"Researcher",["CLI / shell"],"#edf3f8"),
        (265,85,230,125,"Experiment CLI",["run_cot","run_tot","comparison","ablation"],"#dceaf4"),
        (550,85,230,125,"Solver package",["CoT prompt/extract","ToT state/search"],"#dceaf4"),
        (550,290,230,125,"Validation & metrics",["AST/Fraction validator","classification/summaries"],"#e4f2e9"),
        (265,485,230,125,"Local files",["benchmark JSON","results JSON","static report"],"#f1edf7"),
        (865,85,250,125,"Groq API",["Chat completions","model selected by MODEL_ID"],"#f8eddf"),
        (865,390,250,125,"4nums",["Benchmark ranking page","builder fetches on demand"],"#f8eddf"),
    ],[
        (200,330,265,150,"commands"),(495,145,550,145,"dispatch"),(780,145,865,145,"model requests"),(665,210,665,290,"validate"),(550,365,495,535,"JSON outputs"),(865,450,495,560,"optional refresh")
    ],[(240,45,570,190,"Local Python project"),(240,445,570,205,"Local data and outputs")])
    diagram_svg("c4_components.svg","C4 — Component view","Core components and their responsibilities",1200,680,[
        (35,260,180,110,"CLI runners",["seed / breadth loop","load benchmark"],"#dceaf4"),
        (285,65,220,125,"CoT solver",["single response","extract final expression"],"#e7f0f7"),
        (285,250,220,155,"ToT-BFS solver",["expand exact states","sample ratings; prune"],"#e7f0f7"),
        (575,65,230,125,"Groq client",["env config","chat completions","usage + errors"],"#f8eddf"),
        (575,265,230,125,"Exact validator",["safe AST allow-list","Fraction + operand multiset"],"#e4f2e9"),
        (880,65,250,125,"Attempt evaluator",["valid / invalid / wrong","independent recheck"],"#e4f2e9"),
        (880,265,250,125,"Metrics & output",["seed summaries","JSON / costs / report"],"#f1edf7"),
        (285,490,220,100,"Benchmark utilities",["JSON/CSV load; normalize"],"#f1edf7"),
    ],[
        (215,315,285,125,"dispatch"),(215,315,285,310,""),(505,125,575,125,"prompts"),(505,325,575,325,"proposals / ratings"),(805,125,880,125,"response"),(805,325,880,125,"verdict"),(995,190,995,265,"classified attempt"),(880,325,805,325,""),(575,390,505,540,"load/write")
    ],[(260,35,560,395,"Solver and validation components"),(850,35,330,385,"Evaluation and outputs")])
    diagram_svg("data_flow.svg","Data flow — input to report","Observed solve and analysis pipeline; local arrows exclude the external benchmark refresh",1180,570,[
        (20,220,165,105,"Benchmark",["100 ranked puzzles"],"#f1edf7"),
        (235,220,185,105,"Runner",["load/normalize","seed and loop"],"#dceaf4"),
        (470,75,200,105,"CoT",["prompt → one response"],"#e7f0f7"),
        (470,260,200,125,"ToT-BFS",["equations → states","ratings → pruning"],"#e7f0f7"),
        (735,190,200,125,"Groq",["model output","usage metadata"],"#f8eddf"),
        (735,390,200,105,"Validator",["exact operands","exact value 24"],"#e4f2e9"),
        (1000,220,160,105,"Evidence",["rows, metrics","charts, report"],"#f1edf7"),
    ],[
        (185,270,235,270,"rows"),(420,240,470,125,"CoT"),(420,290,470,320,"ToT"),(670,125,735,225,"prompt"),(670,320,735,260,"requests"),(835,315,835,390,"expression"),(935,440,1000,295,"verdict"),(935,250,1000,250,"tokens/time")
    ])
    diagram_svg("control_flow.svg","Control flow — experiment execution","The execution guards and branches that determine recorded results",1120,690,[
        (390,75,340,65,"1 · Parse CLI options",["benchmark, seeds, breadth"],"#dceaf4"),
        (390,175,340,65,"2 · Load one benchmark",["normalize four positive integers"],"#dceaf4"),
        (390,275,340,65,"3 · Call solver per puzzle",["CoT: one response | ToT: BFS loop"],"#e7f0f7"),
        (390,375,340,65,"4 · Validate expression",["syntax, exact operands, equals 24"],"#e4f2e9"),
        (390,475,340,65,"5 · Store row and aggregate",["tokens, timing, outcome"],"#f1edf7"),
        (390,575,340,65,"6 · Write results",["stop this run on provider error"],"#f1edf7"),
        (40,300,235,95,"Provider API error",["HTTP 429 observed"],"#f8eddf"),
        (845,300,235,95,"No solver verdict",["unattempted ≠ failure"],"#f8eddf"),
    ],[
        (560,140,560,175,""),(560,240,560,275,""),(560,340,560,375,""),(560,440,560,475,""),(560,540,560,575,""),(390,305,275,340,"request fails"),(275,348,845,348,"stop remaining problems")
    ])


def write_mermaid_sources():
    sources={
        "c4_context.mmd":"""flowchart LR
  R[Researcher] -->|CLI options and local configuration| S[Game of 24 reproduction]
  B[4nums ranked puzzle source] -->|Optional live benchmark refresh| S
  S -->|Prompts| G[Groq API]
  G -->|Model responses and token usage| S
  S -->|JSON observations, metrics, charts| F[Local report assets]
  F --> R
""",
        "c4_containers.mmd":"""flowchart LR
  U[Researcher] --> CLI[Experiment CLI]
  CLI --> SOLVER[CoT and ToT-BFS solver package]
  SOLVER --> LLM[Groq client]
  LLM <--> API[Groq API]
  SOLVER --> V[Exact validator and evaluator]
  CLI --> D[Benchmark JSON or CSV]
  V --> O[Experiment JSON]
  O --> P[Static report and SVG charts]
""",
        "c4_components.mmd":"""flowchart TD
  Runner[Experiment runners] --> Cot[CoT solver]
  Runner --> Tot[ToT-BFS solver]
  Cot --> Client[Groq client]
  Tot --> Client
  Tot --> Expand[Proposal parsing and exact state expansion]
  Expand --> Rate[Sample state ratings]
  Rate --> Prune[Rank and breadth prune]
  Prune --> Expand
  Cot --> Validate[AST/Fraction validator]
  Tot --> Validate
  Validate --> Evaluate[Attempt evaluator]
  Evaluate --> Output[Metrics and result artifacts]
""",
        "data_flow.mmd":"""flowchart LR
  Benchmark --> Load[Load/normalize]
  Load --> Prompt[CoT or ToT prompt]
  Prompt --> API[Groq]
  API --> Response[Text + usage]
  Response --> Parse[Extract expression or parse equation]
  Parse --> State[Exact state and expression]
  State --> Validate[Independent validation]
  Validate --> Rows[Per-problem JSON rows]
  Rows --> Metrics[Metrics and CSV]
  Metrics --> Charts[SVG charts and report draft]
""",
        "control_flow.mmd":"""flowchart TD
  Start[Parse CLI options] --> Load[Load benchmark]
  Load --> Loop[For each requested puzzle]
  Loop --> Solve[Call selected solver]
  Solve --> Provider{Provider request succeeds?}
  Provider -->|No| RecordError[Record API error; stop this run]
  Provider -->|Yes| Validate[Validate final expression independently]
  Validate --> Record[Record result row and usage]
  Record --> More{More puzzles?}
  More -->|Yes| Loop
  More -->|No| Aggregate[Aggregate and write JSON]
  RecordError --> Aggregate
""",
    }
    for name,content in sources.items():
        (OUT/name).write_text(content,encoding="utf-8")


def write_report_files(metrics, rows, run):
    d=metrics["observed_cot_seed_42"]
    seed_1234=next(item for item in metrics["observed_cot_by_seed"] if item["seed"]==1234)
    seed_table="\n".join(
        f"| {item['seed']} | {item['successes']}/{item['attempts']} | "
        f"{item['success_rate_percent']:.2f}% | {item['coverage_percent']:.1f}% | {item['status']} |"
        if item["attempts"] else
        f"| {item['seed']} | Not estimable | Not estimable | 0.0% | {item['status']} |"
        for item in metrics["observed_cot_by_seed"]
    )
    outcome_summary=", ".join(
        f"{count} {reason.replace('_', ' ')}"
        for reason,count in sorted(d["outcomes_by_reason"].items())
    )
    all_cot_runs=metrics["observed_cot_by_seed"]
    cot_attempts=sum(item["attempts"] for item in all_cot_runs)
    cot_successes=sum(item["successes"] or 0 for item in all_cot_runs)
    cot_prompt_tokens=sum(item["prompt_tokens"] for item in all_cot_runs)
    cot_completion_tokens=sum(item["completion_tokens"] for item in all_cot_runs)
    cot_estimated_cost=sum(item["estimated_cost_usd"] or 0 for item in all_cot_runs)
    seed_42_hash=next(item["benchmark_sha256"] for item in all_cot_runs if item["seed"]==42)
    seed_1234_hash=next(item["benchmark_sha256"] for item in all_cot_runs if item["seed"]==1234)
    current_benchmark_hash=metrics["study"]["benchmark_sha256"]
    benchmark_hash_note=(
        f"**Benchmark provenance caveat:** seed 42 metadata records SHA-256 `{seed_42_hash}`, "
        f"while seed 1234 records `{seed_1234_hash}` and the current snapshot records "
        f"`{current_benchmark_hash}`. All 99 "
        "observed seed-42 number tuples align with the current benchmark, but the original "
        "full seed-42 input file is unavailable, so exact snapshot identity cannot be confirmed."
        if seed_42_hash != current_benchmark_hash or seed_1234_hash != current_benchmark_hash
        else "All observed CoT runs record the same benchmark hash as the checked-in snapshot."
    )
    lo,hi=(x*100 for x in d["wilson_95_percent_interval"])
    figures=[
        ("cot_seed_comparison.svg","Complete-case CoT success rates for observed seeds; this is not a ToT comparison."),
        ("cot_success_rate.svg","Observed CoT complete-case success rate, with descriptive Wilson interval."),
        ("cot_outcomes.svg","Mutually exclusive outcome categories among 99 completed responses for seed 42."),
        ("cot_coverage.svg","Completed-response coverage for the 100-puzzle benchmark."),
        ("outcomes_by_rank.svg","Audited outcomes across benchmark ranks 901–1000."),
        ("runtime_by_rank.svg","Per-response latency for completed CoT attempts."),
        ("tokens_by_rank.svg","Per-response prompt and completion token counts."),
        ("estimated_cost.svg","Estimated input/output token cost using run-recorded rates."),
        ("experiment_coverage.svg","Execution coverage by experiment condition; not performance."),
        ("paper_context.svg","Published paper rates and local partial results, separated to avoid implying a controlled comparison."),
    ]
    report=f"""# Game of 24: CoT vs. ToT-BFS — report-ready evidence

## Executive summary

This repository implements a partial reproduction of Yao et al. (2023), comparing a one-response chain-of-thought (CoT) solver with a Tree-of-Thoughts breadth-first search (ToT-BFS) solver on Game of 24. The available CoT evidence contains **{cot_successes} independently verified solutions from {cot_attempts} completed responses** across two observed seeds. Seed 42 achieved {d['successes']}/{d['attempts']} ({d['success_rate_percent']:.2f}%) and seed 1234 achieved {seed_1234['successes']}/{seed_1234['attempts']} ({seed_1234['success_rate_percent']:.2f}%). Seed 2026 has no completed responses. The seed-42 run missed one puzzle after HTTP 429. A ToT breadth-5 attempt also stopped at HTTP 429 before producing any completed problem response; the breadth ablation was not run. **No CoT-vs-ToT effect can be estimated.**

The saved CoT puzzle rows were aligned to benchmark ranks and revalidated independently against the checked-in expression validator: {metrics['audit_checks']['independent_expression_revalidation']}. These are partial CoT results from Groq `openai/gpt-oss-120b`, not a controlled replication of the paper's GPT-4 results.

{benchmark_hash_note}

A separate deterministic exact-arithmetic enumeration found and validator-checked a valid witness for all {metrics['benchmark_feasibility']['exactly_solvable']} benchmark puzzles. This confirms the benchmark instances are feasible under the stated rules; it is not an LLM result.

## Research question and design

The motivating question is whether explicit search over intermediate arithmetic states can improve Game of 24 solving over a single CoT generation. The paper describes the task as 100 hard instances selected from 4nums ranks 901–1000, with ToT breadth 5 and up to three thought steps. The reproduction code uses model-generated candidate equations, exact rational state transitions, language-model state ratings, and breadth pruning.

The checked-in benchmark is a timestamped live 4nums snapshot ({metrics['study']['benchmark_snapshot_utc']}), not the original frozen dataset. The run configuration recorded Groq model `{metrics['study']['model_id']}`, temperature {metrics['study']['temperature']}, and planned seeds {", ".join(map(str,metrics['study']['planned_seeds']))}. Python seeds do not seed provider generation.

## Results

| Measure | Observed value | Interpretation |
|---|---:|---|
| Benchmark puzzles | {metrics['coverage']['benchmark_problems']} | Ranks 901–1000 |
| Exact-oracle feasible | {metrics['benchmark_feasibility']['exactly_solvable']} / {metrics['benchmark_feasibility']['total_problems']} | Enumeration audit; not model performance |
| Completed CoT responses | {cot_attempts} / 300 planned across 3 seeds | Two seeds observed; one seed has no responses |
| Independently validated CoT solutions | {cot_successes} / {cot_attempts} | Pooled descriptive count; see per-seed rates below |
| Cross-seed mean / SD | Not reported | Run metadata records different benchmark hashes |
| ToT-BFS breadth 5 | 0 completed responses | Attempt stopped at API limit; not 0% success |
| Breadth ablation 1 / 3 / 5 | Not run | No performance measurements |
| Prompt / completion tokens | {cot_prompt_tokens:,} / {cot_completion_tokens:,} | Completed CoT calls across observed seeds |
| Estimated model usage cost | ${cot_estimated_cost:.5f} | Rate-based estimate, not billing |

### CoT results by seed

| Seed | Valid / completed | Complete-case rate | Coverage | Run status |
|---:|---:|---:|---:|---|
{seed_table}

{benchmark_hash_note} The seed-42 outcome breakdown is {outcome_summary}. Its single missing response is not treated as a solver failure.

For seed 42, the complete-case rate is 74/99 = 74.75%, with one missing puzzle; its benchmark-wide rate is bounded from 74% to 75% depending on that unknown outcome. Seed 1234 completed all 100 puzzles. These denominators are kept separate.

## Figures

""" + "\n".join(f"![{caption}](./{filename})\n" for filename,caption in figures) + f"""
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
"""
    (OUT/"academic_report.md").write_text(report,encoding="utf-8")

    methodology=f"""# Methods, scoring, and limitations

## Benchmark

The checked-in JSON contains 100 four-number problems labeled with ranks 901–1000 from the 4nums difficulty-ranking page. The snapshot metadata records **{metrics['study']['benchmark_snapshot_utc']}** and SHA-256 `{metrics['study']['benchmark_sha256']}`. The original paper describes these ranks as its hard-task subset, but this repository's data is a timestamped live snapshot, not a preserved copy of the exact historical paper inputs.

An auxiliary exhaustive solver recursively combines every pair of remaining exact rational values under all ordered applications of `+`, `-`, `*`, and nonzero division. It produced a witness for each of the 100 instances; every witness was checked by the project's exact AST/Fraction validator. This is a deterministic benchmark-feasibility audit, not a model score.

## Solvers

### CoT

One prompt asks the model to reason step by step and end with a marked final expression. The implementation extracts that line and evaluates the extracted expression independently. One model request is made per attempted puzzle.

### ToT-BFS

Each search state contains exact rational values and an equation history. For a nonterminal state, one model response proposes candidate next equations. Syntactically parsed equations are recomputed exactly, operand use is checked against the remaining multiset, and resulting states are rated using three model judgments (`sure`, `maybe`, `impossible`) mapped to 1, 0.5, and 0. Their mean is the heuristic score. The highest-rated `breadth` states survive to the next level, for at most three arithmetic operations. A terminal expression is reconstructed and independently validated. This is the implemented procedure; it should not be assumed to be byte-for-byte identical to the paper's prompts or original code.

## Scoring and denominators

The validator accepts integer literals, unary signs, and `+ - * /` only; computes with exact rational arithmetic; rejects division by zero; requires every input operand exactly once as a multiset; and requires the exact value 24. Complete-case rates are reported separately by seed: seed 42 is {d['successes']}/{d['attempts']} = {d['success_rate_percent']:.2f}%, and seed 1234 is {seed_1234['successes']}/{seed_1234['attempts']} = {seed_1234['success_rate_percent']:.2f}%. API failures before a solver result are missing outcomes, not failures. Seed 42 coverage is {metrics['coverage']['completed_attempts']}/{metrics['coverage']['benchmark_problems']} = {metrics['coverage']['completion_rate_percent']:.1f}%; seed 1234 coverage is 100%.

The seed-42 95% Wilson interval [{lo:.1f}%, {hi:.1f}%] treats completed puzzle outcomes as binomial observations. It is descriptive only. It does not model correlated puzzles, selection/missingness, provider/model sampling, or variation across seeds, and must not be presented as a confidence interval over repeated experimental runs. Cross-seed mean and SD are not reported because the saved seed metadata records different benchmark hashes.

## Token and cost accounting

Across completed CoT runs, the experiment stored {cot_prompt_tokens:,} prompt tokens and {cot_completion_tokens:,} completion tokens. Cost is estimated using the rates recorded in run metadata ({d['cost_rates_usd_per_million_tokens']['input']} USD/million input tokens and {d['cost_rates_usd_per_million_tokens']['output']} USD/million output tokens). The estimated total is ${cot_estimated_cost:.5f}; this is not an invoice or independent verification of the provider's actual charge.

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
"""
    (OUT/"methods_and_limitations.md").write_text(methodology,encoding="utf-8")

    readme=f"""# Report assets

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
"""
    (OUT/"README.md").write_text(readme,encoding="utf-8")

    outcome_lines="\n".join(f"| `{key}` | {count} | {count/d['attempts']*100:.2f}% |" for key,count in sorted(d["outcomes_by_reason"].items()))
    seed_summary_lines="\n".join(
        f"| {item['seed']} | {item['successes']}/{item['attempts']} | {item['success_rate_percent']:.2f}% | {item['coverage_percent']:.1f}% |"
        if item["attempts"] else
        f"| {item['seed']} | — | — | 0.0% |"
        for item in metrics["observed_cot_by_seed"]
    )
    metrics_md=f"""# Metrics ledger

## CoT results by seed

| Seed | Valid / completed | Complete-case rate | Coverage |
|---:|---:|---:|---:|
{seed_summary_lines}

Cross-seed mean and SD are not reported because the saved seed records have different benchmark hashes; see `metrics.json` and the report's provenance caveat. Seed 42 Wilson 95% interval: **{lo:.2f}%–{hi:.2f}%**; it is not an interval across random seeds.

## Seed-42 outcome classification

| Validator outcome | Count | Share of 99 completed |
|---|---:|---:|
{outcome_lines}

## Exact benchmark feasibility

The auxiliary exact oracle found a valid witness for all {metrics['benchmark_feasibility']['exactly_solvable']} of {metrics['benchmark_feasibility']['total_problems']} benchmark puzzles. The witnesses are included in `problem_results.csv`. This checks that all benchmark rows are solvable under the game rules; it is not an LLM accuracy metric.

## Runtime and usage (seed 42)

| Quantity | Value |
|---|---:|
| Row-level duration sum | {d['sum_row_elapsed_seconds']:.3f} s |
| Runner elapsed time (includes overhead) | {d['runner_elapsed_seconds']:.3f} s |
| Mean / median row duration | {d['mean_elapsed_seconds_per_attempt']:.3f} / {d['median_elapsed_seconds_per_attempt']:.3f} s |
| Prompt tokens | {d['prompt_tokens']:,} |
| Completion tokens | {d['completion_tokens']:,} |
| Estimated input cost | ${d['estimated_input_cost_usd']:.6f} |
| Estimated output cost | ${d['estimated_output_cost_usd']:.6f} |
| Estimated total cost | **${d['estimated_cost_usd']:.6f}** |

Cost estimate uses rates saved in the run metadata; actual provider billing is not verified.

Across both observed CoT seeds: {cot_prompt_tokens:,} prompt tokens, {cot_completion_tokens:,} completion tokens, and estimated cost ${cot_estimated_cost:.5f}.

## Missing-data and denominator reconciliation

For CoT seed 42, `results/cot.json` has 74/100 by the planned denominator and 74/99 among completed responses. The unattempted puzzle outcome is unknown; the benchmark-wide proportion is bounded from 74% to 75%. Seed 1234 is complete at 69/100. Seed 2026 has no observations.

The ToT breadth-5 attempt stopped at HTTP 429 before any completed response. Breadth ablation was not run. Both remain unmeasured, not zero.

## Integrity checks

{chr(10).join(f"- {key.replace('_',' ').capitalize()}: {value}" for key,value in metrics['audit_checks'].items())}
"""
    (OUT/"metrics.md").write_text(metrics_md,encoding="utf-8")

    junit=ET.parse(TEST_XML).getroot()
    suite=junit if junit.tag=="testsuite" else junit.find("testsuite")
    if suite is None:
        raise ValueError("JUnit XML has no testsuite element.")
    test_counts={key:int(suite.attrib.get(key,"0")) for key in ("tests","failures","errors","skipped")}
    test_summary=f"""# Test and verification record

Executed from the repository root:

```text
python -m pytest -q --junitxml=assets/test-results.xml
```

**Result: {test_counts['tests']-test_counts['failures']-test_counts['errors']-test_counts['skipped']} passed, {test_counts['failures']} failed, {test_counts['errors']} errors, {test_counts['skipped']} skipped** (total {test_counts['tests']}). Python {sys.version.split()[0]}; pytest JUnit record is included as `test-results.xml`.

Tests cover the exact arithmetic validator, CoT extraction and interfaces, ToT equation parsing/state logic/breadth pruning, evaluator metrics, benchmark utilities, and mocked runner integration. API-dependent behavior is tested with mocks; the test result does not imply live Groq availability or reproduce the paper's experimental results.

## Additional data audit

- All 100 benchmark rank labels were checked for contiguous ranks 901–1000.
- All {cot_attempts} recorded CoT rows across observed seeds matched their benchmark number quadruple and rank order.
- All {cot_attempts} expressions/statuses/reason labels were revalidated independently against the current exact validator.
- Seed 42's recorded benchmark hash differs from the checked-in snapshot hash; all 99 observed puzzle-number tuples still align.
- All 100 benchmark puzzles have an exact-oracle witness validated by the project evaluator.
- The one missing puzzle row is preserved explicitly in `problem_results.csv`.
- Cost, token, and time aggregates were recomputed from row data in `metrics.json`.
"""
    (OUT/"test_summary.md").write_text(test_summary,encoding="utf-8")

    gallery=["<!doctype html><html lang=\"en\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>Game of 24 report assets</title><style>body{font:16px system-ui;max-width:1200px;margin:2rem auto;padding:0 1rem;color:#1b2a36}figure{border:1px solid #d7dfe4;padding:1rem;margin:1.5rem 0}img{width:100%;height:auto}figcaption{color:#52616c;margin-top:.7rem}h1,h2{color:#183b56}</style><h1>Game of 24 — report figures</h1><p>Charts are computed from checked-in observations; ToT performance is not measured.</p>"]
    for filename,caption in figures:
        gallery.append(f'<figure><img src="{filename}" alt="{html.escape(caption)}"><figcaption>{html.escape(caption)}</figcaption></figure>')
    for filename,caption in [("c4_context.svg","C4 system context"),("c4_containers.svg","C4 container view"),("c4_components.svg","Component architecture"),("data_flow.svg","Data flow"),("control_flow.svg","Control flow")]:
        gallery.append(f'<figure><img src="{filename}" alt="{html.escape(caption)}"><figcaption>{html.escape(caption)}</figcaption></figure>')
    gallery.append("</html>")
    (OUT/"figures.html").write_text("\n".join(gallery)+"\n",encoding="utf-8")


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    metrics,rows,run=load_and_audit()
    write_json(OUT/"metrics.json",metrics)
    csv_fields=["rank","numbers","oracle_expression","attempt_status","solved","expression","reason","elapsed_seconds","prompt_tokens","completion_tokens"]
    csv_rows=[]
    for row in rows:
        csv_rows.append({**row,"numbers":" ".join(map(str,row["numbers"]))})
    write_csv(OUT/"problem_results.csv",csv_rows,csv_fields)
    statuses=[]
    for item in metrics["observed_cot_by_seed"]:
        statuses.append({
            "condition":f"CoT seed {item['seed']}",
            "planned_problems":100,
            "completed_responses":item["attempts"],
            "successes":item["successes"] if item["successes"] is not None else "",
            "status":item["status"],
        })
    tot_run=read_json(TOT_RESULTS)
    for seed in (42,1234,2026):
        is_attempted=seed==tot_run.get("seed")
        tot_rows=tot_run.get("rows",[]) if is_attempted else []
        statuses.append({
            "condition":f"ToT-BFS breadth 5 seed {seed}",
            "planned_problems":100,
            "completed_responses":len(tot_rows),
            "successes":sum(bool(row.get("solved")) for row in tot_rows) if tot_rows else "",
            "status":tot_run.get("status","unknown") if is_attempted else "not_attempted_quota_limit",
        })
    for breadth in (1,3,5):
        for seed in (42,1234,2026):
            statuses.append({
                "condition":f"ToT ablation breadth {breadth} seed {seed}",
                "planned_problems":100,
                "completed_responses":0,
                "successes":"",
                "status":"not_attempted_quota_limit",
            })
    write_csv(OUT/"experiment_status.csv",statuses,["condition","planned_problems","completed_responses","successes","status"])
    chart_outcomes(metrics)
    chart_coverage(metrics)
    chart_success(metrics)
    chart_rank_outcomes(rows)
    chart_runtime(rows,metrics)
    chart_tokens(rows)
    chart_cost(metrics)
    chart_seed_rates(metrics)
    chart_status(statuses)
    chart_paper_context(metrics)
    make_diagrams()
    write_mermaid_sources()
    write_report_files(metrics,rows,run)
    (OUT/"references.bib").write_text("""@inproceedings{yao2023tree,
  title     = {Tree of Thoughts: Deliberate Problem Solving with Large Language Models},
  author    = {Yao, Shunyu and Yu, Dian and Zhao, Jeffrey and Shafran, Izhak and Griffiths, Thomas L. and Cao, Yuan and Narasimhan, Karthik},
  booktitle = {Advances in Neural Information Processing Systems},
  year      = {2023},
  volume    = {36},
  url       = {https://arxiv.org/abs/2305.10601}
}
""",encoding="utf-8")
    inputs=[
        BENCHMARK,COT_RESULTS,COMPARISON,TOT_RESULTS,ABLATION_RESULTS,TEST_XML,
        OUT/"build_assets.py",OUT/"oracle.py",OUT/"test_oracle.py",
    ]
    provenance={
        "generated_utc":metrics["created_utc"],
        "generator":"assets/build_assets.py",
        "python":sys.version,
        "inputs":{str(path.relative_to(ROOT)):sha256(path) for path in inputs},
        "test_record":"assets/test-results.xml",
        "benchmark_sha256":metrics["study"]["benchmark_sha256"],
        "revalidation":"All observed CoT expressions checked with src.evaluator.evaluate_attempt.",
        "network_calls_made_by_generator":False,
    }
    write_json(OUT/"provenance.json",provenance)
    checksums=[]
    for path in sorted(OUT.rglob("*")):
        if path.is_file() and path.name != "SHA256SUMS.txt" and "__pycache__" not in path.parts:
            checksums.append(f"{sha256(path)}  {path.relative_to(OUT).as_posix()}")
    (OUT/"SHA256SUMS.txt").write_text("\n".join(checksums)+"\n",encoding="utf-8")
    print(f"Generated report assets in {OUT}")
    print(f"Observed CoT: {metrics['observed_cot_seed_42']['successes']}/{metrics['observed_cot_seed_42']['attempts']} valid; coverage {metrics['coverage']['completion_rate_percent']:.1f}%.")
    print(f"ToT status: {metrics['planned_experiments']['tot_bfs_breadth_5']['status']}; no performance estimate.")


if __name__=="__main__":
    main()
