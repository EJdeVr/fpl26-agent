#!/usr/bin/env python3
"""Run planning-only diagnostics and print per-root cost/value evidence."""

from __future__ import annotations

import argparse
import json
from typing import Any

from _planning_profile_common import (
    add_common_args,
    extract_planner_diagnostics,
    run_planning_only,
    safe_main,
    write_report,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    add_common_args(parser)
    parser.add_argument(
        "--top",
        type=int,
        default=32,
        help="Number of per-root rows to print.",
    )
    return parser.parse_args()


def root_cost_rows(diagnostics: dict[str, Any]) -> list[dict[str, Any]]:
    rows = diagnostics.get("planning_root_costs")
    if not isinstance(rows, list):
        return []
    clean = [row for row in rows if isinstance(row, dict)]
    return sorted(
        clean,
        key=lambda row: (
            _int(row.get("planning_root_rank"), 10**9),
            -_float(row.get("runtime_ms")),
            str(row.get("planning_root_key") or ""),
        ),
    )


def _int(value: Any, default: int) -> int:
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return default


def _float(value: Any) -> float:
    if isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return 0.0


def build_report(args: argparse.Namespace) -> dict[str, Any]:
    result = run_planning_only(args)
    diagnostics = extract_planner_diagnostics(result)
    worker = result.get("worker_result") if isinstance(result.get("worker_result"), dict) else {}
    rows = root_cost_rows(diagnostics)
    report = {
        "schema_version": 1,
        "tool": "profile_planner_root_costs",
        "mode": result.get("mode"),
        "sandbox": result.get("sandbox"),
        "artifact_dir": result.get("artifact_dir"),
        "dcp_path": result.get("dcp_path"),
        "action_id": result.get("action_id"),
        "worker_status": worker.get("status"),
        "rejection_reason": worker.get("rejection_reason"),
        "wall_time_sec": result.get("wall_time_sec"),
        "planning_root_budget_override": result.get("planning_root_budget_override"),
        "root_cost_count": len(rows),
        "total_root_runtime_ms": round(
            sum(_float(row.get("runtime_ms")) for row in rows),
            6,
        ),
        "total_generated_candidates": sum(
            _int(row.get("candidate_count_generated"), 0) for row in rows
        ),
        "roots_contributing_to_final_pool": sum(
            1 for row in rows if row.get("contributed_to_final_candidate_pool") is True
        ),
        "max_contributing_root_rank": max(
            (
                _int(row.get("planning_root_rank"), 0)
                for row in rows
                if row.get("contributed_to_final_candidate_pool") is True
            ),
            default=0,
        ),
        "root_costs": rows,
        "planner_diagnostics": diagnostics,
    }
    return report


def print_human(report: dict[str, Any], *, top: int) -> None:
    for key in (
        "artifact_dir",
        "dcp_path",
        "action_id",
        "worker_status",
        "rejection_reason",
        "wall_time_sec",
        "planning_root_budget_override",
        "root_cost_count",
        "total_root_runtime_ms",
        "total_generated_candidates",
        "roots_contributing_to_final_pool",
        "max_contributing_root_rank",
    ):
        print(f"{key}: {report.get(key)}")
    diagnostics = report.get("planner_diagnostics")
    if isinstance(diagnostics, dict):
        ff_summary = diagnostics.get("ff_search_summary")
        if isinstance(ff_summary, dict):
            cache = ff_summary.get("ff_cache")
            if isinstance(cache, dict) and cache:
                print(
                    "ff_cache: "
                    + " ".join(
                        f"{key}={cache.get(key)}"
                        for key in (
                            "source_feasibility_hits",
                            "source_feasibility_misses",
                            "placement_index_hits",
                            "placement_index_misses",
                            "placement_alternative_hits",
                            "placement_alternative_misses",
                            "plan_assessment_hits",
                            "plan_assessment_misses",
                        )
                    )
                )
    print("root_costs:")
    for row in report.get("root_costs", [])[: max(0, top)]:
        if not isinstance(row, dict):
            continue
        attempts = row.get("tactic_attempts")
        attempts_text = ",".join(attempts) if isinstance(attempts, list) else ""
        print(
            "  "
            + f"rank={row.get('planning_root_rank')} "
            + f"runtime_ms={row.get('runtime_ms')} "
            + f"generated={row.get('candidate_count_generated')} "
            + f"accepted={row.get('accepted_count')} "
            + f"rejected={row.get('rejected_count')} "
            + f"best={row.get('best_candidate_score')} "
            + f"final_pool={row.get('contributed_to_final_candidate_pool')} "
            + f"attempts={attempts_text} "
            + f"key={row.get('planning_root_key')}"
        )
        ff_feasibility_checks = _int(row.get("ff_feasibility_check_count"), 0)
        if (
            ff_feasibility_checks > 0
            or _int(row.get("ff_candidates_evaluated"), 0) > 0
            or _int(row.get("ff_candidates_rejected"), 0) > 0
        ):
            print(
                "    ff "
                + f"feasibility={row.get('ff_feasibility_status')}:"
                + f"{row.get('ff_feasibility_rejection_reason')} "
                + f"feasibility_checks={row.get('ff_feasibility_check_count')} "
                + f"feasibility_rejected={row.get('ff_feasibility_rejected_count')} "
                + f"eval={row.get('ff_candidates_evaluated')} "
                + f"accepted={row.get('ff_candidates_accepted')} "
                + f"rejected={row.get('ff_candidates_rejected')} "
                + f"dominant_reject={row.get('ff_dominant_rejection_reason')}:"
                + f"{row.get('ff_dominant_rejection_count')} "
                + f"partitions={row.get('ff_raw_partition_count')}/"
                + f"{row.get('ff_oriented_partition_count')}/"
                + f"{row.get('ff_bounded_partition_count')} "
                + f"placement_gen={row.get('ff_placement_alternatives_generated')} "
                + f"placement_valid={row.get('ff_placement_alternatives_valid')} "
                + f"frontier_kept={row.get('ff_placement_frontier_kept_count')} "
                + f"assessment_calls={row.get('ff_assessment_calls')} "
                + f"assessment_ms={row.get('ff_assessment_ms')} "
                + f"stream_stopped={row.get('ff_streaming_stopped')} "
                + f"stream_skipped={row.get('ff_streaming_skipped_alternative_count')} "
                + f"deduped={row.get('ff_exact_duplicate_plan_deduped_count')}"
            )
            streaming_reasons = row.get("ff_streaming_stop_reasons")
            if isinstance(streaming_reasons, dict) and streaming_reasons:
                ranked = sorted(
                    streaming_reasons.items(),
                    key=lambda item: (-_int(item[1], 0), str(item[0])),
                )
                text = ", ".join(f"{key}={value}" for key, value in ranked[:6])
                print(f"    ff_streaming_stop_reasons: {text}")
            reasons = row.get("ff_rejections_by_reason")
            if isinstance(reasons, dict) and reasons:
                ranked = sorted(
                    reasons.items(),
                    key=lambda item: (-_int(item[1], 0), str(item[0])),
                )
                text = ", ".join(f"{key}={value}" for key, value in ranked[:6])
                print(f"    ff_rejections_by_reason: {text}")
            feasibility_reasons = row.get("ff_feasibility_rejections_by_reason")
            if isinstance(feasibility_reasons, dict) and feasibility_reasons:
                ranked = sorted(
                    feasibility_reasons.items(),
                    key=lambda item: (-_int(item[1], 0), str(item[0])),
                )
                text = ", ".join(f"{key}={value}" for key, value in ranked[:6])
                print(f"    ff_feasibility_rejections_by_reason: {text}")
            feasibility_samples = row.get("ff_feasibility_evidence")
            if isinstance(feasibility_samples, list) and feasibility_samples:
                sample = feasibility_samples[0]
                if isinstance(sample, dict):
                    print(
                        "    ff_feasibility_sample: "
                        + f"movable_data={sample.get('movable_data_sink_count')} "
                        + f"critical_movable={sample.get('critical_sink_movable')} "
                        + f"d_boundary={sample.get('data_boundary_classification')} "
                        + f"d_source={sample.get('data_source_classification')}/"
                        + f"{sample.get('data_source_planner_decision')}"
                    )


def main() -> int:
    args = parse_args()
    report = build_report(args)
    write_report(report, args.output_json)
    print_human(report, top=args.top)
    if report.get("worker_status") not in {"ok", "error"}:
        print(json.dumps(report, indent=2, sort_keys=True))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(safe_main(main))
