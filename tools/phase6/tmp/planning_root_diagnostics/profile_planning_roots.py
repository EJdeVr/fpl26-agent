#!/usr/bin/env python3
"""Run a planning-only clustered-replication request and summarize roots.

This profiler starts the RapidWright worker, loads the artifact DCP, and calls
``clustered_replication_plan`` with sandbox disabled by default. It does not
apply the returned plan, run Vivado, or start a benchmark loop.
"""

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
        default=12,
        help="Number of selected/pruned roots to print.",
    )
    return parser.parse_args()


def root_selection(diagnostics: dict[str, Any]) -> dict[str, Any]:
    selection = diagnostics.get("planning_root_selection")
    return selection if isinstance(selection, dict) else {}


def tactic_counts(diagnostics: dict[str, Any]) -> dict[str, Any]:
    return {
        "ff": _summary_count(diagnostics, "ff_search_summary", "controlled_candidates_accepted"),
        "lut": _summary_count(diagnostics, "lut_search_summary", "candidate_topologies_accepted"),
        "short_cone": _summary_count(
            diagnostics,
            "short_cone_search_summary",
            "candidate_topologies_accepted",
        ),
        "equivalent_driver": _equivalent_driver_count(diagnostics),
    }


def _summary_count(diagnostics: dict[str, Any], summary_key: str, count_key: str) -> int:
    summary = diagnostics.get(summary_key)
    if not isinstance(summary, dict):
        return 0
    value = summary.get(count_key)
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _equivalent_driver_count(diagnostics: dict[str, Any]) -> int:
    costs = diagnostics.get("planning_root_costs")
    if not isinstance(costs, list):
        return 0
    total = 0
    for row in costs:
        if not isinstance(row, dict):
            continue
        value = row.get("equivalent_driver_candidates_accepted")
        if isinstance(value, int) and not isinstance(value, bool):
            total += max(0, value)
    return total


def build_report(args: argparse.Namespace) -> dict[str, Any]:
    result = run_planning_only(args)
    diagnostics = extract_planner_diagnostics(result)
    selection = root_selection(diagnostics)
    worker = result.get("worker_result") if isinstance(result.get("worker_result"), dict) else {}
    report = {
        "schema_version": 1,
        "tool": "profile_planning_roots",
        "mode": result.get("mode"),
        "sandbox": result.get("sandbox"),
        "artifact_dir": result.get("artifact_dir"),
        "dcp_path": result.get("dcp_path"),
        "action_id": result.get("action_id"),
        "worker_status": worker.get("status"),
        "rejection_reason": worker.get("rejection_reason"),
        "wall_time_sec": result.get("wall_time_sec"),
        "planning_root_budget_override": result.get("planning_root_budget_override"),
        "critical_path_count": result.get("critical_path_count"),
        "raw_branch_evidence": selection.get("raw_branch_evidence_count", 0),
        "unique_planning_roots": selection.get("unique_planning_root_count", 0),
        "selected_roots": selection.get("selected_planning_root_count", 0),
        "pruned_roots": selection.get("pruned_root_count", 0),
        "root_budget": selection.get("planning_root_budget", 0),
        "eligible_fmax_frontier_roots": selection.get(
            "eligible_fmax_frontier_root_count",
            0,
        ),
        "candidate_object_pool_count": diagnostics.get("candidate_object_pool_count", 0),
        "candidate_counts_by_tactic": tactic_counts(diagnostics),
        "top_selected_roots": _limited(selection.get("top_selected_roots"), args.top),
        "top_pruned_roots": _limited(selection.get("top_pruned_roots"), args.top),
        "planner_diagnostics": diagnostics,
    }
    return report


def _limited(value: Any, limit: int) -> list[Any]:
    if not isinstance(value, list):
        return []
    return value[: max(0, limit)]


def print_human(report: dict[str, Any]) -> None:
    for key in (
        "artifact_dir",
        "dcp_path",
        "action_id",
        "worker_status",
        "rejection_reason",
        "wall_time_sec",
        "planning_root_budget_override",
        "critical_path_count",
        "raw_branch_evidence",
        "unique_planning_roots",
        "eligible_fmax_frontier_roots",
        "selected_roots",
        "pruned_roots",
        "root_budget",
        "candidate_object_pool_count",
    ):
        print(f"{key}: {report.get(key)}")
    print("candidate_counts_by_tactic:")
    for tactic, count in dict(report.get("candidate_counts_by_tactic") or {}).items():
        print(f"  {tactic}: {count}")
    print("top_selected_roots:")
    for root in report.get("top_selected_roots", []):
        if not isinstance(root, dict):
            continue
        print(
            "  "
            + f"rank={root.get('rank')} score={root.get('cheap_score')} "
            + f"reason={root.get('selection_reason')} key={root.get('planning_root_key')}"
        )
    print("top_pruned_roots:")
    for root in report.get("top_pruned_roots", []):
        if not isinstance(root, dict):
            continue
        print(
            "  "
            + f"rank={root.get('rank')} score={root.get('cheap_score')} "
            + f"reason={root.get('prune_reason')} key={root.get('planning_root_key')}"
        )


def main() -> int:
    args = parse_args()
    report = build_report(args)
    write_report(report, args.output_json)
    print_human(report)
    if report.get("worker_status") not in {"ok", "error"}:
        print(json.dumps(report, indent=2, sort_keys=True))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(safe_main(main))
