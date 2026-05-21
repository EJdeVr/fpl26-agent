#!/usr/bin/env python3
"""Shared helpers for planning-root diagnostics.

These helpers intentionally run only RapidWright planning. They do not start a
benchmark loop, apply a candidate, invoke Vivado signoff, or write a DCP.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fpl26_agent.metrics.contest_clock import ContestCriticalPath
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient
from tests.integration.test_rw_worker_lifecycle import compile_worker, find_rapidwright_jar


DEFAULT_ARTIFACT = (
    REPO_ROOT
    / "tools"
    / "phase6"
    / "outputs"
    / "20260521T135234707070Z"
    / "logicnets_jscl_2025.1"
    / "replicate.clustered.medium"
)
DEFAULT_CLASSES_DIR = (
    REPO_ROOT
    / "tools"
    / "phase6"
    / "tmp"
    / "planning_root_diagnostics"
    / "javac_planning_root_profiler"
)


class DiagnosticInputError(RuntimeError):
    """Raised when an artifact cannot support planning-only diagnostics."""


@dataclass(frozen=True)
class PlanningRunInput:
    artifact_dir: Path
    critical_paths_path: Path
    dcp_path: Path
    candidate_json_path: Path
    feature_snapshot_path: Path | None
    action_id: str
    action_params: dict[str, Any]
    critical_paths: tuple[ContestCriticalPath, ...]
    feature_snapshot: dict[str, Any]


def add_common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--artifact",
        "--artifact-dir",
        dest="artifact_dir",
        type=Path,
        default=DEFAULT_ARTIFACT,
        help="Scenario artifact directory.",
    )
    parser.add_argument(
        "--dcp",
        type=Path,
        default=None,
        help="Explicit DCP path. Overrides artifact lookup.",
    )
    parser.add_argument(
        "--critical-paths-json",
        type=Path,
        default=None,
        help="Explicit critical_paths JSON. Overrides artifact lookup.",
    )
    parser.add_argument(
        "--candidate-json",
        type=Path,
        default=None,
        help="Explicit candidate JSON containing action_id/action_params.",
    )
    parser.add_argument(
        "--sandbox",
        choices=("off", "on"),
        default="off",
        help="Whether to let the planner run sandbox evaluation. Defaults to off.",
    )
    parser.add_argument(
        "--timeout-sec",
        type=int,
        default=300,
        help="RW worker request timeout for checkpoint load and planning.",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=None,
        help="Optional path to write the machine-readable report.",
    )
    parser.add_argument(
        "--compile-worker",
        choices=("auto", "always", "never"),
        default="auto",
        help="Compile the RW worker classes before running.",
    )
    parser.add_argument(
        "--classes-dir",
        type=Path,
        default=DEFAULT_CLASSES_DIR,
        help="RW worker classes directory used by the diagnostic worker.",
    )
    parser.add_argument(
        "--planning-root-budget",
        type=int,
        default=None,
        help=(
            "Diagnostic-only RW worker system-property override for selected "
            "planning roots. This is not a production preset/config knob."
        ),
    )


def resolve_artifact_dir(path: Path) -> Path:
    artifact = path.resolve()
    if not artifact.exists() or not artifact.is_dir():
        raise DiagnosticInputError(f"artifact directory not found: {artifact}")
    return artifact


def logs_dir(artifact_dir: Path) -> Path:
    logs = artifact_dir if artifact_dir.name == "logs" else artifact_dir / "logs"
    if not logs.exists() or not logs.is_dir():
        raise DiagnosticInputError(f"artifact logs directory not found: {logs}")
    return logs


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise DiagnosticInputError(f"invalid JSON in {path}: {exc}") from exc


def locate_critical_paths(args: argparse.Namespace, artifact_dir: Path) -> Path:
    path = args.critical_paths_json.resolve() if args.critical_paths_json else (
        logs_dir(artifact_dir) / "critical_paths_0001.json"
    )
    if not path.exists() or not path.is_file():
        raise DiagnosticInputError(f"critical-path JSON not found: {path}")
    return path


def parse_critical_paths(path: Path) -> tuple[ContestCriticalPath, ...]:
    data = load_json(path)
    raw_paths = data.get("critical_paths") if isinstance(data, dict) else data
    if not isinstance(raw_paths, list) or not raw_paths:
        raise DiagnosticInputError(f"{path} does not contain critical_paths")
    paths: list[ContestCriticalPath] = []
    for index, raw in enumerate(raw_paths, start=1):
        if not isinstance(raw, dict):
            continue
        paths.append(_contest_path_from_mapping(raw, fallback_index=index))
    if not paths:
        raise DiagnosticInputError(f"{path} contains no usable critical paths")
    return tuple(paths)


def _contest_path_from_mapping(raw: dict[str, Any], *, fallback_index: int) -> ContestCriticalPath:
    return ContestCriticalPath(
        path_index=_int(raw.get("path_index"), fallback_index),
        slack_ns=_float(raw.get("slack_ns")),
        requirement_ns=_float(raw.get("requirement_ns")),
        datapath_delay_ns=_float(raw.get("datapath_delay_ns")),
        net_delay_ns=_float(raw.get("net_delay_ns")),
        logic_delay_ns=_float(raw.get("logic_delay_ns")),
        logic_levels=_int(raw.get("logic_levels"), 0),
        group=str(raw.get("group") or ""),
        startpoint_pin=str(raw.get("startpoint_pin") or ""),
        endpoint_pin=str(raw.get("endpoint_pin") or ""),
        pins=tuple(_string_list(raw.get("pins"))),
        cells=tuple(_string_list(raw.get("cells"))),
        nets=tuple(_string_list(raw.get("nets"))),
        net_source_pins=tuple(_string_list(raw.get("net_source_pins"))),
        net_sink_pins=tuple(_string_list(raw.get("net_sink_pins"))),
    )


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if isinstance(item, str) and item]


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


def locate_candidate_json(args: argparse.Namespace, artifact_dir: Path) -> Path:
    if args.candidate_json is not None:
        path = args.candidate_json.resolve()
        if not path.exists() or not path.is_file():
            raise DiagnosticInputError(f"candidate JSON not found: {path}")
        return path
    candidates = sorted(artifact_dir.glob("artifacts/runs/**/*.candidate.json"))
    if not candidates:
        raise DiagnosticInputError(
            "candidate JSON not found under artifact artifacts/runs/**; "
            "provide --candidate-json"
        )
    return candidates[-1].resolve()


def locate_feature_snapshot(artifact_dir: Path) -> Path | None:
    snapshots = sorted(logs_dir(artifact_dir).glob("rw_feature_snapshot_*.json"))
    return snapshots[-1].resolve() if snapshots else None


def locate_dcp(
    args: argparse.Namespace,
    artifact_dir: Path,
    candidate: dict[str, Any],
    feature_snapshot: dict[str, Any],
) -> Path:
    candidates: list[Path] = []
    if args.dcp is not None:
        candidates.append(args.dcp)
    for value in (
        candidate.get("checkpoint_path"),
        feature_snapshot.get("checkpoint_path"),
        candidate.get("official_output"),
    ):
        if isinstance(value, str) and value:
            candidates.append(Path(value))
    candidates.extend(sorted(artifact_dir.glob("**/*.dcp")))
    for candidate_path in candidates:
        path = candidate_path.expanduser().resolve()
        if path.exists() and path.is_file():
            return path
    searched = [str(path) for path in candidates]
    raise DiagnosticInputError(
        "required DCP not found. Searched artifact DCPs, candidate checkpoint_path, "
        f"feature snapshot checkpoint_path, and --dcp. candidates={searched}"
    )


def load_planning_input(args: argparse.Namespace) -> PlanningRunInput:
    artifact_dir = resolve_artifact_dir(args.artifact_dir)
    critical_paths_path = locate_critical_paths(args, artifact_dir)
    candidate_json_path = locate_candidate_json(args, artifact_dir)
    feature_snapshot_path = locate_feature_snapshot(artifact_dir)
    candidate = load_json(candidate_json_path)
    if not isinstance(candidate, dict):
        raise DiagnosticInputError(f"candidate JSON is not an object: {candidate_json_path}")
    action_id = candidate.get("action_id")
    if not isinstance(action_id, str) or not action_id:
        raise DiagnosticInputError(f"candidate JSON missing action_id: {candidate_json_path}")
    raw_params = candidate.get("action_params")
    if not isinstance(raw_params, dict):
        raise DiagnosticInputError(f"candidate JSON missing action_params: {candidate_json_path}")
    action_params = dict(raw_params)
    if args.sandbox == "off":
        action_params["clustered_sandbox_enabled"] = False
        action_params["clustered_sandbox_worker_count"] = 1
    feature_snapshot = (
        load_json(feature_snapshot_path)
        if feature_snapshot_path is not None
        else {}
    )
    if not isinstance(feature_snapshot, dict):
        feature_snapshot = {}
    dcp_path = locate_dcp(args, artifact_dir, candidate, feature_snapshot)
    return PlanningRunInput(
        artifact_dir=artifact_dir,
        critical_paths_path=critical_paths_path,
        dcp_path=dcp_path,
        candidate_json_path=candidate_json_path,
        feature_snapshot_path=feature_snapshot_path,
        action_id=action_id,
        action_params=action_params,
        critical_paths=parse_critical_paths(critical_paths_path),
        feature_snapshot=feature_snapshot,
    )


def ensure_worker_classes(args: argparse.Namespace) -> Path:
    classes_dir = args.classes_dir.resolve()
    if args.compile_worker == "always" or (
        args.compile_worker == "auto" and not (classes_dir / "com").exists()
    ):
        classes_dir.mkdir(parents=True, exist_ok=True)
        compile_worker(classes_dir)
    if not (classes_dir / "com").exists():
        raise DiagnosticInputError(
            f"compiled worker classes not found in {classes_dir}; "
            "rerun with --compile-worker auto or --compile-worker always"
        )
    return classes_dir


def run_planning_only(args: argparse.Namespace) -> dict[str, Any]:
    run_input = load_planning_input(args)
    classes_dir = ensure_worker_classes(args)
    worker_home = (
        REPO_ROOT
        / "tools"
        / "phase6"
        / "tmp"
        / "planning_root_diagnostics"
        / f"worker_home_{uuid.uuid4().hex}"
    )
    worker_home.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    try:
        jvm_args = [f"-Duser.home={worker_home.as_posix()}"]
        if args.planning_root_budget is not None:
            if args.planning_root_budget <= 0:
                raise DiagnosticInputError("--planning-root-budget must be positive")
            jvm_args.append(
                f"-Dfpl26.planningRootBudgetOverride={args.planning_root_budget}"
            )
        client = RwWorkerClient(
            classpath=[classes_dir, find_rapidwright_jar()],
            jvm_args=jvm_args,
            env={"APPDATA": str(worker_home), "LOCALAPPDATA": str(worker_home)},
            startup_timeout_sec=min(max(10, args.timeout_sec), 60),
            request_timeout_sec=args.timeout_sec,
            checkpoint_timeout_sec=args.timeout_sec,
            project_root=REPO_ROOT,
        )
        client.start()
        try:
            loaded = client.read_checkpoint(run_input.dcp_path).result
            source_identity = {
                "path": loaded["path"],
                "byte_count": loaded["byte_count"],
                "sha256": loaded["sha256"],
            }
            response = client.plan_clustered_replication(
                action_id=run_input.action_id,
                action_params=run_input.action_params,
                source_checkpoint_identity=source_identity,
                contest_critical_paths=run_input.critical_paths,
                feature_snapshot=run_input.feature_snapshot,
            ).result
        finally:
            client.close()
    finally:
        shutil.rmtree(worker_home, ignore_errors=True)
    elapsed = time.perf_counter() - started
    return {
        "schema_version": 1,
        "mode": "planning_only",
        "sandbox": args.sandbox,
        "artifact_dir": str(run_input.artifact_dir),
        "critical_paths_json": str(run_input.critical_paths_path),
        "candidate_json": str(run_input.candidate_json_path),
        "feature_snapshot_json": (
            str(run_input.feature_snapshot_path)
            if run_input.feature_snapshot_path is not None
            else None
        ),
        "dcp_path": str(run_input.dcp_path),
        "action_id": run_input.action_id,
        "critical_path_count": len(run_input.critical_paths),
        "planning_root_budget_override": args.planning_root_budget,
        "wall_time_sec": round(elapsed, 6),
        "worker_result": response,
    }


def extract_planner_diagnostics(result: dict[str, Any]) -> dict[str, Any]:
    worker = result.get("worker_result")
    if not isinstance(worker, dict):
        return {}
    diagnostics = worker.get("planner_diagnostics")
    if isinstance(diagnostics, dict):
        return diagnostics
    fallback: dict[str, Any] = {}
    for key in (
        "planner_contract",
        "candidate_summaries",
        "rejected_counts_by_reason",
        "ff_search_summary",
        "lut_search_summary",
        "short_cone_search_summary",
        "equivalent_driver_index_summary",
    ):
        if key in worker:
            fallback[key] = worker[key]
    contract = worker.get("planner_contract")
    if isinstance(contract, dict):
        for key in ("planning_root_selection", "planning_root_costs"):
            if key in contract:
                fallback[key] = contract[key]
    return fallback


def write_report(report: dict[str, Any], output_json: Path | None) -> None:
    if output_json is None:
        return
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def print_failure(exc: DiagnosticInputError) -> int:
    print(f"ERROR: {exc}", file=sys.stderr)
    return 2


def safe_main(func) -> int:
    try:
        return int(func())
    except DiagnosticInputError as exc:
        return print_failure(exc)
