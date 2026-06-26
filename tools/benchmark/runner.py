from __future__ import annotations

import argparse
import shutil
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fpl26_agent.actions import build_default_action_registry
from fpl26_agent.config import discover_rapidwright_jar
from fpl26_agent.utils.json_io import write_json_atomic

try:
    from .dcp_retention import DcpRetentionOptions
    from .discovery import discover_benchmark_cases
    from .manifest import (
        FEATURE_EXTRACTION_SCENARIO,
        LIMIT_DEFAULT_SENTINEL,
        benchmark_specs_from_inputs,
        load_manifest,
        run_settings_from_inputs,
        scenario_specs_from_inputs,
    )
    from .runtime_bridge import run_one_scenario
    from .reporting import write_run_report
    from .summary import print_summary_table, summary_row, write_summary
except ImportError:  # pragma: no cover - direct script loading path
    from dcp_retention import DcpRetentionOptions
    from discovery import discover_benchmark_cases
    from manifest import (
        FEATURE_EXTRACTION_SCENARIO,
        LIMIT_DEFAULT_SENTINEL,
        benchmark_specs_from_inputs,
        load_manifest,
        run_settings_from_inputs,
        scenario_specs_from_inputs,
    )
    from runtime_bridge import run_one_scenario
    from reporting import write_run_report
    from summary import print_summary_table, summary_row, write_summary


TOOL_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOL_DIR.parents[1]
JAVA_SOURCE_ROOT = REPO_ROOT / "java" / "rw_worker" / "src" / "main" / "java"


@dataclass(frozen=True)
class BenchmarkRunResult:
    exit_code: int
    run_id: str
    records_json: Path
    summary_path: Path
    records: tuple[dict[str, Any], ...]


def run_benchmark(args: argparse.Namespace) -> BenchmarkRunResult:
    manifest = load_manifest(args.manifest) if args.manifest else {}
    run_settings = run_settings_from_inputs(args, manifest)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output_dir = run_settings.output_dir.resolve()
    work_dir = run_settings.work_dir.resolve()
    compile_worker_mode = run_settings.compile_worker
    dcp_retention = DcpRetentionOptions(
        save_output_dcp=run_settings.save_output_dcp,
        save_scratch_dcps=run_settings.save_scratch_dcps,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    run_output_dir = output_dir / run_id
    run_output_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    records_json = args.records.resolve() if args.records else run_output_dir / "control_loop_benchmark.json"
    summary_path = args.summary.resolve() if args.summary else run_output_dir / "control_loop_benchmark.md"
    benchmark_specs = benchmark_specs_from_inputs(args, manifest)
    scenario_specs = scenario_specs_from_inputs(args, manifest)
    action_registry = build_default_action_registry()
    default_max_iterations = run_settings.max_iterations

    dcp_cases, skipped_dcp_paths = discover_benchmark_cases(
        benchmark_specs,
        benchmarks_root=args.benchmarks_root.resolve(),
        max_dcps=args.max_dcps,
        include_output_dcps=args.include_output_dcps,
        dry_run=args.dry_run,
    )
    print(f"Repo root: {REPO_ROOT}")
    print(f"Benchmark root: {args.benchmarks_root.resolve()}")
    print(f"DCP count: {len(dcp_cases)}")
    print(f"Scenarios: {', '.join(spec.id for spec in scenario_specs)}")
    print(f"Mode: {'dry-run' if args.dry_run else 'real tools'}")
    print(
        "DCP retention: "
        f"output={'keep' if dcp_retention.save_output_dcp else 'delete'}, "
        f"scratch={'keep' if dcp_retention.save_scratch_dcps else 'delete'}"
    )
    print(f"Diagnostics profile: {run_settings.diagnostics_profile}")
    print(
        "Boundary request replay: "
        f"{'enabled' if run_settings.replay_boundary_requests else 'disabled'}"
    )
    if skipped_dcp_paths:
        print(
            "Skipped generated Output/Scratch DCPs: "
            f"{len(skipped_dcp_paths)} (use --include-output-dcps to include them)"
        )
    print(f"Records output: {records_json}")
    print(f"Summary output: {summary_path}")
    if not dcp_cases:
        print("No DCP files found.")
        return BenchmarkRunResult(
            exit_code=1,
            run_id=run_id,
            records_json=records_json,
            summary_path=summary_path,
            records=(),
        )

    worker_classpath = None if args.dry_run else prepare_worker_classpath(work_dir, compile_worker_mode)
    records: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    exit_code = 0
    for dcp_index, (benchmark_spec, dcp_path) in enumerate(dcp_cases, start=1):
        for scenario_index, scenario_spec in enumerate(scenario_specs, start=1):
            record = run_one_scenario(
                dcp_path=dcp_path,
                dcp_index=dcp_index,
                dcp_total=len(dcp_cases),
                scenario_spec=scenario_spec,
                scenario_index=scenario_index,
                scenario_total=len(scenario_specs),
                config_path=args.config,
                run_id=run_id,
                output_dir=output_dir,
                work_dir=work_dir,
                max_iterations=scenario_iterations(default_max_iterations, scenario_spec),
                worker_classpath=worker_classpath,
                strict_policy=args.strict_policy,
                command_timeout_sec=(
                    None
                    if args.vivado_command_timeout_sec is LIMIT_DEFAULT_SENTINEL
                    else args.vivado_command_timeout_sec
                ),
                command_timeout_override=(
                    args.vivado_command_timeout_sec is not LIMIT_DEFAULT_SENTINEL
                ),
                benchmark_spec=benchmark_spec,
                dry_run=args.dry_run,
                action_registry=action_registry,
                dcp_retention=dcp_retention,
                diagnostics_profile=run_settings.diagnostics_profile,
                replay_boundary_requests=run_settings.replay_boundary_requests,
                llm_debug=run_settings.llm_debug,
                llm_prompt_timeout_sec=run_settings.llm_prompt_timeout_sec,
                llm_codex_cli_executable=run_settings.llm_codex_cli_executable,
                llm_codex_reasoning_effort=run_settings.llm_codex_reasoning_effort,
                llm_openrouter_api_key=run_settings.llm_openrouter_api_key,
                llm_openrouter_model=run_settings.llm_openrouter_model,
                llm_openrouter_reasoning_effort=(
                    run_settings.llm_openrouter_reasoning_effort
                ),
                llm_openrouter_api_url=run_settings.llm_openrouter_api_url,
                llm_max_feature_request_rounds_per_iteration=(
                    run_settings.llm_max_feature_request_rounds_per_iteration
                ),
                llm_print_conversation=run_settings.llm_print_conversation,
                llm_print_previous_attempts=(
                    run_settings.llm_print_previous_attempts
                ),
            )
            records.append(record)
            rows.append(summary_row(record))
            write_json_atomic(records_json, records)
            print_scenario_record(record)
            if record["status"] == "failed":
                exit_code = 2

    write_summary(summary_path, records, rows, skipped_dcp_paths=skipped_dcp_paths)
    report_paths = write_run_report(
        run_output_dir / "report",
        records,
        title="Recipe Portfolio Benchmark Report",
    )
    print("\nSummary")
    print_summary_table(rows)
    print(f"\nWrote records: {records_json}")
    print(f"Wrote summary: {summary_path}")
    print(f"Wrote report: {report_paths['summary_md']}")
    return BenchmarkRunResult(
        exit_code=exit_code,
        run_id=run_id,
        records_json=records_json,
        summary_path=summary_path,
        records=tuple(records),
    )


def prepare_worker_classpath(
    work_dir: Path,
    compile_worker_mode: str,
) -> list[Path] | None:
    if compile_worker_mode == "never":
        return None
    if shutil.which("javac") is None:
        if compile_worker_mode == "always":
            raise RuntimeError("javac is required by --compile-worker always but was not found")
        print("javac not found; using configured RapidWright worker classpath.")
        return None
    classes_dir = work_dir / "rw_worker_classes"
    classes_dir.mkdir(parents=True, exist_ok=True)
    sources = [str(path) for path in JAVA_SOURCE_ROOT.rglob("*.java")]
    if not sources:
        raise FileNotFoundError(f"No Java worker sources found under {JAVA_SOURCE_ROOT}")
    rapidwright_jar = discover_rapidwright_jar()
    started = time.perf_counter()
    subprocess.run(
        ["javac", "-cp", str(rapidwright_jar), "-d", str(classes_dir), *sources],
        check=True,
        text=True,
        capture_output=True,
    )
    elapsed = time.perf_counter() - started
    print(f"Compiled RapidWright worker into {classes_dir} in {elapsed:.3f}s")
    return [classes_dir, rapidwright_jar]


def scenario_iterations(value: int | None | str, scenario) -> int | None:
    selected = scenario.max_iterations if scenario.max_iterations is not None else value
    if scenario.id == FEATURE_EXTRACTION_SCENARIO:
        if selected is not LIMIT_DEFAULT_SENTINEL and selected not in (None, 0):
            raise ValueError("feature_extraction scenario requires max_iterations 0")
        return 0
    if selected is LIMIT_DEFAULT_SENTINEL:
        return 4 if scenario.action_id is None else 1
    if selected is not None:
        if selected <= 0:
            raise ValueError("--max-iterations must be positive when provided")
        return selected
    return None


def print_scenario_record(record: dict[str, Any]) -> None:
    print(f"Benchmark: {record['benchmark_id']}")
    print(f"Scenario: {record['scenario']}")
    print(f"Status: {record['status']}")
    print(f"Elapsed: {record['elapsed_sec']:.3f}s")
    print(f"Candidates: {record['candidate_count']}")
    print(f"Promoted: {record['promoted_count'] if record['promoted_count'] is not None else ''}")
    print(f"Accepted neutral: {record.get('accepted_neutral_count') if record.get('accepted_neutral_count') is not None else ''}")
    print(f"Stop reason: {record['stop_reason'] or ''}")
    print(f"Vivado opens: {record['event_counts']['vivado_open_checkpoint_count']}")
    print(f"RW reloads: {record['event_counts']['rw_reload_count']}")
    print(f"Legacy detour worker plan calls: {record['event_counts']['rw_detour_move_plan_call_count']}")
    print(f"Legacy detour worker apply calls: {record['event_counts']['rw_detour_move_apply_call_count']}")
    print(f"Timeline: {record['timeline_md']}")
    if record["failures"]:
        print(f"Failures: {'; '.join(record['failures'])}")
    if record["warnings"]:
        print(f"Warnings: {'; '.join(record['warnings'])}")
