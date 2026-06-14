from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


SAFE_ARTIFACT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")


@dataclass(frozen=True)
class ScenarioRunPaths:
    output_root: Path
    scratch_root: Path
    artifact_root: Path
    log_root: Path
    preserved_candidate_root: Path
    official_output: Path
    worker_home: Path
    timeline_json: Path
    timeline_md: Path
    timeline_jsonl: Path
    candidates_jsonl: Path
    custom_action_failures_jsonl: Path
    metrics_before_json: Path
    metrics_after_json: Path
    planner_trace_jsonl: Path
    llm_conversations_jsonl: Path
    tool_calls_json: Path
    scenario_summary_json: Path
    scenario_summary_md: Path


def scenario_paths(
    output_dir: Path,
    work_dir: Path,
    *,
    run_id: str,
    benchmark_id: str,
    scenario: str,
) -> ScenarioRunPaths:
    output_root = output_dir / run_id / benchmark_id / scenario
    scratch_root = work_dir / run_id / benchmark_id / scenario / "scratch"
    artifact_root = output_root / "artifacts"
    log_root = output_root / "logs"
    return ScenarioRunPaths(
        output_root=output_root.resolve(),
        scratch_root=scratch_root.resolve(),
        artifact_root=artifact_root.resolve(),
        log_root=log_root.resolve(),
        preserved_candidate_root=(output_root / "preserved_candidates").resolve(),
        official_output=(output_root / "official_output.dcp").resolve(),
        worker_home=(work_dir / run_id / benchmark_id / scenario / "rw_worker_home").resolve(),
        timeline_json=(log_root / "timeline.json").resolve(),
        timeline_md=(log_root / "timeline.md").resolve(),
        timeline_jsonl=(output_root / "timeline.jsonl").resolve(),
        candidates_jsonl=(output_root / "candidates.jsonl").resolve(),
        custom_action_failures_jsonl=(output_root / "custom_action_failures.jsonl").resolve(),
        metrics_before_json=(output_root / "metrics_before.json").resolve(),
        metrics_after_json=(output_root / "metrics_after.json").resolve(),
        planner_trace_jsonl=(output_root / "planner_trace.jsonl").resolve(),
        llm_conversations_jsonl=(artifact_root / "llm_conversations.jsonl").resolve(),
        tool_calls_json=(output_root / "tool_calls.json").resolve(),
        scenario_summary_json=(output_root / "summary.json").resolve(),
        scenario_summary_md=(output_root / "summary.md").resolve(),
    )


def validate_artifact_id(value: str) -> None:
    if not SAFE_ARTIFACT_ID_PATTERN.fullmatch(value):
        raise ValueError(
            "Benchmark ID must contain only letters, digits, '.', '_', or '-' "
            f"because candidate artifacts use it in append-only paths: {value!r}"
        )


def filesystem_safe_id(value: str) -> str:
    safe = "".join(char if char.isalnum() or char in "._-" else "_" for char in value)
    return safe or "benchmark"
