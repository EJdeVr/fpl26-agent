from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


TOOL_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOL_DIR.parents[1]


def write_summary(
    path: Path,
    records: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    *,
    skipped_dcp_paths: list[Path],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("# Control Loop Recipe Portfolio Benchmark\n\n")
        handle.write(f"- Generated UTC: {now_utc()}\n")
        handle.write(f"- Repo root: `{REPO_ROOT}`\n")
        handle.write("- Public input DCPs are copied into isolated official outputs; original inputs must not mutate.\n")
        handle.write("- This benchmark records control-loop behavior, tool calls, candidate artifacts, and promotion safety evidence.\n")
        handle.write(f"- Skipped generated Output/Scratch DCPs: `{len(skipped_dcp_paths)}`\n\n")
        handle.write("## Scenario Summary\n\n")
        handle.write(
            "| Benchmark | Scenario | Status | Elapsed(s) | Candidates | Custom Failures | Promoted | Neutral | Plans | Applies | Stop | Vivado Opens | RW Reloads | Error |\n"
        )
        handle.write("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|\n")
        for row in rows:
            handle.write(
                f"| `{row['benchmark_id']}` | `{row['scenario']}` | {row['status']} | "
                f"{row['elapsed_sec']:.3f} | {row['candidate_count']} | "
                f"{row.get('custom_action_failure_count', 0)} | "
                f"{row['promoted_count'] if row['promoted_count'] is not None else ''} | "
                f"{row['accepted_neutral_count'] if row['accepted_neutral_count'] is not None else ''} | "
                f"{row['rw_detour_move_plan_call_count']} | "
                f"{row['rw_detour_move_apply_call_count']} | "
                f"{row['stop_reason'] or ''} | {row['vivado_open_checkpoint_count']} | "
                f"{row['rw_reload_count']} | {compact_error(row['error'])} |\n"
            )
        handle.write("\n## Details\n\n")
        for record in records:
            handle.write(f"### `{record['benchmark_id']}` / `{record['scenario']}`\n\n")
            handle.write(f"- Status: `{record['status']}`\n")
            handle.write(f"- Input DCP: `{record['input_dcp']}`\n")
            handle.write(f"- Official output: `{record['official_output']}`\n")
            handle.write(f"- Timeline JSON: `{record['timeline_json']}`\n")
            handle.write(f"- Timeline Markdown: `{record['timeline_md']}`\n")
            handle.write(f"- Scenario summary: `{record['scenario_summary_md']}`\n")
            handle.write(f"- Stop reason: `{record['stop_reason'] or ''}`\n")
            handle.write(f"- Candidate count: `{record['candidate_count']}`\n")
            handle.write(f"- Custom action failure count: `{record.get('custom_action_failure_count', 0)}`\n")
            if record.get("custom_action_failures_jsonl"):
                handle.write(f"- Custom action failures JSONL: `{record['custom_action_failures_jsonl']}`\n")
            handle.write(f"- Promoted count: `{record['promoted_count'] if record['promoted_count'] is not None else ''}`\n")
            handle.write(f"- Accepted neutral count: `{record['accepted_neutral_count'] if record.get('accepted_neutral_count') is not None else ''}`\n")
            handle.write(f"- Legacy detour worker plan calls: `{record['event_counts']['rw_detour_move_plan_call_count']}`\n")
            handle.write(f"- Legacy detour worker apply calls: `{record['event_counts']['rw_detour_move_apply_call_count']}`\n")
            if record["failures"]:
                handle.write(f"- Failures: `{'; '.join(record['failures'])}`\n")
            if record["warnings"]:
                handle.write(f"- Warnings: `{'; '.join(record['warnings'])}`\n")
            handle.write("- Event counts:\n")
            for key, value in record["event_counts"].items():
                if isinstance(value, list):
                    handle.write(f"  - `{key}`: `{len(value)}`\n")
                else:
                    handle.write(f"  - `{key}`: `{value}`\n")
            handle.write("\n")


def summary_row(record: dict[str, Any]) -> dict[str, Any]:
    counts = record["event_counts"]
    return {
        "benchmark_id": record["benchmark_id"],
        "scenario": record["scenario"],
        "status": record["status"],
        "elapsed_sec": record["elapsed_sec"],
        "candidate_count": record["candidate_count"],
        "custom_action_failure_count": record.get("custom_action_failure_count", 0),
        "promoted_count": record["promoted_count"],
        "accepted_neutral_count": record.get("accepted_neutral_count"),
        "stop_reason": record["stop_reason"],
        "vivado_open_checkpoint_count": counts["vivado_open_checkpoint_count"],
        "rw_reload_count": counts["rw_reload_count"],
        "rw_detour_move_plan_call_count": counts["rw_detour_move_plan_call_count"],
        "rw_detour_move_apply_call_count": counts["rw_detour_move_apply_call_count"],
        "error": record["error"],
    }


def print_summary_table(rows: list[dict[str, Any]]) -> None:
    headers = ("Benchmark", "Scenario", "Status", "Elapsed(s)", "Candidates", "CustomFail", "Promoted", "Neutral", "Plans", "Applies", "Opens", "RWReloads", "Error")
    print(" | ".join(headers))
    print(" | ".join("-" * len(header) for header in headers))
    for row in rows:
        print(
            " | ".join(
                (
                    row["benchmark_id"],
                    row["scenario"],
                    row["status"],
                    f"{row['elapsed_sec']:.3f}",
                    str(row["candidate_count"]),
                    str(row.get("custom_action_failure_count", 0)),
                    str(row["promoted_count"] if row["promoted_count"] is not None else ""),
                    str(row["accepted_neutral_count"] if row["accepted_neutral_count"] is not None else ""),
                    str(row["rw_detour_move_plan_call_count"]),
                    str(row["rw_detour_move_apply_call_count"]),
                    str(row["vivado_open_checkpoint_count"]),
                    str(row["rw_reload_count"]),
                    compact_error(row["error"]),
                )
            )
        )


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def compact_error(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\n", " ")
    if len(text) > 100:
        return text[:97] + "..."
    return text


def json_ready(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(item) for item in value]
    return value
