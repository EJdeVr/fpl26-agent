from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


TOOL_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOL_DIR.parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from fpl26_agent.config import AgentConfig, discover_rapidwright_jar, load_config
from fpl26_agent.features.snapshot import build_feature_snapshot
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient, RwWorkerClientError
from fpl26_agent.sessions.vivado_session import VivadoSession, VivadoSessionError
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint


DEFAULT_OUTPUT_DIR = TOOL_DIR / "outputs"
DEFAULT_WORK_DIR = TOOL_DIR / "_work"
JAVA_SOURCE_ROOT = REPO_ROOT / "java" / "rw_worker" / "src" / "main" / "java"
RW_MAIN_CLASS = "com.fpl26.rw.RwWorkerServer"


def main() -> int:
    args = parse_args()
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output_dir = args.output_dir.resolve()
    work_dir = args.work_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = args.jsonl.resolve() if args.jsonl else output_dir / f"feature_benchmark_{run_id}.jsonl"
    summary_path = args.summary.resolve() if args.summary else output_dir / f"feature_benchmark_{run_id}.md"

    records: list[dict[str, Any]] = []
    summary_rows: list[dict[str, Any]] = []
    fast_gate_cache: dict[tuple[int, str], FastGateResult] = {}
    dcp_paths, skipped_dcp_paths = discover_dcps(
        args.benchmarks_root.resolve(),
        args.filter,
        args.max_dcps,
        include_output_dcps=args.include_output_dcps,
    )
    print(f"Repo root: {REPO_ROOT}")
    print(f"Benchmark root: {args.benchmarks_root.resolve()}")
    print(f"DCP count: {len(dcp_paths)}")
    if skipped_dcp_paths:
        print(
            "Skipped generated Output/Scratch DCPs: "
            f"{len(skipped_dcp_paths)} (use --include-output-dcps to include them)"
        )
    print(f"JSONL output: {jsonl_path}")
    print(f"Summary output: {summary_path}")
    if not dcp_paths:
        print("No DCP files found.")
        return 1

    base_config = load_config(args.config)
    worker_classpath = prepare_worker_classpath(args, work_dir)
    vivado: VivadoSession | None = None
    rw_worker: RwWorkerClient | None = None
    exit_code = 0

    try:
        vivado, record = start_vivado(base_config, command_timeout_sec=args.vivado_command_timeout_sec)
        records.append(record)
        append_jsonl(jsonl_path, record)
        print_startup_record(record)
        if vivado is None:
            append_session_failure_dcps(
                dcp_paths,
                startup_record=record,
                records=records,
                summary_rows=summary_rows,
                jsonl_path=jsonl_path,
            )
            write_summary(summary_path, records, summary_rows)
            return 3

        rw_worker, record = start_rw_worker(
            base_config,
            worker_classpath,
            work_dir,
            request_timeout_sec=args.rw_request_timeout_sec,
        )
        records.append(record)
        append_jsonl(jsonl_path, record)
        print_startup_record(record)
        if rw_worker is None:
            append_session_failure_dcps(
                dcp_paths,
                startup_record=record,
                records=records,
                summary_rows=summary_rows,
                jsonl_path=jsonl_path,
            )
            write_summary(summary_path, records, summary_rows)
            return 3

        for index, dcp_path in enumerate(dcp_paths, start=1):
            if vivado is None:
                vivado, record = start_vivado(
                    base_config,
                    restart=True,
                    command_timeout_sec=args.vivado_command_timeout_sec,
                )
                records.append(record)
                append_jsonl(jsonl_path, record)
                print_startup_record(record)
                if vivado is None:
                    failure = failed_without_session_record(dcp_path, index, len(dcp_paths), record)
                    records.append(failure)
                    summary_rows.append(summary_row(failure))
                    append_jsonl(jsonl_path, failure)
                    continue
            if rw_worker is None:
                rw_worker, record = start_rw_worker(
                    base_config,
                    worker_classpath,
                    work_dir,
                    restart=True,
                    request_timeout_sec=args.rw_request_timeout_sec,
                )
                records.append(record)
                append_jsonl(jsonl_path, record)
                print_startup_record(record)
                if rw_worker is None:
                    failure = failed_without_session_record(dcp_path, index, len(dcp_paths), record)
                    records.append(failure)
                    summary_rows.append(summary_row(failure))
                    append_jsonl(jsonl_path, failure)
                    continue

            record = run_one_dcp(
                dcp_path=dcp_path,
                index=index,
                total=len(dcp_paths),
                config_path=args.config,
                base_config=base_config,
                vivado=vivado,
                rw_worker=rw_worker,
                fast_gate_cache=fast_gate_cache,
            )
            records.append(record)
            summary_rows.append(summary_row(record))
            append_jsonl(jsonl_path, record)
            print_dcp_record(record)
            if record["status"] != "succeeded":
                exit_code = 2
                if record.get("restart_vivado") or session_crashed(vivado):
                    print("Vivado session will be restarted before the next DCP.")
                    vivado.close()
                    vivado = None
                if record.get("restart_rw_worker") or worker_crashed(rw_worker):
                    print("RapidWright worker will be restarted before the next DCP.")
                    rw_worker.close()
                    rw_worker = None
    finally:
        if vivado is not None:
            vivado.close()
        if rw_worker is not None:
            rw_worker.close()

    write_summary(summary_path, records, summary_rows)
    print("\nSummary")
    print_summary_table(summary_rows)
    print(f"\nWrote JSONL: {jsonl_path}")
    print(f"Wrote summary: {summary_path}")
    return exit_code


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run the Phase 3 warm-session feature extraction loop over DCPs. "
            "Existing benchmark DCPs are opened/read only; no checkpoint writes, routes, repairs, or edits are issued."
        )
    )
    parser.add_argument(
        "--benchmarks-root",
        type=Path,
        default=REPO_ROOT.parent / "fpl26-benchmarks",
        help="Root to search recursively for .dcp files.",
    )
    parser.add_argument("--config", type=Path, default=None, help="Optional config YAML path.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--work-dir", type=Path, default=DEFAULT_WORK_DIR)
    parser.add_argument("--jsonl", type=Path, default=None, help="Optional JSONL output path.")
    parser.add_argument("--summary", type=Path, default=None, help="Optional markdown summary path.")
    parser.add_argument("--filter", default=None, help="Substring filter applied to absolute DCP paths.")
    parser.add_argument("--max-dcps", type=int, default=None, help="Bounded smoke mode: process at most N DCPs.")
    parser.add_argument(
        "--include-output-dcps",
        action="store_true",
        help=(
            "Include DCPs under benchmark Output/Scratch directories. "
            "By default, generated optimizer outputs are skipped so public input benchmarks are not double counted."
        ),
    )
    parser.add_argument(
        "--rw-request-timeout-sec",
        type=int,
        default=600,
        help=(
            "Timeout for cheap RapidWright worker RPCs after startup. "
            "Checkpoint and feature extraction timeouts come from config."
        ),
    )
    parser.add_argument(
        "--vivado-command-timeout-sec",
        type=int,
        default=None,
        help="Optional override for each Vivado command after startup.",
    )
    parser.add_argument(
        "--compile-worker",
        choices=("auto", "always", "never"),
        default="auto",
        help=(
            "Compile Java worker classes into tools/phase3/_work before starting RW. "
            "'auto' compiles when javac is available; 'never' uses config classpath."
        ),
    )
    return parser.parse_args()


def discover_dcps(
    root: Path,
    path_filter: str | None,
    max_dcps: int | None,
    *,
    include_output_dcps: bool = False,
) -> tuple[list[Path], list[Path]]:
    if not root.is_dir():
        raise FileNotFoundError(f"Benchmark root not found: {root}")
    all_paths = sorted(path.resolve() for path in root.rglob("*.dcp") if path.is_file())
    skipped_paths: list[Path] = []
    if include_output_dcps:
        paths = all_paths
    else:
        paths = []
        for path in all_paths:
            if is_generated_benchmark_dcp(path, root):
                skipped_paths.append(path)
            else:
                paths.append(path)
    if path_filter:
        paths = [path for path in paths if path_filter.lower() in str(path).lower()]
        skipped_paths = [
            path for path in skipped_paths if path_filter.lower() in str(path).lower()
        ]
    if max_dcps is not None:
        if max_dcps <= 0:
            raise ValueError("--max-dcps must be positive when provided")
        paths = paths[:max_dcps]
    return paths, skipped_paths


def is_generated_benchmark_dcp(path: Path, root: Path) -> bool:
    try:
        relative_parts = path.resolve().relative_to(root.resolve()).parts
    except ValueError:
        relative_parts = path.resolve().parts
    generated_roots = {"output", "scratch"}
    return any(part.lower() in generated_roots for part in relative_parts)


def prepare_worker_classpath(args: argparse.Namespace, work_dir: Path) -> list[Path] | None:
    if args.compile_worker == "never":
        return None
    if shutil.which("javac") is None:
        if args.compile_worker == "always":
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


def start_vivado(
    config: AgentConfig,
    *,
    restart: bool = False,
    command_timeout_sec: int | None = None,
) -> tuple[VivadoSession | None, dict[str, Any]]:
    session = VivadoSession(
        executable=config.vivado.executable,
        startup_timeout_sec=config.vivado.startup_timeout_sec,
        command_timeout_sec=command_timeout_sec or config.vivado.command_timeout_sec,
        project_root=config.repo_root,
    )
    started = time.perf_counter()
    status = "succeeded"
    error = None
    try:
        session.start()
    except Exception as exc:
        status = "failed"
        error = exception_summary(exc)
        session.close()
        session = None
    finally:
        elapsed = time.perf_counter() - started
    return session, {
        "record_type": "startup",
        "session": "vivado",
        "restart": restart,
        "status": status,
        "elapsed_sec": elapsed,
        "error": error,
        "timestamp_utc": now_utc(),
    }


def start_rw_worker(
    config: AgentConfig,
    classpath: list[Path] | None,
    work_dir: Path,
    *,
    restart: bool = False,
    request_timeout_sec: int | None = None,
) -> tuple[RwWorkerClient | None, dict[str, Any]]:
    rw_home = work_dir / "rw_worker_home"
    rw_home.mkdir(parents=True, exist_ok=True)
    client = RwWorkerClient(
        java_executable=config.rw_worker.java_executable,
        classpath=classpath or config.rw_worker.classpath,
        jvm_args=[f"-Duser.home={rw_home.as_posix()}"],
        env={"APPDATA": str(rw_home), "LOCALAPPDATA": str(rw_home)},
        main_class=config.rw_worker.main_class or RW_MAIN_CLASS,
        startup_timeout_sec=config.rw_worker.startup_timeout_sec,
        request_timeout_sec=request_timeout_sec or config.rw_worker.request_timeout_sec,
        checkpoint_timeout_sec=config.rw_worker.checkpoint_timeout_sec,
        feature_timeout_sec=config.rw_worker.feature_timeout_sec,
        project_root=config.repo_root,
    )
    started = time.perf_counter()
    status = "succeeded"
    error = None
    try:
        client.start()
    except Exception as exc:
        status = "failed"
        error = exception_summary(exc)
        client.close()
        client = None
    finally:
        elapsed = time.perf_counter() - started
    return client, {
        "record_type": "startup",
        "session": "rapidwright_worker",
        "restart": restart,
        "status": status,
        "elapsed_sec": elapsed,
        "error": error,
        "timestamp_utc": now_utc(),
    }


def run_one_dcp(
    *,
    dcp_path: Path,
    index: int,
    total: int,
    config_path: Path | None,
    base_config: AgentConfig,
    vivado: VivadoSession,
    rw_worker: RwWorkerClient,
    fast_gate_cache: dict[tuple[int, str], FastGateResult],
) -> dict[str, Any]:
    print(f"\n[{index}/{total}] {dcp_path}")
    started = time.perf_counter()
    contest: ContestClockMetrics | None = None
    fast_gate: FastGateResult | None = None
    worker_features: dict[str, Any] | None = None
    snapshot_dict: dict[str, Any] | None = None
    stage_timings: dict[str, float] = {}
    fast_gate_cache_hit = False
    active_config = load_config(config_path, benchmark_id=dcp_path.stem)
    failure_stage = "not_started"
    restart_vivado = False
    restart_rw_worker = False
    try:
        failure_stage = "fingerprint_checkpoint"
        checkpoint = timed_stage(stage_timings, failure_stage, lambda: fingerprint_checkpoint(dcp_path))
        failure_stage = "vivado_close_previous_design"
        timed_stage(
            stage_timings,
            failure_stage,
            lambda: vivado.run_tcl("catch {close_design -quiet}"),
        )
        failure_stage = "vivado_open_checkpoint"
        timed_stage(stage_timings, failure_stage, lambda: vivado.open_checkpoint(dcp_path))
        failure_stage = "rw_load_checkpoint"
        timed_stage(stage_timings, failure_stage, lambda: rw_worker.read_checkpoint(dcp_path))
        clock_name = active_config.contest_clock or base_config.contest_clock
        failure_stage = "vivado_query_contest_timing"
        if hasattr(vivado, "query_contest_clock_and_critical_paths"):
            contest, contest_paths = timed_stage(
                stage_timings,
                failure_stage,
                lambda: vivado.query_contest_clock_and_critical_paths(
                    clock_name,
                    active_config.feature_extraction.critical_path_count,
                ),
            )
        else:
            failure_stage = "vivado_query_contest_clock"
            contest = timed_stage(
                stage_timings,
                failure_stage,
                lambda: vivado.query_contest_clock(clock_name),
            )
            failure_stage = "vivado_query_contest_critical_paths"
            contest_paths = timed_stage(
                stage_timings,
                failure_stage,
                lambda: vivado.query_contest_critical_paths(
                    clock_name,
                    active_config.feature_extraction.critical_path_count,
                ),
            )
        failure_stage = "vivado_run_fast_gate"
        cache_key = (checkpoint.byte_count, checkpoint.sha256)
        if cache_key in fast_gate_cache:
            fast_gate = fast_gate_cache[cache_key]
            fast_gate_cache_hit = True
            stage_timings[failure_stage] = 0.0
        else:
            fast_gate = timed_stage(stage_timings, failure_stage, vivado.run_fast_gate)
            fast_gate_cache[cache_key] = fast_gate
        failure_stage = "rw_get_feature_snapshot"
        worker_features = timed_stage(
            stage_timings,
            failure_stage,
            lambda: dict(
                rw_worker.get_feature_snapshot(
                    checkpoint,
                    active_config.feature_extraction,
                    contest_paths,
                ).result
            ),
        )
        failure_stage = "build_feature_snapshot"
        snapshot = timed_stage(
            stage_timings,
            failure_stage,
            lambda: build_feature_snapshot(
                benchmark_id=dcp_path.stem,
                contest=contest,
                fast_gate=fast_gate,
                worker_features=worker_features,
                feature_extraction=active_config.feature_extraction,
                thresholds=active_config.policy,
            ),
        )
        snapshot_dict = snapshot.to_dict()
        failure_stage = "complete"
        status = "succeeded"
        error = None
        error_traceback = None
    except Exception as exc:
        status = "failed"
        error = exception_summary(exc)
        error_traceback = traceback.format_exc()
        restart_vivado = should_restart_vivado(failure_stage, exc)
        restart_rw_worker = should_restart_rw_worker(failure_stage, exc)
    elapsed = time.perf_counter() - started
    return {
        "record_type": "dcp",
        "index": index,
        "total": total,
        "dcp_path": str(dcp_path),
        "benchmark_id": dcp_path.stem,
        "status": status,
        "elapsed_sec": elapsed,
        "stage_timings_sec": stage_timings,
        "fast_gate_cache_hit": fast_gate_cache_hit,
        "contest_clock": contest_to_dict(contest),
        "fast_gate": fast_gate_to_dict(fast_gate),
        "worker_features": worker_features,
        "feature_snapshot": snapshot_dict,
        "failure_stage": None if status == "succeeded" else failure_stage,
        "restart_vivado": restart_vivado,
        "restart_rw_worker": restart_rw_worker,
        "error": error,
        "traceback": error_traceback,
        "timestamp_utc": now_utc(),
    }


def timed_stage(stage_timings: dict[str, float], name: str, func):
    started = time.perf_counter()
    try:
        return func()
    finally:
        stage_timings[name] = time.perf_counter() - started


def should_restart_vivado(stage: str, exc: BaseException) -> bool:
    return stage.startswith("vivado_") and isinstance(exc, (TimeoutError, VivadoSessionError))


def should_restart_rw_worker(stage: str, exc: BaseException) -> bool:
    return stage.startswith("rw_") and isinstance(exc, (TimeoutError, RwWorkerClientError))


def session_crashed(session: VivadoSession) -> bool:
    process = getattr(session, "_process", None)
    return process is None or process.poll() is not None


def worker_crashed(client: RwWorkerClient) -> bool:
    process = getattr(client, "_process", None)
    return process is None or process.poll() is not None


def contest_to_dict(contest: ContestClockMetrics | None) -> dict[str, Any] | None:
    if contest is None:
        return None
    return {
        "clock_name": contest.clock_name,
        "period_ns": contest.period_ns,
        "wns_ns": contest.wns_ns,
        "fmax_mhz": contest.fmax_mhz,
        "path_group": contest.path_group,
    }


def fast_gate_to_dict(fast_gate: FastGateResult | None) -> dict[str, Any] | None:
    if fast_gate is None:
        return None
    return {
        "route_ok": fast_gate.route_ok,
        "hold_ok": fast_gate.hold_ok,
        "pulse_width_ok": fast_gate.pulse_width_ok,
        "hold_margin_min_ns": fast_gate.hold_pulse.hold_wns_ns,
        "pulse_width_violations": fast_gate.hold_pulse.pulse_width_violations,
        "ok": fast_gate.ok,
        "raw_line": fast_gate.raw_line,
    }


def print_startup_record(record: dict[str, Any]) -> None:
    print(
        f"{record['session']} startup "
        f"status={record['status']} elapsed={record['elapsed_sec']:.3f}s"
    )


def print_dcp_record(record: dict[str, Any]) -> None:
    print(f"Path: {record['dcp_path']}")
    print(f"Benchmark: {record['benchmark_id']}")
    print(f"Status: {record['status']}")
    print(f"Elapsed: {record['elapsed_sec']:.3f}s")
    if record.get("stage_timings_sec"):
        print("Stage timings:")
        print_mapping(record["stage_timings_sec"], indent="  ")
    if record.get("fast_gate_cache_hit"):
        print("Fast gate: reused cached result for identical checkpoint content")
    if record["contest_clock"] is not None:
        print("Contest clock metrics:")
        print_mapping(record["contest_clock"], indent="  ")
    if record["fast_gate"] is not None:
        print("Fast gate:")
        print_mapping(record["fast_gate"], indent="  ")
    if record["feature_snapshot"] is not None:
        print("FeatureSnapshot:")
        print_mapping(record["feature_snapshot"], indent="  ")
    if record["error"]:
        if record.get("failure_stage"):
            print(f"Failure stage: {record['failure_stage']}")
        if record.get("restart_vivado"):
            print("Restart needed: Vivado")
        if record.get("restart_rw_worker"):
            print("Restart needed: RapidWright worker")
        print(f"Error: {record['error']}")


def print_mapping(mapping: dict[str, Any], *, indent: str = "") -> None:
    for key in sorted(mapping):
        value = mapping[key]
        if isinstance(value, dict):
            print(f"{indent}{key}:")
            print_mapping(value, indent=indent + "  ")
        else:
            print(f"{indent}{key}: {value}")


def summary_row(record: dict[str, Any]) -> dict[str, Any]:
    snapshot = record.get("feature_snapshot") or {}
    contest = record.get("contest_clock") or {}
    return {
        "dcp": Path(record["dcp_path"]).name,
        "dcp_path": record["dcp_path"],
        "status": record["status"],
        "elapsed_sec": record["elapsed_sec"],
        "fmax_mhz": contest.get("fmax_mhz"),
        "pathology_guess": snapshot.get("pathology_guess"),
        "pathology_confidence": snapshot.get("pathology_confidence"),
        "error": record.get("error"),
    }


def append_session_failure_dcps(
    dcp_paths: list[Path],
    *,
    startup_record: dict[str, Any],
    records: list[dict[str, Any]],
    summary_rows: list[dict[str, Any]],
    jsonl_path: Path,
) -> None:
    total = len(dcp_paths)
    for index, dcp_path in enumerate(dcp_paths, start=1):
        record = failed_without_session_record(dcp_path, index, total, startup_record)
        records.append(record)
        summary_rows.append(summary_row(record))
        append_jsonl(jsonl_path, record)


def failed_without_session_record(
    dcp_path: Path,
    index: int,
    total: int,
    startup_record: dict[str, Any],
) -> dict[str, Any]:
    return {
        "record_type": "dcp",
        "index": index,
        "total": total,
        "dcp_path": str(dcp_path),
        "benchmark_id": dcp_path.stem,
        "status": "failed",
        "elapsed_sec": 0.0,
        "contest_clock": None,
        "fast_gate": None,
        "worker_features": None,
        "feature_snapshot": None,
        "failure_stage": "session_startup",
        "restart_vivado": False,
        "restart_rw_worker": False,
        "error": startup_record.get("error") or "session startup failed",
        "traceback": None,
        "timestamp_utc": now_utc(),
    }


def print_summary_table(rows: list[dict[str, Any]]) -> None:
    headers = ("DCP", "Status", "Elapsed(s)", "Fmax(MHz)", "Pathology", "Conf", "Error")
    print(" | ".join(headers))
    print(" | ".join("-" * len(header) for header in headers))
    for row in rows:
        print(
            " | ".join(
                (
                    str(row["dcp"]),
                    str(row["status"]),
                    f"{row['elapsed_sec']:.3f}",
                    format_optional_float(row["fmax_mhz"]),
                    str(row["pathology_guess"] or ""),
                    format_optional_float(row["pathology_confidence"]),
                    compact_error(row["error"]),
                )
            )
        )


def write_summary(path: Path, records: list[dict[str, Any]], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    startup_records = [record for record in records if record.get("record_type") == "startup"]
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("# Phase 3 Feature Extractor Benchmark\n\n")
        handle.write(f"- Generated UTC: {now_utc()}\n")
        handle.write(f"- Repo root: `{REPO_ROOT}`\n")
        handle.write("- Existing benchmark DCPs are opened/read only.\n\n")
        handle.write("## Startup\n\n")
        for record in startup_records:
            handle.write(
                f"- {record['session']}: status={record['status']}, "
                f"restart={record['restart']}, elapsed_sec={record['elapsed_sec']:.3f}"
            )
            if record.get("error"):
                handle.write(f", error={record['error']}")
            handle.write("\n")
        handle.write("\n## Per-DCP Summary\n\n")
        handle.write("| DCP | Status | Elapsed(s) | Fmax(MHz) | Pathology | Confidence | Error |\n")
        handle.write("|---|---:|---:|---:|---|---:|---|\n")
        for row in rows:
            handle.write(
                f"| `{row['dcp']}` | {row['status']} | {row['elapsed_sec']:.3f} | "
                f"{format_optional_float(row['fmax_mhz'])} | {row['pathology_guess'] or ''} | "
                f"{format_optional_float(row['pathology_confidence'])} | {compact_error(row['error'])} |\n"
            )


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, sort_keys=True, allow_nan=False) + "\n")


def format_optional_float(value: Any) -> str:
    if value is None:
        return ""
    return f"{float(value):.3f}"


def compact_error(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\n", " ")
    return text if len(text) <= 120 else text[:117] + "..."


def exception_summary(exc: BaseException) -> str:
    return f"{exc.__class__.__name__}: {exc}"


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


if __name__ == "__main__":
    raise SystemExit(main())
