from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import traceback
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


TOOL_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOL_DIR.parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from fpl26_agent.config import AgentConfig, discover_rapidwright_jar, load_config
from fpl26_agent.controller import (
    ITERATION_BOUND,
    NO_EXECUTABLE_ACTION,
    Phase4LoopResult,
    run_phase4_control_loop,
)
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient
from fpl26_agent.sessions.vivado_session import VivadoSession
from fpl26_agent.types import EquivalenceMode
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint
from fpl26_agent.validation.equivalence import evaluate_equivalence


DEFAULT_OUTPUT_DIR = TOOL_DIR / "outputs"
DEFAULT_WORK_DIR = TOOL_DIR / "_work"
JAVA_SOURCE_ROOT = REPO_ROOT / "java" / "rw_worker" / "src" / "main" / "java"
RW_MAIN_CLASS = "com.fpl26.rw.RwWorkerServer"
P4_NOOP_ACTION_ID = "p4.validation_noop"
EXPECTED_NO_GAIN_REASON = "no_contest_fmax_gain"
SAFE_ARTIFACT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")


@dataclass(frozen=True)
class PerDcpPaths:
    output_root: Path
    scratch_root: Path
    artifact_root: Path
    log_root: Path
    official_output: Path
    equivalence_smoke_dir: Path
    worker_home: Path


@dataclass(frozen=True)
class SafetyClassification:
    status: str
    failures: tuple[str, ...]


class TimedContext:
    """Small wrapper that records context-manager startup time."""

    def __init__(self, inner: Any, stage_timings: dict[str, float], startup_key: str) -> None:
        self._inner = inner
        self._stage_timings = stage_timings
        self._startup_key = startup_key

    def __enter__(self):
        started = time.perf_counter()
        try:
            self._inner.__enter__()
        finally:
            self._stage_timings[self._startup_key] = time.perf_counter() - started
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self._inner.__exit__(exc_type, exc, tb)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def main() -> int:
    args = parse_args()
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output_dir = args.output_dir.resolve()
    work_dir = args.work_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = args.jsonl.resolve() if args.jsonl else output_dir / f"control_loop_benchmark_{run_id}.jsonl"
    summary_path = args.summary.resolve() if args.summary else output_dir / f"control_loop_benchmark_{run_id}.md"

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
    if args.max_iterations <= 0:
        print("--max-iterations must be positive.")
        return 1

    load_config(args.config)
    worker_classpath = prepare_worker_classpath(args, work_dir)
    records: list[dict[str, Any]] = []
    summary_rows: list[dict[str, Any]] = []
    exit_code = 0

    for index, dcp_path in enumerate(dcp_paths, start=1):
        record = run_one_dcp(
            dcp_path=dcp_path,
            index=index,
            total=len(dcp_paths),
            config_path=args.config,
            run_id=run_id,
            output_dir=output_dir,
            work_dir=work_dir,
            max_iterations=args.max_iterations,
            worker_classpath=worker_classpath,
            equivalence_smoke=args.equivalence_smoke,
        )
        records.append(record)
        summary_rows.append(summary_row(record))
        append_jsonl(jsonl_path, record)
        print_dcp_record(record)
        if record["status"] != "succeeded":
            exit_code = 2

    write_summary(summary_path, records, summary_rows)
    print("\nSummary")
    print_summary_table(summary_rows)
    print(f"\nWrote JSONL: {jsonl_path}")
    print(f"Wrote summary: {summary_path}")
    return exit_code


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run the Phase 4 final safety benchmark over real DCPs. The tool "
            "delegates the checkpoint/control-loop work to run_phase4_control_loop "
            "and verifies the expected P4 validation-noop rejection behavior."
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
            "Include DCPs under benchmark Output/Scratch directories. By default, "
            "generated optimizer outputs are skipped so public input benchmarks are not double counted."
        ),
    )
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=2,
        help="Maximum P4 control-loop iterations per DCP.",
    )
    parser.add_argument(
        "--equivalence-smoke",
        action="store_true",
        help=(
            "After the expected no-gain loop, compare official_output.dcp against "
            "a copied clone through the real EXACT_LOGICAL_HASH path."
        ),
    )
    parser.add_argument(
        "--compile-worker",
        choices=("auto", "always", "never"),
        default="auto",
        help=(
            "Compile Java worker classes into tools/phase4/_work before starting RW. "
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
        needle = path_filter.lower()
        paths = [path for path in paths if needle in str(path).lower()]
        skipped_paths = [path for path in skipped_paths if needle in str(path).lower()]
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


def run_one_dcp(
    *,
    dcp_path: Path,
    index: int,
    total: int,
    config_path: Path | None,
    run_id: str,
    output_dir: Path,
    work_dir: Path,
    max_iterations: int,
    worker_classpath: list[Path] | None,
    equivalence_smoke: bool,
) -> dict[str, Any]:
    print(f"\n[{index}/{total}] {dcp_path}")
    started = time.perf_counter()
    benchmark_id = dcp_path.stem
    failure_stage = "not_started"
    error = None
    error_traceback = None
    result: Phase4LoopResult | None = None
    input_identity = None
    final_identity = None
    candidate_artifacts: list[Path] = []
    equivalence_artifacts: list[Path] = []
    regression_log_path: Path | None = None
    surviving_scratch: list[Path] = []
    equivalence_smoke_record = equivalence_smoke_not_requested()
    paths = per_dcp_paths(output_dir, work_dir, run_id=run_id, benchmark_id=benchmark_id)
    stage_timings: dict[str, float] = {}

    try:
        failure_stage = "benchmark_id_validation"
        validate_artifact_id(benchmark_id)
        failure_stage = "load_config"
        active_config = timed_stage(
            stage_timings,
            failure_stage,
            lambda: load_config(config_path, benchmark_id=benchmark_id),
        )
        active_config = with_isolated_paths(active_config, paths)
        failure_stage = "fingerprint_input"
        input_identity = timed_stage(
            stage_timings,
            failure_stage,
            lambda: fingerprint_checkpoint(dcp_path),
        )
        failure_stage = "run_phase4_control_loop"
        result = timed_stage(
            stage_timings,
            "control_loop_total",
            lambda: run_phase4_control_loop(
                input_dcp=dcp_path,
                output_dcp=paths.official_output,
                contest_clock=active_config.contest_clock,
                config=active_config,
                run_id=run_id,
                max_iterations=max_iterations,
                vivado_session_factory=lambda: build_vivado_session(
                    active_config,
                    stage_timings=stage_timings,
                ),
                rw_worker_factory=lambda: build_rw_worker_client(
                    active_config,
                    classpath=worker_classpath,
                    worker_home=paths.worker_home,
                    stage_timings=stage_timings,
                ),
            ),
        )
        failure_stage = "collect_artifacts"
        (
            final_identity,
            candidate_artifacts,
            equivalence_artifacts,
            regression_log_path,
            surviving_scratch,
        ) = timed_stage(
            stage_timings,
            failure_stage,
            lambda: collect_post_loop_artifacts(result, paths),
        )
        classification = classify_expected_phase4_safety(
            candidate_results=[candidate.to_dict() for candidate in result.candidate_results],
            promoted_count=result.promoted_count,
            stop_reason=result.stop_reason,
            max_iterations=max_iterations,
            input_sha256=input_identity.sha256,
            final_official_sha256=final_identity.sha256,
            candidate_artifact_paths=candidate_artifacts,
            regression_log_path=regression_log_path,
            surviving_scratch_paths=surviving_scratch,
        )
        if equivalence_smoke and classification.status == "succeeded":
            failure_stage = "equivalence_smoke"
            equivalence_smoke_record = run_equivalence_smoke(
                official_output=paths.official_output,
                config=active_config,
                paths=paths,
                run_id=run_id,
                benchmark_id=benchmark_id,
            )
            stage_timings["equivalence_smoke_total"] = equivalence_smoke_record["elapsed_sec"]
            if equivalence_smoke_record["status"] != "passed":
                classification = SafetyClassification(
                    status="failed",
                    failures=(*classification.failures, "equivalence_smoke_failed"),
                )
        elif equivalence_smoke:
            equivalence_smoke_record = {
                "status": "skipped",
                "reason": "normal_phase4_loop_failed",
            }
        failure_stage = "complete"
        status = classification.status
        safety_failures = list(classification.failures)
        if safety_failures:
            failure_stage = "safety_classification"
            error = "; ".join(safety_failures)
    except Exception as exc:
        status = "failed"
        safety_failures = []
        error = exception_summary(exc)
        error_traceback = traceback.format_exc()

    elapsed = time.perf_counter() - started
    candidate_results = [] if result is None else [candidate.to_dict() for candidate in result.candidate_results]
    return {
        "record_type": "dcp",
        "index": index,
        "total": total,
        "benchmark_id": benchmark_id,
        "input_dcp": str(dcp_path),
        "status": status,
        "elapsed_sec": elapsed,
        "stage_timings_sec": stage_timings,
        "failure_stage": None if status == "succeeded" else failure_stage,
        "error": error,
        "traceback": error_traceback,
        "official_output_path": str(paths.official_output),
        "input_hash": None if input_identity is None else input_identity.sha256,
        "input_byte_count": None if input_identity is None else input_identity.byte_count,
        "final_official_hash": None if final_identity is None else final_identity.sha256,
        "final_official_byte_count": None if final_identity is None else final_identity.byte_count,
        "candidate_count": len(candidate_results),
        "promoted_count": None if result is None else result.promoted_count,
        "stop_reason": None if result is None else result.stop_reason,
        "candidate_outcome": first_candidate_field(candidate_results, "outcome"),
        "candidate_action_id": first_candidate_field(candidate_results, "action_id"),
        "rejection_reason": first_candidate_field(candidate_results, "rejection_reason"),
        "scratch_cleanup_status": (
            "unknown" if result is None else ("clean" if not surviving_scratch else "surviving_scratch")
        ),
        "surviving_scratch_paths": [str(path) for path in surviving_scratch],
        "candidate_artifact_paths": [str(path) for path in candidate_artifacts],
        "equivalence_artifact_paths": [str(path) for path in equivalence_artifacts],
        "regression_log_path": None if regression_log_path is None else str(regression_log_path),
        "regression_log_exists": None if regression_log_path is None else regression_log_path.is_file(),
        "run_artifact_dir": None if result is None else str(result.run_artifact_dir),
        "equivalence_artifact_dir": None if result is None else str(result.equivalence_artifact_dir),
        "equivalence_smoke": equivalence_smoke_record,
        "candidate_results": candidate_results,
        "baseline": None if result is None else result.baseline.to_candidate_result().to_dict(),
        "timestamp_utc": now_utc(),
    }


def per_dcp_paths(output_dir: Path, work_dir: Path, *, run_id: str, benchmark_id: str) -> PerDcpPaths:
    safe_benchmark = filesystem_safe_id(benchmark_id)
    output_root = output_dir / run_id / safe_benchmark
    scratch_root = work_dir / run_id / safe_benchmark / "scratch"
    artifact_root = output_root / "artifacts"
    log_root = output_root / "logs"
    return PerDcpPaths(
        output_root=output_root.resolve(),
        scratch_root=scratch_root.resolve(),
        artifact_root=artifact_root.resolve(),
        log_root=log_root.resolve(),
        official_output=(output_root / "official_output.dcp").resolve(),
        equivalence_smoke_dir=(artifact_root / "equivalence_smoke").resolve(),
        worker_home=(work_dir / run_id / safe_benchmark / "rw_worker_home").resolve(),
    )


def with_isolated_paths(config: AgentConfig, paths: PerDcpPaths) -> AgentConfig:
    return replace(
        config,
        paths=replace(
            config.paths,
            output_root=paths.output_root,
            scratch_root=paths.scratch_root,
            artifact_root=paths.artifact_root,
            log_root=paths.log_root,
        ),
    )


def collect_post_loop_artifacts(
    result: Phase4LoopResult,
    paths: PerDcpPaths,
) -> tuple[Any, list[Path], list[Path], Path, list[Path]]:
    final_identity = fingerprint_checkpoint(paths.official_output)
    candidate_artifacts = sorted(result.run_artifact_dir.glob("*.candidate.json"))
    equivalence_artifacts = sorted(result.equivalence_artifact_dir.glob("*.equivalence.json"))
    regression_log_path = result.run_artifact_dir / "regressions.jsonl"
    surviving_scratch = surviving_scratch_dcps(paths.scratch_root)
    return (
        final_identity,
        candidate_artifacts,
        equivalence_artifacts,
        regression_log_path,
        surviving_scratch,
    )


def build_vivado_session(
    config: AgentConfig,
    *,
    stage_timings: dict[str, float] | None = None,
    startup_key: str = "vivado_startup",
):
    session = VivadoSession(
        executable=config.vivado.executable,
        command_timeout_sec=config.vivado.command_timeout_sec,
        startup_timeout_sec=config.vivado.startup_timeout_sec,
        project_root=config.repo_root,
    )
    if stage_timings is None:
        return session
    return TimedContext(session, stage_timings, startup_key)


def build_rw_worker_client(
    config: AgentConfig,
    *,
    classpath: list[Path] | None,
    worker_home: Path,
    stage_timings: dict[str, float] | None = None,
    startup_key: str = "rw_worker_startup",
):
    worker_home.mkdir(parents=True, exist_ok=True)
    client = RwWorkerClient(
        java_executable=config.rw_worker.java_executable,
        classpath=classpath or config.rw_worker.classpath,
        jvm_args=[f"-Duser.home={worker_home.as_posix()}"],
        env={"APPDATA": str(worker_home), "LOCALAPPDATA": str(worker_home)},
        main_class=config.rw_worker.main_class or RW_MAIN_CLASS,
        startup_timeout_sec=config.rw_worker.startup_timeout_sec,
        request_timeout_sec=config.rw_worker.request_timeout_sec,
        checkpoint_timeout_sec=config.rw_worker.checkpoint_timeout_sec,
        feature_timeout_sec=config.rw_worker.feature_timeout_sec,
        project_root=config.repo_root,
    )
    if stage_timings is None:
        return client
    return TimedContext(client, stage_timings, startup_key)


def classify_expected_phase4_safety(
    *,
    candidate_results: list[dict[str, Any]],
    promoted_count: int | None,
    stop_reason: str | None,
    max_iterations: int,
    input_sha256: str | None,
    final_official_sha256: str | None,
    candidate_artifact_paths: list[Path],
    regression_log_path: Path | None,
    surviving_scratch_paths: list[Path],
) -> SafetyClassification:
    failures: list[str] = []
    if promoted_count not in (0, None):
        failures.append("unexpected_promotion")
    if not candidate_results:
        failures.append("missing_noop_candidate")
    if len(candidate_results) > 1:
        failures.append("unexpected_extra_candidate")
    if candidate_results:
        candidate = candidate_results[0]
        if candidate.get("action_id") != P4_NOOP_ACTION_ID:
            failures.append("unexpected_action_id")
        if candidate.get("outcome") != "REJECTED":
            failures.append("unexpected_candidate_outcome")
        if candidate.get("promoted") is True:
            failures.append("unexpected_candidate_promoted")
        if candidate.get("rejection_reason") != EXPECTED_NO_GAIN_REASON:
            failures.append("unexpected_rejection_reason")
    expected_stop = NO_EXECUTABLE_ACTION if max_iterations >= 2 else ITERATION_BOUND
    if stop_reason != expected_stop:
        failures.append("unexpected_stop_reason")
    if len(candidate_artifact_paths) < len(candidate_results):
        failures.append("missing_candidate_artifact")
    if regression_log_path is None or not regression_log_path.is_file():
        failures.append("missing_regression_log")
    if surviving_scratch_paths:
        failures.append("surviving_scratch")
    if input_sha256 is None or final_official_sha256 is None:
        failures.append("missing_official_hash")
    elif input_sha256 != final_official_sha256:
        failures.append("official_hash_changed_after_rejection")
    return SafetyClassification(
        status="failed" if failures else "succeeded",
        failures=tuple(failures),
    )


def run_equivalence_smoke(
    *,
    official_output: Path,
    config: AgentConfig,
    paths: PerDcpPaths,
    run_id: str,
    benchmark_id: str,
) -> dict[str, Any]:
    started = time.perf_counter()
    stage_timings: dict[str, float] = {}
    clone = paths.equivalence_smoke_dir / "official_output.clone.dcp"
    artifact_dir = paths.equivalence_smoke_dir / "artifacts"
    paths.equivalence_smoke_dir.mkdir(parents=True, exist_ok=True)
    try:
        timed_stage(
            stage_timings,
            "copy_clone",
            lambda: shutil.copyfile(official_output, clone),
        )
        session = build_vivado_session(
            config,
            stage_timings=stage_timings,
            startup_key="vivado_startup",
        )
        with session:
            result = timed_stage(
                stage_timings,
                "exact_logical_hash",
                lambda: evaluate_equivalence(
                    mode=EquivalenceMode.EXACT_LOGICAL_HASH,
                    candidate_id="equivalence_smoke",
                    iteration=0,
                    action_id="equivalence_smoke",
                    artifact_dir=artifact_dir,
                    before_checkpoint=official_output,
                    after_checkpoint=clone,
                    vivado_session=session,
                ),
            )
        status = "passed" if result.ok is True else "failed"
        error = None if result.ok is True else result.failure_reason_code.value
        result_dict = result.to_dict()
    except Exception as exc:
        status = "failed"
        error = exception_summary(exc)
        result_dict = None
        error_traceback = traceback.format_exc()
    else:
        error_traceback = None
    return {
        "status": status,
        "elapsed_sec": time.perf_counter() - started,
        "stage_timings_sec": stage_timings,
        "clone_path": str(clone),
        "artifact_dir": str(artifact_dir),
        "result": result_dict,
        "error": error,
        "traceback": error_traceback,
        "run_id": run_id,
        "benchmark_id": benchmark_id,
    }


def equivalence_smoke_not_requested() -> dict[str, Any]:
    return {"status": "not_requested"}


def surviving_scratch_dcps(scratch_root: Path) -> list[Path]:
    if not scratch_root.exists():
        return []
    return sorted(path.resolve() for path in scratch_root.rglob("*.dcp") if path.is_file())


def validate_artifact_id(value: str) -> None:
    if not SAFE_ARTIFACT_ID_PATTERN.fullmatch(value):
        raise ValueError(
            "Benchmark ID must contain only letters, digits, '.', '_', or '-' "
            f"because P4 candidate artifacts use it in append-only paths: {value!r}"
        )


def filesystem_safe_id(value: str) -> str:
    safe = "".join(char if char.isalnum() or char in "._-" else "_" for char in value)
    return safe or "benchmark"


def first_candidate_field(candidates: list[dict[str, Any]], field: str) -> Any:
    if not candidates:
        return None
    return candidates[0].get(field)


def timed_stage(stage_timings: dict[str, float], name: str, func):
    started = time.perf_counter()
    try:
        return func()
    finally:
        stage_timings[name] = time.perf_counter() - started


def summary_row(record: dict[str, Any]) -> dict[str, Any]:
    timings = record.get("stage_timings_sec") or {}
    return {
        "benchmark_id": record["benchmark_id"],
        "input_dcp": record["input_dcp"],
        "status": record["status"],
        "elapsed_sec": record["elapsed_sec"],
        "control_loop_total_sec": timings.get("control_loop_total"),
        "vivado_startup_sec": timings.get("vivado_startup"),
        "rw_worker_startup_sec": timings.get("rw_worker_startup"),
        "equivalence_smoke_total_sec": timings.get("equivalence_smoke_total"),
        "candidate_count": record["candidate_count"],
        "promoted_count": record["promoted_count"],
        "stop_reason": record["stop_reason"],
        "candidate_outcome": record["candidate_outcome"],
        "rejection_reason": record["rejection_reason"],
        "scratch_cleanup_status": record["scratch_cleanup_status"],
        "equivalence_smoke_status": record["equivalence_smoke"]["status"],
        "error": record["error"],
    }


def print_dcp_record(record: dict[str, Any]) -> None:
    print(f"Path: {record['input_dcp']}")
    print(f"Benchmark: {record['benchmark_id']}")
    print(f"Status: {record['status']}")
    print(f"Elapsed: {record['elapsed_sec']:.3f}s")
    if record.get("stage_timings_sec"):
        print("Stage timings:")
        print_mapping(record["stage_timings_sec"], indent="  ")
    print(f"Official output: {record['official_output_path']}")
    print(f"Input hash: {record['input_hash'] or ''}")
    print(f"Final official hash: {record['final_official_hash'] or ''}")
    print(f"Candidates: {record['candidate_count']}")
    print(f"Promoted: {record['promoted_count']}")
    print(f"Stop reason: {record['stop_reason'] or ''}")
    print(f"Candidate outcome: {record['candidate_outcome'] or ''}")
    print(f"Rejection reason: {record['rejection_reason'] or ''}")
    print(f"Scratch cleanup: {record['scratch_cleanup_status']}")
    print(f"Candidate artifacts: {len(record['candidate_artifact_paths'])}")
    print(f"Regression log: {record['regression_log_path'] or ''}")
    print(f"Equivalence smoke: {record['equivalence_smoke']['status']}")
    if record.get("error"):
        print(f"Failure stage: {record['failure_stage']}")
        print(f"Error: {record['error']}")


def print_mapping(mapping: dict[str, Any], *, indent: str = "") -> None:
    for key, value in mapping.items():
        if isinstance(value, dict):
            print(f"{indent}{key}:")
            print_mapping(value, indent=indent + "  ")
        else:
            print(f"{indent}{key}: {value}")


def print_summary_table(rows: list[dict[str, Any]]) -> None:
    headers = (
        "Benchmark",
        "Status",
        "Elapsed(s)",
        "Loop(s)",
        "VivadoStart(s)",
        "RWStart(s)",
        "Candidates",
        "Promoted",
        "Stop",
        "Outcome",
        "Reject",
        "Scratch",
        "EqSmoke",
        "Error",
    )
    print(" | ".join(headers))
    print(" | ".join("-" * len(header) for header in headers))
    for row in rows:
        print(
            " | ".join(
                (
                    row["benchmark_id"],
                    row["status"],
                    f"{row['elapsed_sec']:.3f}",
                    format_optional_float(row["control_loop_total_sec"]),
                    format_optional_float(row["vivado_startup_sec"]),
                    format_optional_float(row["rw_worker_startup_sec"]),
                    str(row["candidate_count"]),
                    str(row["promoted_count"] if row["promoted_count"] is not None else ""),
                    str(row["stop_reason"] or ""),
                    str(row["candidate_outcome"] or ""),
                    str(row["rejection_reason"] or ""),
                    str(row["scratch_cleanup_status"] or ""),
                    str(row["equivalence_smoke_status"] or ""),
                    compact_error(row["error"]),
                )
            )
        )


def write_summary(path: Path, records: list[dict[str, Any]], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("# Phase 4 Control Loop Benchmark\n\n")
        handle.write(f"- Generated UTC: {now_utc()}\n")
        handle.write(f"- Repo root: `{REPO_ROOT}`\n")
        handle.write("- Public input DCPs are copied into isolated official outputs; original inputs are not mutated.\n")
        handle.write("- Expected P4 success is a rejected `p4.validation_noop` candidate with `no_contest_fmax_gain`.\n\n")
        handle.write("## Per-DCP Summary\n\n")
        handle.write(
            "| Benchmark | Status | Elapsed(s) | Loop(s) | VivadoStart(s) | RWStart(s) | Candidates | Promoted | Stop | Outcome | Reject | Scratch | EqSmoke | Error |\n"
        )
        handle.write("|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|---|---|\n")
        for row in rows:
            handle.write(
                f"| `{row['benchmark_id']}` | {row['status']} | {row['elapsed_sec']:.3f} | "
                f"{format_optional_float(row['control_loop_total_sec'])} | "
                f"{format_optional_float(row['vivado_startup_sec'])} | "
                f"{format_optional_float(row['rw_worker_startup_sec'])} | "
                f"{row['candidate_count']} | {row['promoted_count'] if row['promoted_count'] is not None else ''} | "
                f"{row['stop_reason'] or ''} | {row['candidate_outcome'] or ''} | "
                f"{row['rejection_reason'] or ''} | {row['scratch_cleanup_status']} | "
                f"{row['equivalence_smoke_status']} | {compact_error(row['error'])} |\n"
            )
        handle.write("\n## Artifact Details\n\n")
        for record in records:
            handle.write(f"### `{record['benchmark_id']}`\n\n")
            handle.write(f"- Input DCP: `{record['input_dcp']}`\n")
            handle.write(f"- Official output: `{record['official_output_path']}`\n")
            handle.write(f"- Input hash: `{record['input_hash'] or ''}`\n")
            handle.write(f"- Final official hash: `{record['final_official_hash'] or ''}`\n")
            handle.write("- Stage timings:\n")
            for key, value in (record.get("stage_timings_sec") or {}).items():
                handle.write(f"  - `{key}`: {float(value):.3f}s\n")
            handle.write(f"- Candidate artifacts: {format_path_list(record['candidate_artifact_paths'])}\n")
            handle.write(f"- Equivalence artifacts: {format_path_list(record['equivalence_artifact_paths'])}\n")
            handle.write(f"- Regression log: `{record['regression_log_path'] or ''}`\n")
            handle.write(f"- Equivalence smoke: `{record['equivalence_smoke']['status']}`\n")
            if record.get("failure_stage"):
                handle.write(f"- Failure stage: `{record['failure_stage']}`\n")
            if record.get("error"):
                handle.write(f"- Error: `{compact_error(record['error'])}`\n")
            if record.get("traceback"):
                handle.write("\n```text\n")
                handle.write(str(record["traceback"]).rstrip())
                handle.write("\n```\n")
            smoke_traceback = record.get("equivalence_smoke", {}).get("traceback")
            if smoke_traceback:
                handle.write("\nEquivalence smoke traceback:\n\n```text\n")
                handle.write(str(smoke_traceback).rstrip())
                handle.write("\n```\n")
            handle.write("\n")


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, sort_keys=True, allow_nan=False) + "\n")


def format_path_list(paths: list[str]) -> str:
    if not paths:
        return ""
    return ", ".join(f"`{path}`" for path in paths)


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
