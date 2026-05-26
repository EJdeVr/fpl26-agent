from __future__ import annotations

import argparse
import hashlib
import sys
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any


TOOL_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOL_DIR.parents[1]
SRC_ROOT = REPO_ROOT / "src"
BENCHMARK_TOOL_DIR = REPO_ROOT / "tools" / "benchmark"
for import_path in (SRC_ROOT, BENCHMARK_TOOL_DIR):
    if str(import_path) not in sys.path:
        sys.path.insert(0, str(import_path))

from dcp_retention import (  # type: ignore[import-not-found]
    DcpCleanupResult,
    discard_checkpoint_bundle_safely,
    discard_directory_safely,
    existing_checkpoint_bundle_paths,
)
from discovery import discover_dcps  # type: ignore[import-not-found]
from paths import filesystem_safe_id  # type: ignore[import-not-found]
from runner import prepare_worker_classpath  # type: ignore[import-not-found]

from fpl26_agent.config import AgentConfig, load_config
from fpl26_agent.actions import ActionExecutionRequest, build_default_action_registry
from fpl26_agent.features import contracts
from fpl26_agent.features.candidate_groups import (
    BRANCH_SPLITTING_REPORT_SCHEMA_VERSION,
    BranchSplittingConfig,
    apply_selector_validation_to_snapshot,
    apply_branch_splitting_results,
    build_candidate_path_group_snapshot,
    build_selector_valid_branch_split_snapshot,
    plan_branch_splitting,
)
from fpl26_agent.features.cross_group import (
    CROSS_GROUP_CONTEXT_DIAGNOSTICS_SCHEMA_VERSION,
    build_cross_group_context,
)
from fpl26_agent.features.evidence_flags import (
    DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_SCHEMA_VERSION,
    EVIDENCE_FLAG_NAMES,
    EvidenceFlagConfig,
    add_derived_evidence_flags,
)
from fpl26_agent.features.extraction import (
    FEATURE_EVIDENCE_PRODUCER,
    FeatureEvidenceExtractionConfig,
    extract_feature_evidence,
)
from fpl26_agent.features.global_context import build_global_context
from fpl26_agent.features.rapidwright_mapping import (
    RAPIDWRIGHT_ENRICHMENT_SCHEMA,
    RAPIDWRIGHT_MAPPING_REPORT_SCHEMA,
    RAPIDWRIGHT_MAPPING_REPORT_SOURCE,
    apply_rapidwright_enrichment_to_snapshot,
)
from fpl26_agent.features.vivado_congestion import collect_vivado_congestion
from fpl26_agent.features.vivado_blockers import (
    apply_vivado_blockers_to_snapshot,
    attach_vivado_blockers_to_enrichment,
    collect_candidate_group_blockers,
)
from fpl26_agent.features.vivado_timing import (
    VIVADO_CRITICAL_PATH_EXPORT_SCHEMA,
    VIVADO_SELECTOR_VALIDATION_SCHEMA,
    SelectorValidationExport,
    VivadoCriticalPathExport,
    export_vivado_critical_paths,
    validate_candidate_selectors,
)
from fpl26_agent.features.vivado_path_groups import (
    VIVADO_PATH_GROUP_VALIDATION_SCHEMA,
    VivadoPathGroupValidationExport,
    apply_path_group_validation_to_snapshot,
    validate_vivado_path_groups,
)
from fpl26_agent.resources import resolve_resource_plan
from fpl26_agent.recipes.base import validate_recipe_provenance
from fpl26_agent.runtime.measurement import measure_current_best
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient
from fpl26_agent.sessions.vivado_session import VivadoSession
from fpl26_agent.types import EquivalenceMode
from fpl26_agent.utils.json_io import write_json_atomic
from fpl26_agent.validation.equivalence import OfficialLogicalFingerprintCache
from fpl26_agent.validation.checkpoint_manager import (
    CheckpointManager,
    EngineReloadProvenance,
    fingerprint_checkpoint,
)
from fpl26_agent.validation.promotion_gate import (
    PromotionGateRequest,
    run_promotion_gate,
)


DEFAULT_OUTPUT_ROOT = TOOL_DIR / "outputs"
DEFAULT_WORK_ROOT = TOOL_DIR / "_work"
SUMMARY_FILENAME = "feature_extraction_benchmark_summary.json"


class FeatureExtractionBenchmarkError(RuntimeError):
    pass


class _FeatureExtractionFlowComplete(Exception):
    pass


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    return run_benchmark(args)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run a real Vivado/RapidWright smoke benchmark for the feature "
            "extraction reimplementation artifact contracts."
        )
    )
    parser.add_argument("--dcp", type=Path, default=None, help="Explicit routed DCP to benchmark.")
    parser.add_argument(
        "--benchmarks-root",
        type=Path,
        default=REPO_ROOT.parent / "fpl26-benchmarks",
        help="Root to search recursively for .dcp files when --dcp is not supplied.",
    )
    parser.add_argument("--filter", default=None, help="Substring filter applied to DCP paths.")
    parser.add_argument("--max-dcps", type=int, default=None, help="Process at most N DCPs.")
    parser.add_argument("--config", type=Path, default=None, help="Optional config YAML path.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help=(
            "Directory for this run's feature extraction artifacts. When omitted, "
            "a timestamped directory is created under tools/feature_extraction/outputs."
        ),
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=None,
        help=(
            "Directory for temporary benchmark work. When omitted, a timestamped "
            "directory is created under tools/feature_extraction/_work."
        ),
    )
    parser.add_argument(
        "--compile-worker",
        choices=("auto", "always", "never"),
        default="auto",
        help="Compile the Java RapidWright worker before launching it.",
    )
    parser.add_argument(
        "--vivado-command-timeout-sec",
        type=int,
        default=None,
        help="Override Vivado command timeout for this smoke run.",
    )
    parser.add_argument(
        "--max-paths",
        type=int,
        default=200,
        help="Maximum setup timing paths to export with Vivado get_timing_paths.",
    )
    parser.add_argument(
        "--nworst",
        type=int,
        default=10,
        help="Number of worst paths per endpoint requested from Vivado get_timing_paths.",
    )
    parser.add_argument(
        "--top-k-candidate-groups",
        type=int,
        default=5,
        help="Number of timing-only candidate path groups to emit in the snapshot.",
    )
    parser.add_argument(
        "--selector-validation-max-paths",
        type=int,
        default=30,
        help="Maximum setup/hold timing paths to query for each emitted selector.",
    )
    parser.add_argument(
        "--selector-validation-nworst",
        type=int,
        default=30,
        help="Number of worst paths per endpoint for selector validation queries.",
    )
    parser.add_argument(
        "--path-group-validation-max-paths",
        type=int,
        default=20,
        help="Maximum report_timing paths to request for each generated Vivado path group.",
    )
    parser.add_argument(
        "--path-group-validation-nworst",
        type=int,
        default=20,
        help="Number of worst paths per endpoint for generated Vivado path-group validation.",
    )
    parser.add_argument(
        "--save-output-dcp",
        action="store_true",
        help="Retain the case-local official_output.dcp for debugging.",
    )
    parser.add_argument(
        "--exercise-runtime-measurement",
        action="store_true",
        help=(
            "After writing feature-extraction artifacts, run a narrow runtime "
            "measurement smoke using the same live sessions."
        ),
    )
    parser.add_argument(
        "--exercise-physopt-integration",
        action="store_true",
        help=(
            "After feature extraction, run one selected candidate-group "
            "physopt action and remeasure previous-attempt evidence."
        ),
    )
    parser.add_argument(
        "--physopt-action",
        choices=("physopt.runtime", "physopt.explore"),
        default="physopt.runtime",
        help="Physopt action ID to exercise when --exercise-physopt-integration is set.",
    )
    parser.add_argument(
        "--summary",
        type=Path,
        default=None,
        help="Optional aggregate JSON summary path.",
    )
    return parser


def run_benchmark(args: argparse.Namespace) -> int:
    _verify_prompt0_contracts()
    if args.max_dcps is not None and args.max_dcps <= 0:
        raise ValueError("--max-dcps must be positive when provided")
    if args.max_paths <= 0:
        raise ValueError("--max-paths must be positive")
    if args.nworst <= 0:
        raise ValueError("--nworst must be positive")
    if args.top_k_candidate_groups <= 0:
        raise ValueError("--top-k-candidate-groups must be positive")
    if args.selector_validation_max_paths <= 0:
        raise ValueError("--selector-validation-max-paths must be positive")
    if args.selector_validation_nworst <= 0:
        raise ValueError("--selector-validation-nworst must be positive")
    if args.path_group_validation_max_paths <= 0:
        raise ValueError("--path-group-validation-max-paths must be positive")
    if args.path_group_validation_nworst <= 0:
        raise ValueError("--path-group-validation-nworst must be positive")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output_dir = (
        args.output_dir.expanduser().resolve()
        if args.output_dir is not None
        else (DEFAULT_OUTPUT_ROOT / run_id).resolve()
    )
    work_dir = (
        args.work_dir.expanduser().resolve()
        if args.work_dir is not None
        else (DEFAULT_WORK_ROOT / run_id).resolve()
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    summary_path = (
        args.summary.expanduser().resolve()
        if args.summary is not None
        else output_dir / SUMMARY_FILENAME
    )

    selected_dcps, skipped_dcps = _select_dcp_paths(args)
    records: list[dict[str, Any]] = []
    summary: dict[str, Any] = {
        "schema_version": "feature_extraction_benchmark_summary_v1",
        "status": "running",
        "run_id": run_id,
        "repo_root": str(REPO_ROOT),
        "output_dir": str(output_dir),
        "work_dir": str(work_dir),
        "benchmarks_root": str(args.benchmarks_root.expanduser().resolve()),
        "selected_dcp_count": len(selected_dcps),
        "skipped_generated_dcp_count": len(skipped_dcps),
        "skipped_generated_dcps": [str(path) for path in skipped_dcps],
        "compile_worker": args.compile_worker,
        "save_output_dcp": bool(args.save_output_dcp),
        "exercise_runtime_measurement": bool(args.exercise_runtime_measurement),
        "exercise_physopt_integration": bool(args.exercise_physopt_integration),
        "physopt_action": args.physopt_action,
        "timing_export": {
            "max_paths": args.max_paths,
            "nworst": args.nworst,
        },
        "candidate_groups": {
            "top_k": args.top_k_candidate_groups,
        },
        "selector_validation": {
            "max_paths": args.selector_validation_max_paths,
            "nworst": args.selector_validation_nworst,
        },
        "path_group_validation": {
            "max_paths": args.path_group_validation_max_paths,
            "nworst": args.path_group_validation_nworst,
        },
        "branch_splitting": BranchSplittingConfig(
            parent_inspection_limit=args.top_k_candidate_groups,
        ).to_dict(),
        "derived_evidence_flags": {
            "diagnostics_artifact": contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT,
            "threshold_sources": {
                "high_fanout_min": "feature_extraction.high_fanout_min",
                "detour_ratio_min": "policy.detour_ratio_min",
                "net_delay_percent_min": (
                    "policy.routing_dominated_net_delay_fraction_min * 100"
                ),
                "hold_slack_min_ns": "policy.strong_hold_margin_ns_min",
            },
        },
        "rapidwright_mapping": {
            "mapping_only": False,
            "high_fanout_min_source": "feature_extraction.high_fanout_min",
        },
        "cases": records,
    }
    write_json_atomic(summary_path, summary)

    print(f"Repo root: {REPO_ROOT}")
    print(f"Output directory: {output_dir}")
    print(f"Work directory: {work_dir}")
    print(f"DCP count: {len(selected_dcps)}")
    print(f"Output DCP retention: {'keep' if args.save_output_dcp else 'delete'}")
    if skipped_dcps:
        print(f"Skipped generated Output/Scratch DCPs: {len(skipped_dcps)}")
    if not selected_dcps:
        summary["status"] = "failed"
        summary["failure"] = {
            "operation": "select_dcp_paths",
            "error": "No DCP files matched the requested selection.",
        }
        write_json_atomic(summary_path, summary)
        print(f"Wrote summary: {summary_path}")
        return 1

    worker_classpath = prepare_worker_classpath(work_dir, args.compile_worker)
    exit_code = 0
    for case_index, dcp_path in enumerate(selected_dcps, start=1):
        record = run_one_case(
            args=args,
            dcp_path=dcp_path,
            case_index=case_index,
            case_total=len(selected_dcps),
            run_id=run_id,
            output_dir=output_dir,
            work_dir=work_dir,
            worker_classpath=worker_classpath,
        )
        records.append(record)
        write_json_atomic(summary_path, summary)
        _print_case_record(record)
        if record["status"] != "succeeded":
            exit_code = 2

    summary["status"] = "succeeded" if exit_code == 0 else "failed"
    write_json_atomic(summary_path, summary)
    print(f"Wrote summary: {summary_path}")
    return exit_code


def run_one_case(
    *,
    args: argparse.Namespace,
    dcp_path: Path,
    case_index: int,
    case_total: int,
    run_id: str,
    output_dir: Path,
    work_dir: Path,
    worker_classpath: list[Path] | None,
) -> dict[str, Any]:
    started = time.perf_counter()
    case_name = f"{case_index:02d}_{filesystem_safe_id(dcp_path.stem)}"
    case_output_dir = (output_dir / case_name).resolve()
    case_work_dir = (work_dir / case_name).resolve()
    artifacts_dir = case_output_dir / "artifacts"
    scratch_root = case_work_dir / "scratch"
    official_output = case_output_dir / "official_output.dcp"
    case_output_dir.mkdir(parents=True, exist_ok=True)
    case_work_dir.mkdir(parents=True, exist_ok=True)
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    artifact_paths = {
        artifact_name: artifacts_dir / artifact_name
        for artifact_name in contracts.FEATURE_EXTRACTION_ARTIFACT_FILENAMES
    }
    extra_artifact_paths = {
        "vivado_congestion_report.txt": artifacts_dir / "vivado_congestion_report.txt",
    }
    if args.exercise_runtime_measurement or args.exercise_physopt_integration:
        extra_artifact_paths["runtime_measurement_summary.json"] = (
            artifacts_dir / "runtime_measurement_summary.json"
        )
    if args.exercise_physopt_integration:
        extra_artifact_paths["physopt_integration_smoke.json"] = (
            artifacts_dir / "physopt_integration_smoke.json"
        )
        extra_artifact_paths["post_physopt_feature_extraction.json"] = (
            artifacts_dir / "post_physopt_feature_extraction.json"
        )
    producer_statuses = _producer_statuses()
    _write_initial_artifacts(artifact_paths, producer_statuses)

    config = _load_case_config(
        config_path=args.config,
        benchmark_id=dcp_path.stem,
        vivado_command_timeout_sec=args.vivado_command_timeout_sec,
    )
    resource_plan = resolve_resource_plan(config)
    manager = CheckpointManager(
        input_dcp=dcp_path,
        official_output=official_output,
        scratch_root=scratch_root,
        scratch_prefix=config.paths.scratch_prefix,
    )

    operation = "prepare"
    status = "failed"
    failure: dict[str, Any] | None = None
    initialization: dict[str, Any] | None = None
    reload_provenance: EngineReloadProvenance | None = None
    input_identity = fingerprint_checkpoint(dcp_path).to_dict()
    tools: dict[str, Any] = {
        "vivado": {
            "status": "not_started",
            "executable": config.vivado.executable,
            "startup_timeout_sec": config.vivado.startup_timeout_sec,
            "command_timeout_sec": config.vivado.command_timeout_sec,
        },
        "rapidwright": {
            "status": "not_started",
            "java_executable": config.rw_worker.java_executable,
            "main_class": config.rw_worker.main_class,
            "startup_timeout_sec": config.rw_worker.startup_timeout_sec,
            "request_timeout_sec": config.rw_worker.request_timeout_sec,
            "checkpoint_timeout_sec": config.rw_worker.checkpoint_timeout_sec,
        },
    }
    vivado: VivadoSession | None = None
    rw_worker: RwWorkerClient | None = None
    cleanup = DcpCleanupResult()
    global_context_payload: dict[str, Any] | None = None
    rapidwright_mapping_report: dict[str, Any] | None = None
    rapidwright_enrichment_report: dict[str, Any] | None = None
    vivado_blocker_report: dict[str, Any] | None = None
    branch_splitting_report: dict[str, Any] | None = None
    cross_group_context_diagnostics: dict[str, Any] | None = None
    derived_evidence_flags_diagnostics: dict[str, Any] | None = None
    candidate_snapshot: dict[str, Any] | None = None
    physopt_integration_smoke: dict[str, Any] | None = None

    try:
        operation = "initialize_official_checkpoint"
        initialization_result = manager.initialize_official()
        initialization = {
            "action": initialization_result.action,
            "official_output": str(initialization_result.official_output),
            "source": str(initialization_result.source),
            "identity": (
                None
                if initialization_result.identity is None
                else initialization_result.identity.to_dict()
            ),
        }

        operation = "start_vivado"
        vivado = VivadoSession(
            executable=config.vivado.executable,
            startup_timeout_sec=config.vivado.startup_timeout_sec,
            command_timeout_sec=config.vivado.command_timeout_sec,
            max_threads=resource_plan.vivado_max_threads_effective,
            project_root=config.repo_root,
        )
        vivado.start()
        tools["vivado"]["status"] = "started"
        if vivado.thread_budget is not None:
            tools["vivado"]["thread_budget"] = vivado.thread_budget.to_dict()

        operation = "start_rapidwright"
        rw_worker = RwWorkerClient(
            java_executable=config.rw_worker.java_executable,
            classpath=(
                tuple(worker_classpath)
                if worker_classpath is not None
                else config.rw_worker.classpath
            ),
            jvm_args=config.rw_worker.jvm_args,
            main_class=config.rw_worker.main_class,
            startup_timeout_sec=config.rw_worker.startup_timeout_sec,
            request_timeout_sec=config.rw_worker.request_timeout_sec,
            checkpoint_timeout_sec=config.rw_worker.checkpoint_timeout_sec,
            feature_timeout_sec=config.rw_worker.feature_timeout_sec,
            project_root=config.repo_root,
        )
        rw_worker.start()
        tools["rapidwright"]["status"] = "started"

        operation = "reload_engines"
        reload_provenance = manager.reload_engines(
            vivado,
            rw_worker,
            action="feature_extraction_benchmark",
        )
        _verify_identity_consistency(reload_provenance)
        tools["vivado"]["status"] = "opened_checkpoint"
        tools["rapidwright"]["status"] = "reloaded_checkpoint"

        operation = "extract_feature_evidence"
        extraction_config = _feature_evidence_config_from_args(args, config)
        runtime_measurement = None
        if args.exercise_runtime_measurement or args.exercise_physopt_integration:
            operation = "exercise_runtime_measurement"
            runtime_measurement = measure_current_best(
                vivado_session=vivado,
                rw_worker=rw_worker,
                checkpoint_identity=reload_provenance.checkpoint,
                benchmark_id=dcp_path.stem,
                contest_clock=config.contest_clock,
                feature_extraction=config.feature_extraction,
                thresholds=config.policy,
                critical_path_count=args.max_paths,
                vivado_congestion_report_path=extra_artifact_paths[
                    "vivado_congestion_report.txt"
                ],
                feature_evidence_config=extraction_config,
            )
            if runtime_measurement.feature_extraction_result is None:
                raise FeatureExtractionBenchmarkError(
                    "Runtime measurement did not expose feature extraction artifacts"
                )
            extraction_result = runtime_measurement.feature_extraction_result
            write_json_atomic(
                extra_artifact_paths["runtime_measurement_summary.json"],
                _runtime_measurement_smoke_payload(runtime_measurement),
            )
        else:
            extraction_result = extract_feature_evidence(
                benchmark_id=dcp_path.stem,
                iteration=0,
                target_clock=config.contest_clock,
                checkpoint_identity=reload_provenance.checkpoint,
                vivado_session=vivado,
                rw_worker=rw_worker,
                config=extraction_config,
                vivado_congestion_report_path=extra_artifact_paths[
                    "vivado_congestion_report.txt"
                ],
            )
        for artifact_name, artifact_payload in extraction_result.artifacts.items():
            write_json_atomic(artifact_paths[artifact_name], artifact_payload)

        critical_path_export = extraction_result.vivado_critical_path_export
        selector_validation_export = extraction_result.selector_validation_export
        path_group_validation_export = extraction_result.path_group_validation_export
        global_context_payload = dict(extraction_result.feature_snapshot.global_context)
        candidate_snapshot = dict(
            extraction_result.feature_snapshot.candidate_path_group_snapshot
        )
        rapidwright_mapping_report = dict(
            extraction_result.rapidwright_mapping_report
        )
        rapidwright_enrichment_report = dict(
            extraction_result.rapidwright_enrichment_report
        )
        vivado_blocker_report = dict(extraction_result.vivado_blocker_report)
        branch_splitting_report = dict(extraction_result.branch_splitting_report)
        cross_group_context_diagnostics = dict(
            extraction_result.cross_group_context_diagnostics
        )
        derived_evidence_flags_diagnostics = dict(
            extraction_result.derived_evidence_flags_diagnostics
        )
        _update_producer_statuses_from_extraction(
            producer_statuses=producer_statuses,
            candidate_snapshot=candidate_snapshot,
            critical_path_export=critical_path_export,
            selector_validation_export=selector_validation_export,
            path_group_validation_export=path_group_validation_export,
            global_context_payload=global_context_payload,
            rapidwright_mapping_report=rapidwright_mapping_report,
            rapidwright_enrichment_report=rapidwright_enrichment_report,
            branch_splitting_report=branch_splitting_report,
            cross_group_context_diagnostics=cross_group_context_diagnostics,
            derived_evidence_flags_diagnostics=derived_evidence_flags_diagnostics,
            top_k=args.top_k_candidate_groups,
        )
        if args.exercise_physopt_integration:
            if runtime_measurement is None:
                raise FeatureExtractionBenchmarkError(
                    "Physopt integration smoke requires runtime measurement evidence"
                )
            operation = "exercise_physopt_integration"
            physopt_integration_smoke = _exercise_physopt_integration_smoke(
                action_id=args.physopt_action,
                measurement=runtime_measurement,
                vivado=vivado,
                rw_worker=rw_worker,
                manager=manager,
                config=config,
                extraction_config=extraction_config,
                dcp_path=dcp_path,
                artifacts_dir=artifacts_dir,
                provenance_checkpoint=reload_provenance.checkpoint,
                physopt_artifact_path=extra_artifact_paths[
                    "physopt_integration_smoke.json"
                ],
                post_feature_artifact_path=extra_artifact_paths[
                    "post_physopt_feature_extraction.json"
                ],
                critical_path_count=args.max_paths,
            )
        status = "succeeded"
        raise _FeatureExtractionFlowComplete()

        operation = "export_vivado_critical_paths"
        critical_path_export = export_vivado_critical_paths(
            vivado,
            config.contest_clock,
            max_paths=args.max_paths,
            nworst=args.nworst,
        )
        write_json_atomic(
            artifact_paths[contracts.VIVADO_CRITICAL_PATHS_ARTIFACT],
            critical_path_export.to_dict(),
        )
        producer_statuses[contracts.VIVADO_CRITICAL_PATHS_ARTIFACT] = (
            _vivado_critical_paths_status(critical_path_export)
        )

        operation = "build_candidate_path_group_snapshot"
        candidate_snapshot = build_candidate_path_group_snapshot(
            critical_path_export,
            iteration=0,
            top_k=args.top_k_candidate_groups,
        )
        write_json_atomic(
            artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
            candidate_snapshot,
        )
        producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
            _candidate_path_group_snapshot_status(
                candidate_snapshot,
                top_k=args.top_k_candidate_groups,
            )
        )

        operation = "validate_candidate_selectors"
        selector_validation_export = validate_candidate_selectors(
            vivado,
            candidate_snapshot,
            max_paths=args.selector_validation_max_paths,
            nworst=args.selector_validation_nworst,
        )
        write_json_atomic(
            artifact_paths[contracts.SELECTOR_VALIDATION_ARTIFACT],
            selector_validation_export.to_dict(),
        )
        producer_statuses[contracts.SELECTOR_VALIDATION_ARTIFACT] = (
            _selector_validation_status(selector_validation_export)
        )

        operation = "apply_selector_validation_to_snapshot"
        candidate_snapshot = apply_selector_validation_to_snapshot(
            candidate_snapshot,
            selector_validation_export,
        )
        write_json_atomic(
            artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
            candidate_snapshot,
        )
        producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
            _candidate_path_group_snapshot_status(
                candidate_snapshot,
                top_k=args.top_k_candidate_groups,
            )
        )

        operation = "validate_vivado_path_groups"
        path_group_validation_export = validate_vivado_path_groups(
            vivado,
            candidate_snapshot,
            max_paths=args.path_group_validation_max_paths,
            nworst=args.path_group_validation_nworst,
        )
        write_json_atomic(
            artifact_paths[contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT],
            path_group_validation_export.to_dict(),
        )
        producer_statuses[contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT] = (
            _vivado_path_group_validation_status(path_group_validation_export)
        )

        operation = "apply_path_group_validation_to_snapshot"
        candidate_snapshot = apply_path_group_validation_to_snapshot(
            candidate_snapshot,
            path_group_validation_export,
        )
        write_json_atomic(
            artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
            candidate_snapshot,
        )
        producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
            _candidate_path_group_snapshot_status(
                candidate_snapshot,
                top_k=args.top_k_candidate_groups,
            )
        )

        operation = "build_global_context"
        global_context_payload = build_global_context(
            vivado,
            target_clock=config.contest_clock,
            checkpoint_id=_checkpoint_id(input_identity),
            vivado_path_export=critical_path_export,
        )
        operation = "collect_vivado_congestion"
        global_context_payload["vivado_congestion_summary"] = collect_vivado_congestion(
            vivado,
            raw_report_path=extra_artifact_paths["vivado_congestion_report.txt"],
        )
        write_json_atomic(
            artifact_paths[contracts.GLOBAL_CONTEXT_ARTIFACT],
            global_context_payload,
        )
        producer_statuses[contracts.GLOBAL_CONTEXT_ARTIFACT] = (
            _global_context_status(global_context_payload)
        )

        operation = "enrich_candidate_path_groups"
        enrichment_response = rw_worker.enrich_candidate_path_groups(
            checkpoint=reload_provenance.checkpoint,
            candidate_path_group_snapshot=candidate_snapshot,
            vivado_path_export=critical_path_export,
            mapping_only=False,
            high_fanout_min=config.feature_extraction.high_fanout_min,
            vivado_congestion_summary=global_context_payload.get(
                "vivado_congestion_summary"
            ),
        )
        rapidwright_enrichment_report = dict(enrichment_response.result)
        route_pressure_summary = rapidwright_enrichment_report.get(
            "rapidwright_routing_pressure_summary"
        )
        if isinstance(route_pressure_summary, dict):
            global_context_payload["rapidwright_routing_pressure_summary"] = (
                route_pressure_summary
            )
            write_json_atomic(
                artifact_paths[contracts.GLOBAL_CONTEXT_ARTIFACT],
                global_context_payload,
            )
            producer_statuses[contracts.GLOBAL_CONTEXT_ARTIFACT] = (
                _global_context_status(global_context_payload)
            )
        embedded_mapping_report = rapidwright_enrichment_report.get("mapping_report")
        if not isinstance(embedded_mapping_report, dict):
            raise FeatureExtractionBenchmarkError(
                "RapidWright enrichment response did not include mapping_report"
            )
        rapidwright_mapping_report = embedded_mapping_report
        write_json_atomic(
            artifact_paths[contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT],
            rapidwright_mapping_report,
        )
        producer_statuses[contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT] = (
            _rapidwright_mapping_report_status(rapidwright_mapping_report)
        )

        write_json_atomic(
            artifact_paths[contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT],
            rapidwright_enrichment_report,
        )
        producer_statuses[contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT] = (
            _rapidwright_enrichment_status(rapidwright_enrichment_report)
        )

        operation = "apply_rapidwright_enrichment_to_snapshot"
        candidate_snapshot = apply_rapidwright_enrichment_to_snapshot(
            candidate_snapshot,
            rapidwright_enrichment_report,
        )
        operation = "collect_vivado_candidate_group_blockers"
        vivado_blocker_report = collect_candidate_group_blockers(
            vivado,
            checkpoint=reload_provenance.checkpoint,
            candidate_path_group_snapshot=candidate_snapshot,
            vivado_path_export=critical_path_export,
        )
        rapidwright_enrichment_report = attach_vivado_blockers_to_enrichment(
            rapidwright_enrichment_report,
            vivado_blocker_report,
        )
        candidate_snapshot = apply_vivado_blockers_to_snapshot(
            candidate_snapshot,
            vivado_blocker_report,
        )
        write_json_atomic(
            artifact_paths[contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT],
            rapidwright_enrichment_report,
        )
        producer_statuses[contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT] = (
            _rapidwright_enrichment_status(rapidwright_enrichment_report)
        )
        write_json_atomic(
            artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
            candidate_snapshot,
        )
        producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
            _candidate_path_group_snapshot_status(
                candidate_snapshot,
                top_k=args.top_k_candidate_groups,
            )
        )
        operation = "plan_branch_splitting"
        branch_config = BranchSplittingConfig(
            parent_inspection_limit=args.top_k_candidate_groups,
        )
        branch_plan = plan_branch_splitting(
            candidate_snapshot,
            vivado_path_export=critical_path_export,
            rapidwright_enrichment_report=rapidwright_enrichment_report,
            top_k=args.top_k_candidate_groups,
            selector_validation_max_paths=args.selector_validation_max_paths,
            selector_validation_nworst=args.selector_validation_nworst,
            config=branch_config,
        )
        branch_splitting_report = branch_plan.report
        write_json_atomic(
            artifact_paths[contracts.BRANCH_SPLITTING_REPORT_ARTIFACT],
            branch_splitting_report,
        )
        producer_statuses[contracts.BRANCH_SPLITTING_REPORT_ARTIFACT] = (
            _branch_splitting_status(branch_splitting_report)
        )

        split_candidate_groups = branch_plan.split_candidate_snapshot.get(
            "candidate_path_groups",
            [],
        )
        if isinstance(split_candidate_groups, list) and split_candidate_groups:
            operation = "validate_branch_split_selectors"
            split_selector_validation_export = validate_candidate_selectors(
                vivado,
                branch_plan.split_candidate_snapshot,
                max_paths=args.selector_validation_max_paths,
                nworst=args.selector_validation_nworst,
            )

            operation = "filter_selector_valid_branch_splits"
            selector_valid_split_snapshot = build_selector_valid_branch_split_snapshot(
                branch_plan.split_candidate_snapshot,
                split_selector_validation_export,
            )
            selector_valid_groups = selector_valid_split_snapshot.get(
                "candidate_path_groups",
                [],
            )
            if isinstance(selector_valid_groups, list) and selector_valid_groups:
                operation = "validate_branch_split_path_groups"
                split_path_group_validation_export = validate_vivado_path_groups(
                    vivado,
                    selector_valid_split_snapshot,
                    max_paths=args.path_group_validation_max_paths,
                    nworst=args.path_group_validation_nworst,
                )
                operation = "apply_branch_split_path_group_validation"
                selector_valid_split_snapshot = apply_path_group_validation_to_snapshot(
                    selector_valid_split_snapshot,
                    split_path_group_validation_export,
                )
            else:
                split_path_group_validation_export = VivadoPathGroupValidationExport(
                    target_clock=branch_plan.split_candidate_snapshot["target_clock"],
                    max_paths_requested=args.path_group_validation_max_paths,
                    nworst_requested=args.path_group_validation_nworst,
                    results=(),
                )

            operation = "apply_branch_splitting_results"
            previous_candidate_ids = _candidate_group_ids(candidate_snapshot)
            branch_result = apply_branch_splitting_results(
                candidate_snapshot,
                branch_splitting_report=branch_splitting_report,
                selector_valid_split_snapshot=selector_valid_split_snapshot,
                split_selector_validation_export=split_selector_validation_export,
                split_path_group_validation_export=(
                    split_path_group_validation_export.to_dict()
                ),
                top_k=args.top_k_candidate_groups,
            )
            branch_splitting_report = branch_result.report
            candidate_snapshot = branch_result.candidate_path_group_snapshot
            replacement_applied = (
                _candidate_group_ids(candidate_snapshot) != previous_candidate_ids
            )
            write_json_atomic(
                artifact_paths[contracts.BRANCH_SPLITTING_REPORT_ARTIFACT],
                branch_splitting_report,
            )
            producer_statuses[contracts.BRANCH_SPLITTING_REPORT_ARTIFACT] = (
                _branch_splitting_status(branch_splitting_report)
            )
            write_json_atomic(
                artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
                candidate_snapshot,
            )
            producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
                _candidate_path_group_snapshot_status(
                    candidate_snapshot,
                    top_k=args.top_k_candidate_groups,
                )
            )

            if replacement_applied:
                operation = "validate_final_candidate_selectors"
                selector_validation_export = validate_candidate_selectors(
                    vivado,
                    candidate_snapshot,
                    max_paths=args.selector_validation_max_paths,
                    nworst=args.selector_validation_nworst,
                )
                write_json_atomic(
                    artifact_paths[contracts.SELECTOR_VALIDATION_ARTIFACT],
                    selector_validation_export.to_dict(),
                )
                producer_statuses[contracts.SELECTOR_VALIDATION_ARTIFACT] = (
                    _selector_validation_status(selector_validation_export)
                )

                operation = "apply_final_selector_validation_to_snapshot"
                candidate_snapshot = apply_selector_validation_to_snapshot(
                    candidate_snapshot,
                    selector_validation_export,
                )
                write_json_atomic(
                    artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
                    candidate_snapshot,
                )
                producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
                    _candidate_path_group_snapshot_status(
                        candidate_snapshot,
                        top_k=args.top_k_candidate_groups,
                    )
                )

                operation = "validate_final_vivado_path_groups"
                path_group_validation_export = validate_vivado_path_groups(
                    vivado,
                    candidate_snapshot,
                    max_paths=args.path_group_validation_max_paths,
                    nworst=args.path_group_validation_nworst,
                )
                write_json_atomic(
                    artifact_paths[contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT],
                    path_group_validation_export.to_dict(),
                )
                producer_statuses[contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT] = (
                    _vivado_path_group_validation_status(path_group_validation_export)
                )

                operation = "apply_final_path_group_validation_to_snapshot"
                candidate_snapshot = apply_path_group_validation_to_snapshot(
                    candidate_snapshot,
                    path_group_validation_export,
                )
                write_json_atomic(
                    artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
                    candidate_snapshot,
                )
                producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
                    _candidate_path_group_snapshot_status(
                        candidate_snapshot,
                        top_k=args.top_k_candidate_groups,
                    )
                )

                operation = "enrich_final_candidate_path_groups"
                enrichment_response = rw_worker.enrich_candidate_path_groups(
                    checkpoint=reload_provenance.checkpoint,
                    candidate_path_group_snapshot=candidate_snapshot,
                    vivado_path_export=critical_path_export,
                    mapping_only=False,
                    high_fanout_min=config.feature_extraction.high_fanout_min,
                    vivado_congestion_summary=global_context_payload.get(
                        "vivado_congestion_summary"
                    ),
                )
                rapidwright_enrichment_report = dict(enrichment_response.result)
                route_pressure_summary = rapidwright_enrichment_report.get(
                    "rapidwright_routing_pressure_summary"
                )
                if isinstance(route_pressure_summary, dict):
                    global_context_payload["rapidwright_routing_pressure_summary"] = (
                        route_pressure_summary
                    )
                    write_json_atomic(
                        artifact_paths[contracts.GLOBAL_CONTEXT_ARTIFACT],
                        global_context_payload,
                    )
                    producer_statuses[contracts.GLOBAL_CONTEXT_ARTIFACT] = (
                        _global_context_status(global_context_payload)
                    )
                embedded_mapping_report = rapidwright_enrichment_report.get(
                    "mapping_report"
                )
                if not isinstance(embedded_mapping_report, dict):
                    raise FeatureExtractionBenchmarkError(
                        "RapidWright final enrichment response did not include mapping_report"
                    )
                rapidwright_mapping_report = embedded_mapping_report
                write_json_atomic(
                    artifact_paths[contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT],
                    rapidwright_mapping_report,
                )
                producer_statuses[contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT] = (
                    _rapidwright_mapping_report_status(rapidwright_mapping_report)
                )
                write_json_atomic(
                    artifact_paths[contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT],
                    rapidwright_enrichment_report,
                )
                producer_statuses[contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT] = (
                    _rapidwright_enrichment_status(rapidwright_enrichment_report)
                )

                operation = "apply_final_rapidwright_enrichment_to_snapshot"
                candidate_snapshot = apply_rapidwright_enrichment_to_snapshot(
                    candidate_snapshot,
                    rapidwright_enrichment_report,
                )
                operation = "collect_final_vivado_candidate_group_blockers"
                vivado_blocker_report = collect_candidate_group_blockers(
                    vivado,
                    checkpoint=reload_provenance.checkpoint,
                    candidate_path_group_snapshot=candidate_snapshot,
                    vivado_path_export=critical_path_export,
                )
                rapidwright_enrichment_report = attach_vivado_blockers_to_enrichment(
                    rapidwright_enrichment_report,
                    vivado_blocker_report,
                )
                candidate_snapshot = apply_vivado_blockers_to_snapshot(
                    candidate_snapshot,
                    vivado_blocker_report,
                )
                write_json_atomic(
                    artifact_paths[contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT],
                    rapidwright_enrichment_report,
                )
                producer_statuses[contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT] = (
                    _rapidwright_enrichment_status(rapidwright_enrichment_report)
                )
                write_json_atomic(
                    artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
                    candidate_snapshot,
                )
                producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
                    _candidate_path_group_snapshot_status(
                        candidate_snapshot,
                        top_k=args.top_k_candidate_groups,
                    )
                )
        operation = "build_cross_group_context"
        cross_group_result = build_cross_group_context(
            snapshot=candidate_snapshot,
            rapidwright_enrichment=rapidwright_enrichment_report,
            global_context=global_context_payload,
        )
        candidate_snapshot = cross_group_result.candidate_path_group_snapshot
        cross_group_context_diagnostics = cross_group_result.diagnostics
        write_json_atomic(
            artifact_paths[contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT],
            cross_group_context_diagnostics,
        )
        producer_statuses[contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT] = (
            _cross_group_context_diagnostics_status(cross_group_context_diagnostics)
        )
        write_json_atomic(
            artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
            candidate_snapshot,
        )
        producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
            _candidate_path_group_snapshot_status(
                candidate_snapshot,
                top_k=args.top_k_candidate_groups,
            )
        )
        operation = "add_derived_evidence_flags"
        evidence_flag_config = EvidenceFlagConfig(
            net_delay_percent_min=(
                config.policy.routing_dominated_net_delay_fraction_min * 100.0
            ),
            detour_ratio_min=config.policy.detour_ratio_min,
            high_fanout_min=config.feature_extraction.high_fanout_min,
            hold_slack_min_ns=config.policy.strong_hold_margin_ns_min,
        )
        evidence_flag_result = add_derived_evidence_flags(
            snapshot=candidate_snapshot,
            global_context=global_context_payload,
            config=evidence_flag_config,
        )
        candidate_snapshot = evidence_flag_result.candidate_path_group_snapshot
        derived_evidence_flags_diagnostics = evidence_flag_result.diagnostics
        write_json_atomic(
            artifact_paths[contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT],
            derived_evidence_flags_diagnostics,
        )
        producer_statuses[
            contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT
        ] = _derived_evidence_flags_diagnostics_status(
            derived_evidence_flags_diagnostics
        )
        write_json_atomic(
            artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
            candidate_snapshot,
        )
        producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
            _candidate_path_group_snapshot_status(
                candidate_snapshot,
                top_k=args.top_k_candidate_groups,
            )
        )
        status = "succeeded"
    except _FeatureExtractionFlowComplete:
        pass
    except Exception as exc:
        failure = {
            "operation": operation,
            "error": _exception_summary(exc),
        }
        if operation == "export_vivado_critical_paths":
            failed_artifact = _failed_artifact(
                artifact_name=contracts.VIVADO_CRITICAL_PATHS_ARTIFACT,
                schema_or_contract_version=VIVADO_CRITICAL_PATH_EXPORT_SCHEMA,
                producer="fpl26_agent.features.vivado_timing",
                reason="Vivado critical path export failed; no synthetic paths emitted.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.VIVADO_CRITICAL_PATHS_ARTIFACT] = failed_artifact
            try:
                write_json_atomic(
                    artifact_paths[contracts.VIVADO_CRITICAL_PATHS_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "build_candidate_path_group_snapshot":
            failed_artifact = _failed_artifact(
                artifact_name=contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
                schema_or_contract_version=(
                    contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
                ),
                producer="fpl26_agent.features.candidate_groups",
                reason="Candidate group snapshot build failed; no synthetic groups emitted.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation in {
            "validate_candidate_selectors",
            "validate_branch_split_selectors",
            "validate_final_candidate_selectors",
        }:
            failed_artifact = _failed_artifact(
                artifact_name=contracts.SELECTOR_VALIDATION_ARTIFACT,
                schema_or_contract_version=VIVADO_SELECTOR_VALIDATION_SCHEMA,
                producer="fpl26_agent.features.vivado_timing.selector_validation",
                reason="Vivado selector validation failed; no synthetic validation emitted.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.SELECTOR_VALIDATION_ARTIFACT] = failed_artifact
            try:
                write_json_atomic(
                    artifact_paths[contracts.SELECTOR_VALIDATION_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation in {
            "apply_selector_validation_to_snapshot",
            "filter_selector_valid_branch_splits",
            "apply_final_selector_validation_to_snapshot",
        }:
            failed_artifact = _failed_artifact(
                artifact_name=contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
                schema_or_contract_version=(
                    contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
                ),
                producer="fpl26_agent.features.candidate_groups",
                reason="Selector validation could not be applied to the snapshot.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation in {
            "validate_vivado_path_groups",
            "validate_branch_split_path_groups",
            "validate_final_vivado_path_groups",
        }:
            failed_artifact = _failed_artifact(
                artifact_name=contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT,
                schema_or_contract_version=VIVADO_PATH_GROUP_VALIDATION_SCHEMA,
                producer="fpl26_agent.features.vivado_path_groups",
                reason="Vivado generated path-group validation failed; no synthetic validation emitted.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation in {
            "apply_path_group_validation_to_snapshot",
            "apply_branch_split_path_group_validation",
            "apply_final_path_group_validation_to_snapshot",
        }:
            failed_artifact = _failed_artifact(
                artifact_name=contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
                schema_or_contract_version=(
                    contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
                ),
                producer="fpl26_agent.features.vivado_path_groups",
                reason="Vivado path-group validation could not be applied to the snapshot.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "build_global_context":
            failed_artifact = _failed_artifact(
                artifact_name=contracts.GLOBAL_CONTEXT_ARTIFACT,
                schema_or_contract_version=contracts.GLOBAL_CONTEXT_SCHEMA_VERSION,
                producer="fpl26_agent.features.global_context",
                reason="Minimal global context extraction failed; no synthetic global context emitted.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.GLOBAL_CONTEXT_ARTIFACT] = failed_artifact
            try:
                write_json_atomic(
                    artifact_paths[contracts.GLOBAL_CONTEXT_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation in {
            "enrich_candidate_path_groups",
            "enrich_final_candidate_path_groups",
        }:
            failed_artifact = _failed_artifact(
                artifact_name=contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT,
                schema_or_contract_version=RAPIDWRIGHT_MAPPING_REPORT_SCHEMA,
                producer="RapidWright CandidateGroupFeatureService mapping",
                reason="RapidWright candidate group mapping failed; no synthetic mapping emitted.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
            failed_enrichment_artifact = _failed_artifact(
                artifact_name=contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT,
                schema_or_contract_version=RAPIDWRIGHT_ENRICHMENT_SCHEMA,
                producer="RapidWright CandidateGroupFeatureService enrichment",
                reason=(
                    "RapidWright candidate group enrichment failed; no synthetic "
                    "geometry, route branch, or fanout evidence emitted."
                ),
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT] = (
                failed_enrichment_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT],
                    failed_enrichment_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation in {
            "apply_rapidwright_enrichment_to_snapshot",
            "apply_final_rapidwright_enrichment_to_snapshot",
        }:
            failed_artifact = _failed_artifact(
                artifact_name=contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
                schema_or_contract_version=(
                    contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
                ),
                producer="fpl26_agent.features.rapidwright_mapping",
                reason=(
                    "RapidWright placement geometry, route branch, and fanout evidence "
                    "could not be applied to the snapshot."
                ),
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation in {
            "collect_vivado_candidate_group_blockers",
            "collect_final_vivado_candidate_group_blockers",
        }:
            failed_artifact = _failed_artifact(
                artifact_name=contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
                schema_or_contract_version=(
                    contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
                ),
                producer="fpl26_agent.features.vivado_blockers",
                reason=(
                    "Vivado candidate-group blocker properties could not be "
                    "collected or applied to the snapshot."
                ),
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation in {
            "plan_branch_splitting",
            "apply_branch_splitting_results",
        }:
            failed_artifact = _failed_artifact(
                artifact_name=contracts.BRANCH_SPLITTING_REPORT_ARTIFACT,
                schema_or_contract_version=BRANCH_SPLITTING_REPORT_SCHEMA_VERSION,
                producer="fpl26_agent.features.candidate_groups.branch_splitting",
                reason="Branch splitting failed; no synthetic split report emitted.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.BRANCH_SPLITTING_REPORT_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.BRANCH_SPLITTING_REPORT_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "build_cross_group_context":
            failed_artifact = _failed_artifact(
                artifact_name=contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
                schema_or_contract_version=CROSS_GROUP_CONTEXT_DIAGNOSTICS_SCHEMA_VERSION,
                producer="fpl26_agent.features.cross_group",
                reason=(
                    "Cross-group context construction failed; no synthetic "
                    "reference-to-other relationships emitted."
                ),
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[
                        contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT
                    ],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "add_derived_evidence_flags":
            failed_artifact = _failed_artifact(
                artifact_name=contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT,
                schema_or_contract_version=(
                    DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_SCHEMA_VERSION
                ),
                producer="fpl26_agent.features.evidence_flags",
                reason=(
                    "Derived evidence flag construction failed; no synthetic "
                    "evidence hints emitted."
                ),
                error=_exception_summary(exc),
            )
            producer_statuses[
                contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT
            ] = failed_artifact
            try:
                write_json_atomic(
                    artifact_paths[
                        contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT
                    ],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
    finally:
        close_results = _close_tools(vivado=vivado, rw_worker=rw_worker)
        tools["close_results"] = close_results
        cleanup = _apply_generated_dcp_cleanup(
            official_output=official_output,
            scratch_root=scratch_root,
            case_output_dir=case_output_dir,
            case_work_dir=case_work_dir,
            save_output_dcp=args.save_output_dcp,
        )

    elapsed_sec = round(time.perf_counter() - started, 6)
    record = {
        "schema_version": "feature_extraction_benchmark_case_v1",
        "status": status,
        "run_id": run_id,
        "case_index": case_index,
        "case_total": case_total,
        "case_name": case_name,
        "elapsed_sec": elapsed_sec,
        "input_dcp": str(dcp_path.resolve()),
        "input_checkpoint_identity": input_identity,
        "output_dir": str(case_output_dir),
        "work_dir": str(case_work_dir),
        "artifact_dir": str(artifacts_dir),
        "config": {
            "path": str(config.config_path),
            "benchmark_override_applied": config.benchmark_override_applied,
            "contest_clock": config.contest_clock,
        },
        "resource_plan": resource_plan.to_dict(),
        "tools": tools,
        "checkpoint": {
            "initialization": initialization,
            "reload": _reload_provenance_dict(reload_provenance),
            "identity_consistent": reload_provenance is not None,
        },
        "artifacts": {
            name: {
                "path": str(path),
                "exists": path.exists()
                or name == contracts.FINAL_FEATURE_EXTRACTION_ARTIFACT,
            }
            for name, path in artifact_paths.items()
        },
        "extra_artifacts": {
            name: {
                "path": str(path),
                "exists": path.exists(),
            }
            for name, path in extra_artifact_paths.items()
        },
        "producer_statuses": producer_statuses,
        "dcp_cleanup": cleanup.to_json_dict(),
        "save_output_dcp": bool(args.save_output_dcp),
    }
    if failure is not None:
        record["failure"] = failure
    if global_context_payload is not None:
        record["global_context"] = global_context_payload
    if candidate_snapshot is not None:
        record["candidate_path_group_snapshot"] = candidate_snapshot
    if rapidwright_mapping_report is not None:
        record["rapidwright_mapping_report"] = rapidwright_mapping_report
    if rapidwright_enrichment_report is not None:
        record["rapidwright_enrichment"] = rapidwright_enrichment_report
    if vivado_blocker_report is not None:
        record["vivado_blocker_report"] = vivado_blocker_report
    if branch_splitting_report is not None:
        record["branch_splitting_report"] = branch_splitting_report
    if cross_group_context_diagnostics is not None:
        record["cross_group_context_diagnostics"] = cross_group_context_diagnostics
    if derived_evidence_flags_diagnostics is not None:
        record["derived_evidence_flags_diagnostics"] = (
            derived_evidence_flags_diagnostics
        )
    if physopt_integration_smoke is not None:
        record["physopt_integration_smoke"] = physopt_integration_smoke
    write_json_atomic(artifact_paths[contracts.FINAL_FEATURE_EXTRACTION_ARTIFACT], record)
    return record


def _select_dcp_paths(args: argparse.Namespace) -> tuple[list[Path], list[Path]]:
    if args.dcp is not None:
        explicit = args.dcp.expanduser().resolve()
        if not explicit.is_file():
            raise FileNotFoundError(f"Input DCP not found: {explicit}")
        paths = [explicit]
        if args.filter and args.filter.lower() not in str(explicit).lower():
            paths = []
        if args.max_dcps is not None:
            paths = paths[: args.max_dcps]
        return paths, []
    return discover_dcps(
        args.benchmarks_root.expanduser().resolve(),
        args.filter,
        args.max_dcps,
        include_output_dcps=False,
    )


def _load_case_config(
    *,
    config_path: Path | None,
    benchmark_id: str,
    vivado_command_timeout_sec: int | None,
) -> AgentConfig:
    config = load_config(config_path, benchmark_id=benchmark_id)
    if vivado_command_timeout_sec is not None:
        if vivado_command_timeout_sec <= 0:
            raise ValueError("--vivado-command-timeout-sec must be positive")
        config = replace(
            config,
            vivado=replace(
                config.vivado,
                command_timeout_sec=vivado_command_timeout_sec,
            ),
        )
    return config


def _feature_evidence_config_from_args(
    args: argparse.Namespace,
    config: AgentConfig,
) -> FeatureEvidenceExtractionConfig:
    return FeatureEvidenceExtractionConfig(
        max_paths=args.max_paths,
        nworst=args.nworst,
        top_k_candidate_groups=args.top_k_candidate_groups,
        selector_validation_max_paths=args.selector_validation_max_paths,
        selector_validation_nworst=args.selector_validation_nworst,
        path_group_validation_max_paths=args.path_group_validation_max_paths,
        path_group_validation_nworst=args.path_group_validation_nworst,
        high_fanout_min=config.feature_extraction.high_fanout_min,
        branch_splitting=BranchSplittingConfig(
            parent_inspection_limit=args.top_k_candidate_groups,
        ),
        evidence_flags=EvidenceFlagConfig(
            net_delay_percent_min=(
                config.policy.routing_dominated_net_delay_fraction_min * 100.0
            ),
            detour_ratio_min=config.policy.detour_ratio_min,
            high_fanout_min=config.feature_extraction.high_fanout_min,
            hold_slack_min_ns=config.policy.strong_hold_margin_ns_min,
        ),
    )


def _update_producer_statuses_from_extraction(
    *,
    producer_statuses: dict[str, dict[str, Any]],
    candidate_snapshot: dict[str, Any],
    critical_path_export: VivadoCriticalPathExport,
    selector_validation_export: SelectorValidationExport,
    path_group_validation_export: VivadoPathGroupValidationExport,
    global_context_payload: dict[str, Any],
    rapidwright_mapping_report: dict[str, Any],
    rapidwright_enrichment_report: dict[str, Any],
    branch_splitting_report: dict[str, Any],
    cross_group_context_diagnostics: dict[str, Any],
    derived_evidence_flags_diagnostics: dict[str, Any],
    top_k: int,
) -> None:
    producer_statuses[contracts.VIVADO_CRITICAL_PATHS_ARTIFACT] = (
        _vivado_critical_paths_status(critical_path_export)
    )
    producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
        _candidate_path_group_snapshot_status(candidate_snapshot, top_k=top_k)
    )
    producer_statuses[contracts.SELECTOR_VALIDATION_ARTIFACT] = (
        _selector_validation_status(selector_validation_export)
    )
    producer_statuses[contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT] = (
        _vivado_path_group_validation_status(path_group_validation_export)
    )
    producer_statuses[contracts.GLOBAL_CONTEXT_ARTIFACT] = (
        _global_context_status(global_context_payload)
    )
    producer_statuses[contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT] = (
        _rapidwright_mapping_report_status(rapidwright_mapping_report)
    )
    producer_statuses[contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT] = (
        _rapidwright_enrichment_status(rapidwright_enrichment_report)
    )
    producer_statuses[contracts.BRANCH_SPLITTING_REPORT_ARTIFACT] = (
        _branch_splitting_status(branch_splitting_report)
    )
    producer_statuses[contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT] = (
        _cross_group_context_diagnostics_status(cross_group_context_diagnostics)
    )
    producer_statuses[contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT] = (
        _derived_evidence_flags_diagnostics_status(
            derived_evidence_flags_diagnostics
        )
    )


def _runtime_measurement_smoke_payload(measurement: Any) -> dict[str, Any]:
    metrics = measurement.metrics
    fast_gate = measurement.fast_gate
    feature_snapshot = measurement.feature_snapshot.to_dict()
    return {
        "schema_version": "runtime_measurement_smoke_v1",
        "producer": "tools.feature_extraction.feature_extraction_benchmark",
        "feature_extraction_producer": FEATURE_EVIDENCE_PRODUCER,
        "uses_production_extractor": True,
        "measurement": {
            "benchmark_id": measurement.benchmark_id,
            "contest_clock": measurement.contest_clock,
            "checkpoint_identity": measurement.checkpoint_identity.to_dict(),
            "metrics": {
                "clock_name": metrics.clock_name,
                "period_ns": metrics.period_ns,
                "wns_ns": metrics.wns_ns,
                "fmax_mhz": metrics.fmax_mhz,
                "path_group": metrics.path_group,
            },
            "fast_gate": {
                "ok": fast_gate.ok,
                "route_ok": fast_gate.route_ok,
                "hold_ok": fast_gate.hold_ok,
                "pulse_width_ok": fast_gate.pulse_width_ok,
            },
            "critical_path_count": len(measurement.critical_paths),
            "worker_features": dict(measurement.worker_features),
            "feature_snapshot": feature_snapshot,
        },
    }


def _exercise_physopt_integration_smoke(
    *,
    action_id: str,
    measurement: Any,
    vivado: VivadoSession,
    rw_worker: RwWorkerClient,
    manager: CheckpointManager,
    config: AgentConfig,
    extraction_config: FeatureEvidenceExtractionConfig,
    dcp_path: Path,
    artifacts_dir: Path,
    provenance_checkpoint: Any,
    physopt_artifact_path: Path,
    post_feature_artifact_path: Path,
    critical_path_count: int,
) -> dict[str, Any]:
    feature_snapshot = measurement.feature_snapshot.to_dict()
    candidate_snapshot = feature_snapshot.get("candidate_path_group_snapshot")
    if not isinstance(candidate_snapshot, dict):
        raise FeatureExtractionBenchmarkError(
            "Physopt smoke could not find candidate_path_group_snapshot"
        )
    target_id = candidate_snapshot.get("current_most_critical_group_id")
    groups = candidate_snapshot.get("candidate_path_groups")
    if not isinstance(target_id, str) or not target_id:
        raise FeatureExtractionBenchmarkError(
            "Physopt smoke could not find current_most_critical_group_id"
        )
    if not isinstance(groups, list) or not any(
        isinstance(group, dict) and group.get("candidate_group_id") == target_id
        for group in groups
    ):
        raise FeatureExtractionBenchmarkError(
            "Physopt smoke target group is not emitted in candidate_path_groups"
        )

    registry = build_default_action_registry()
    action = registry.get_action(action_id)
    action_params = {"target_path_group_ids": [target_id]}
    registry.validate_params(action_id, action_params)
    prepared = action.prepare(
        params=action_params,
        rationale="feature_extraction_benchmark_physopt_smoke",
        source="feature_extraction_benchmark",
    )
    iteration = 1
    candidate_path = manager.scratch_path(iteration).resolve()
    candidate_path.parent.mkdir(parents=True, exist_ok=True)
    action_artifact_dir = artifacts_dir / "physopt_integration"
    execution = action.execute(
        ActionExecutionRequest(
            context=SimpleNamespace(contest_clock=config.contest_clock),
            prepared=prepared,
            iteration_index=iteration,
            measurement_before=measurement,
            candidate_path=candidate_path,
            vivado_session=vivado,
            rw_worker=rw_worker,
            critical_paths=measurement.critical_paths,
            policy_thresholds=config.policy,
            source_checkpoint_identity=provenance_checkpoint,
            artifact_dir=action_artifact_dir,
        )
    )
    if execution.provenance is None:
        raise FeatureExtractionBenchmarkError(
            "Physopt smoke did not produce recipe provenance"
        )
    provenance_path = action_artifact_dir / "recipe_provenance.json"
    action_artifact_dir.mkdir(parents=True, exist_ok=True)
    validate_recipe_provenance(execution.provenance)
    write_json_atomic(provenance_path, execution.provenance.to_dict())
    scratch_written = bool(execution.candidate_path and execution.candidate_path.exists())
    if not execution.mutated:
        payload = {
            "schema_version": "physopt_integration_smoke_v1",
            "status": "failed",
            "action_id": action_id,
            "target_path_group_ids": [target_id],
            "execution": execution.to_json_dict(),
            "recipe_provenance_path": str(provenance_path),
            "scratch_candidate_dcp_written_before_promotion": scratch_written,
        }
        write_json_atomic(physopt_artifact_path, payload)
        raise FeatureExtractionBenchmarkError(
            f"Physopt smoke action did not mutate a scratch checkpoint: {execution.failure_reason}"
        )

    equivalence_mode = prepared.spec.equivalence_mode
    if not isinstance(equivalence_mode, EquivalenceMode):
        equivalence_mode = EquivalenceMode(str(equivalence_mode))
    gate_result = run_promotion_gate(
        request=PromotionGateRequest(
            candidate_id=str(execution.provenance.candidate_id),
            iteration=iteration,
            action_id=execution.action_id,
            action_params=execution.action_params,
            equivalence_mode=equivalence_mode,
            contest_clock=config.contest_clock,
            current_best_checkpoint=manager.official_output,
            current_best_metrics=measurement.metrics,
            scratch_checkpoint=execution.candidate_path or candidate_path,
            equivalence_artifact_dir=action_artifact_dir / "equivalence",
            fast_gate_evidence=execution.evidence.get("fast_gate_evidence"),
            certificate_path=provenance_path,
            previous_attempt_basis=execution.provenance.scope_data,
        ),
        vivado_session=vivado,
        checkpoint_manager=manager,
        rw_worker=rw_worker,
        official_fingerprint_cache=OfficialLogicalFingerprintCache(),
    )
    previous_attempt_record = gate_result.candidate_result.previous_attempt_record
    if previous_attempt_record is None:
        raise FeatureExtractionBenchmarkError(
            "Physopt smoke promotion result did not expose previous_attempt_record"
        )
    post_identity = fingerprint_checkpoint(manager.official_output)
    post_measurement = measure_current_best(
        vivado_session=vivado,
        rw_worker=rw_worker,
        checkpoint_identity=post_identity,
        benchmark_id=dcp_path.stem,
        contest_clock=config.contest_clock,
        feature_extraction=config.feature_extraction,
        thresholds=config.policy,
        critical_path_count=critical_path_count,
        vivado_congestion_report_path=(
            artifacts_dir / "post_physopt_vivado_congestion_report.txt"
        ),
        feature_evidence_config=extraction_config,
        previous_attempts=(previous_attempt_record,),
    )
    post_feature_snapshot = post_measurement.feature_snapshot.to_dict()
    post_previous_attempts = (
        post_feature_snapshot.get("global_context", {}).get("previous_attempts", [])
        if isinstance(post_feature_snapshot.get("global_context"), dict)
        else []
    )
    post_payload = {
        "schema_version": "post_physopt_feature_extraction_smoke_v1",
        "checkpoint_identity": post_measurement.checkpoint_identity.to_dict(),
        "feature_snapshot": post_feature_snapshot,
        "previous_attempts": post_previous_attempts,
    }
    write_json_atomic(post_feature_artifact_path, post_payload)
    scope_data = (
        execution.provenance.scope_data
        if isinstance(execution.provenance.scope_data, dict)
        else dict(execution.provenance.scope_data)
    )
    payload = {
        "schema_version": "physopt_integration_smoke_v1",
        "status": "succeeded",
        "action_id": action_id,
        "selected_current_most_critical_group_id": target_id,
        "target_path_group_ids": [target_id],
        "prepared_action": prepared.to_json_dict(),
        "execution": execution.to_json_dict(),
        "recipe_provenance_path": str(provenance_path),
        "scratch_candidate_dcp_path": (
            None if execution.candidate_path is None else str(execution.candidate_path)
        ),
        "scratch_candidate_dcp_written_before_promotion": scratch_written,
        "promotion_result": gate_result.candidate_result.to_dict(),
        "equivalence_result": (
            None
            if gate_result.equivalence_result is None
            else gate_result.equivalence_result.to_dict()
        ),
        "previous_attempt_record": previous_attempt_record,
        "post_feature_extraction_artifact": str(post_feature_artifact_path),
        "next_snapshot_previous_attempts": post_previous_attempts,
        "physopt_command": scope_data.get("physopt_command"),
        "group_path_commands": scope_data.get("group_path_commands"),
        "report_artifacts": _physopt_report_artifact_status(scope_data.get("reports")),
    }
    write_json_atomic(physopt_artifact_path, payload)
    return payload


def _physopt_report_artifact_status(reports: object) -> dict[str, Any]:
    if not isinstance(reports, dict):
        return {"status": "missing", "reports": {}}
    flat_paths: dict[str, str] = {}
    for key in ("global_timing_before", "global_timing_after", "report_phys_opt"):
        value = reports.get(key)
        if isinstance(value, str):
            flat_paths[key] = value
    local = reports.get("local_timing")
    if isinstance(local, dict):
        for group_id, by_label in local.items():
            if not isinstance(group_id, str) or not isinstance(by_label, dict):
                continue
            for label, path in by_label.items():
                if isinstance(label, str) and isinstance(path, str):
                    flat_paths[f"local_timing.{group_id}.{label}"] = path
    return {
        "status": "present",
        "reports": {
            key: {
                "path": path,
                "exists": Path(path).exists(),
            }
            for key, path in sorted(flat_paths.items())
        },
    }


def _write_initial_artifacts(
    artifact_paths: dict[str, Path],
    producer_statuses: dict[str, dict[str, Any]],
) -> None:
    write_json_atomic(
        artifact_paths[contracts.SCHEMA_CONTRACTS_ARTIFACT],
        _schema_contracts_payload(),
    )
    for artifact_name, status_payload in producer_statuses.items():
        write_json_atomic(artifact_paths[artifact_name], status_payload)


def _schema_contracts_payload() -> dict[str, Any]:
    return {
        "schema_version": "feature_extraction_schema_contracts_v1",
        "producer": "tools.feature_extraction.feature_extraction_benchmark",
        "contracts": contracts.schema_contracts_summary(),
        "schema_files": _schema_file_info(),
    }


def _schema_file_info() -> dict[str, dict[str, Any]]:
    schema_names = {
        "candidate_path_selector": "candidate_path_selector.schema.json",
        "candidate_path_group_snapshot": "candidate_path_group_snapshot.schema.json",
        "global_context": "global_context.schema.json",
        "previous_attempt_record": "previous_attempt_record.schema.json",
    }
    result: dict[str, dict[str, Any]] = {}
    for contract_name, filename in schema_names.items():
        path = REPO_ROOT / "schemas" / filename
        if not path.is_file():
            raise FileNotFoundError(f"Prompt 0 schema file is missing: {path}")
        result[contract_name] = {
            "path": str(path),
            "sha256": _file_sha256(path),
            "byte_count": path.stat().st_size,
        }
    return result


def _verify_prompt0_contracts() -> None:
    required_artifacts = {
        contracts.SCHEMA_CONTRACTS_ARTIFACT,
        contracts.VIVADO_CRITICAL_PATHS_ARTIFACT,
        contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
        contracts.SELECTOR_VALIDATION_ARTIFACT,
        contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT,
        contracts.GLOBAL_CONTEXT_ARTIFACT,
        contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT,
        contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT,
        contracts.BRANCH_SPLITTING_REPORT_ARTIFACT,
        contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
        contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT,
        contracts.FINAL_FEATURE_EXTRACTION_ARTIFACT,
    }
    if set(contracts.FEATURE_EXTRACTION_ARTIFACT_FILENAMES) != required_artifacts:
        raise FeatureExtractionBenchmarkError(
            "Prompt 0 artifact filename constants are incomplete or inconsistent"
        )
    _schema_file_info()


def _producer_statuses() -> dict[str, dict[str, Any]]:
    return {
        contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT: _pending_artifact(
            artifact_name=contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT,
            schema_or_contract_version=VIVADO_PATH_GROUP_VALIDATION_SCHEMA,
            producer="fpl26_agent.features.vivado_path_groups",
            reason="Vivado generated path-group validation has not run yet for this case.",
        ),
        contracts.GLOBAL_CONTEXT_ARTIFACT: _pending_artifact(
            artifact_name=contracts.GLOBAL_CONTEXT_ARTIFACT,
            schema_or_contract_version=contracts.GLOBAL_CONTEXT_SCHEMA_VERSION,
            producer="fpl26_agent.features.global_context",
            reason="Minimal global context extraction has not run yet for this case.",
        ),
        contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT: _pending_artifact(
            artifact_name=contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT,
            schema_or_contract_version=RAPIDWRIGHT_MAPPING_REPORT_SCHEMA,
            producer="RapidWright CandidateGroupFeatureService mapping",
            reason="RapidWright name/object mapping has not run yet for this case.",
        ),
        contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT: _pending_artifact(
            artifact_name=contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT,
            schema_or_contract_version=RAPIDWRIGHT_ENRICHMENT_SCHEMA,
            producer="RapidWright CandidateGroupFeatureService enrichment",
            reason=(
                "RapidWright placement geometry, route branch, and fanout enrichment "
                "has not run yet for this case."
            ),
        ),
        contracts.BRANCH_SPLITTING_REPORT_ARTIFACT: _pending_artifact(
            artifact_name=contracts.BRANCH_SPLITTING_REPORT_ARTIFACT,
            schema_or_contract_version=BRANCH_SPLITTING_REPORT_SCHEMA_VERSION,
            producer="fpl26_agent.features.candidate_groups.branch_splitting",
            reason="Branch splitting has not run yet for this case.",
        ),
        contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT: _pending_artifact(
            artifact_name=contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
            schema_or_contract_version=CROSS_GROUP_CONTEXT_DIAGNOSTICS_SCHEMA_VERSION,
            producer="fpl26_agent.features.cross_group",
            reason="Cross-group context diagnostics have not run yet for this case.",
        ),
        contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT: _pending_artifact(
            artifact_name=contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT,
            schema_or_contract_version=(
                DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_SCHEMA_VERSION
            ),
            producer="fpl26_agent.features.evidence_flags",
            reason="Derived evidence flag diagnostics have not run yet for this case.",
        ),
    }


def _candidate_path_group_snapshot_status(
    snapshot: dict[str, Any],
    *,
    top_k: int,
) -> dict[str, Any]:
    candidate_path_groups = snapshot.get("candidate_path_groups", [])
    group_count = (
        len(candidate_path_groups)
        if isinstance(candidate_path_groups, list)
        else 0
    )
    first_timing_source = None
    validated_group_count = 0
    generated_group_path_tcl_count = 0
    geometry_group_count = 0
    route_branch_group_count = 0
    route_branch_count = 0
    fanout_group_count = 0
    blocker_group_count = 0
    overlap_group_count = 0
    pressure_overlap_group_count = 0
    through_branch_split_group_count = 0
    hot_net_count = 0
    derived_evidence_flags_group_count = 0
    derived_evidence_flag_true_counts = {
        flag_name: 0 for flag_name in EVIDENCE_FLAG_NAMES
    }
    cross_group_relationship_count = 0
    cross_group_reference_group_id = None
    cross_group_definition = None
    cross_group_context = snapshot.get("cross_group_context")
    if isinstance(cross_group_context, dict):
        cross_group_reference_group_id = cross_group_context.get("reference_group_id")
        cross_group_definition = cross_group_context.get("definition")
        relationships = cross_group_context.get("relationships")
        if isinstance(relationships, list):
            cross_group_relationship_count = len(relationships)
    if isinstance(candidate_path_groups, list):
        for group in candidate_path_groups:
            if not isinstance(group, dict):
                continue
            timing = group.get("timing")
            if isinstance(timing, dict):
                first_timing_source = first_timing_source or timing.get("source")
                if timing.get("source") == "Vivado get_timing_paths":
                    validated_group_count += 1
            selector = group.get("selector")
            if isinstance(selector, dict) and selector.get("generated_group_path_tcl"):
                generated_group_path_tcl_count += 1
            if (
                isinstance(selector, dict)
                and selector.get("group_kind") == "through_branch_split"
            ):
                through_branch_split_group_count += 1
            geometry = group.get("geometry")
            if isinstance(geometry, dict) and geometry.get("source") == (
                RAPIDWRIGHT_MAPPING_REPORT_SOURCE
            ):
                geometry_group_count += 1
            route_branches = group.get("route_branches")
            if isinstance(route_branches, list):
                route_branch_group_count += 1
                route_branch_count += len(route_branches)
            fanout = group.get("fanout")
            if isinstance(fanout, dict) and fanout.get("source") == (
                "RapidWright netlist/connectivity"
            ):
                fanout_group_count += 1
                value = fanout.get("hot_net_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    hot_net_count += value
            blockers = group.get("blockers")
            if isinstance(blockers, dict) and blockers.get("source") == (
                "Vivado properties + RapidWright object metadata"
            ):
                blocker_group_count += 1
            overlap = group.get("congestion_and_pressure_overlap")
            if isinstance(overlap, dict):
                vivado_overlap = overlap.get("vivado")
                pressure_overlap = overlap.get("rapidwright_pressure")
                if isinstance(vivado_overlap, dict) and isinstance(pressure_overlap, dict):
                    overlap_group_count += 1
                    regions = pressure_overlap.get("regions")
                    if isinstance(regions, list) and regions:
                        pressure_overlap_group_count += 1
            flags = group.get("derived_evidence_flags")
            if isinstance(flags, dict):
                if all(
                    isinstance(flags.get(flag_name), bool)
                    for flag_name in EVIDENCE_FLAG_NAMES
                ):
                    derived_evidence_flags_group_count += 1
                for flag_name in EVIDENCE_FLAG_NAMES:
                    if flags.get(flag_name) is True:
                        derived_evidence_flag_true_counts[flag_name] += 1
    return {
        "artifact_name": contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
        "schema_or_contract_version": (
            contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
        ),
        "producer": "fpl26_agent.features.candidate_groups",
        "status": "ok",
        "source": first_timing_source or "Vivado critical path export",
        "top_k": top_k,
        "emitted_group_count": group_count,
        "validated_group_count": validated_group_count,
        "generated_group_path_tcl_count": generated_group_path_tcl_count,
        "through_branch_split_group_count": through_branch_split_group_count,
        "geometry_group_count": geometry_group_count,
        "route_branch_group_count": route_branch_group_count,
        "route_branch_count": route_branch_count,
        "fanout_group_count": fanout_group_count,
        "hot_net_count": hot_net_count,
        "blocker_group_count": blocker_group_count,
        "congestion_pressure_overlap_group_count": overlap_group_count,
        "rapidwright_pressure_overlap_group_count": pressure_overlap_group_count,
        "derived_evidence_flags_group_count": derived_evidence_flags_group_count,
        "derived_evidence_flag_true_counts": derived_evidence_flag_true_counts,
        "current_most_critical_group_id": snapshot.get(
            "current_most_critical_group_id"
        ),
        "cross_group_reference_group_id": cross_group_reference_group_id,
        "cross_group_definition": cross_group_definition,
        "cross_group_relationship_count": cross_group_relationship_count,
    }


def _vivado_path_group_validation_status(
    path_group_validation_export: VivadoPathGroupValidationExport,
) -> dict[str, Any]:
    results = path_group_validation_export.results
    failed_groups = [
        result.candidate_group_id for result in results if result.status != "ok"
    ]
    cleanup_failures = [
        result.candidate_group_id for result in results if not result.cleanup_succeeded
    ]
    report_failures = [
        result.candidate_group_id
        for result in results
        if not result.report_timing_group_succeeded
    ]
    timing_startpoint_fallbacks = [
        result.candidate_group_id
        for result in results
        if result.used_timing_startpoint_fallback
    ]
    return {
        "artifact_name": contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT,
        "schema_or_contract_version": VIVADO_PATH_GROUP_VALIDATION_SCHEMA,
        "producer": "fpl26_agent.features.vivado_path_groups",
        "status": (
            "ok"
            if not failed_groups and not cleanup_failures and not report_failures
            else "diagnostic"
        ),
        "source": "Vivado group_path + report_timing -group",
        "target_clock": path_group_validation_export.target_clock,
        "report_timing_query": {
            "max_paths_requested": path_group_validation_export.max_paths_requested,
            "nworst_requested": path_group_validation_export.nworst_requested,
        },
        "cleanup_strategy": "group_path_default",
        "validated_group_count": len(results),
        "created_group_count": sum(1 for result in results if result.created),
        "report_timing_success_count": sum(
            1 for result in results if result.report_timing_group_succeeded
        ),
        "timing_startpoint_fallback_count": len(timing_startpoint_fallbacks),
        "timing_startpoint_fallback_candidate_group_ids": timing_startpoint_fallbacks,
        "cleanup_success_count": sum(
            1 for result in results if result.cleanup_succeeded
        ),
        "failed_candidate_group_ids": failed_groups,
        "report_timing_failed_candidate_group_ids": report_failures,
        "cleanup_failed_candidate_group_ids": cleanup_failures,
    }


def _branch_splitting_status(report: dict[str, Any]) -> dict[str, Any]:
    parents = report.get("parents_inspected", [])
    if not isinstance(parents, list):
        parents = []
    accepted_count = report.get("accepted_child_count", 0)
    replacement_count = report.get("replacement_count", 0)
    proposed_count = report.get("proposed_child_count", 0)
    attempted_count = sum(
        1 for parent in parents if isinstance(parent, dict) and parent.get("split_attempted")
    )
    return {
        "artifact_name": contracts.BRANCH_SPLITTING_REPORT_ARTIFACT,
        "schema_or_contract_version": BRANCH_SPLITTING_REPORT_SCHEMA_VERSION,
        "producer": "fpl26_agent.features.candidate_groups.branch_splitting",
        "status": "ok",
        "source": "candidate group validation + RapidWright branch evidence",
        "target_clock": report.get("target_clock"),
        "parents_inspected_count": len(parents),
        "split_attempted_count": attempted_count,
        "proposed_child_count": proposed_count,
        "accepted_child_count": accepted_count,
        "replacement_count": replacement_count,
        "final_emitted_group_ids": report.get("final_emitted_group_ids", []),
    }


def _cross_group_context_diagnostics_status(report: dict[str, Any]) -> dict[str, Any]:
    groups = report.get("groups", [])
    relationships = report.get("relationships", [])
    if not isinstance(groups, list):
        groups = []
    if not isinstance(relationships, list):
        relationships = []
    route_pip_key_total = 0
    route_tile_key_total = 0
    for group in groups:
        if not isinstance(group, dict):
            continue
        pip_count = group.get("route_pip_key_count")
        if isinstance(pip_count, int) and not isinstance(pip_count, bool):
            route_pip_key_total += pip_count
        tile_count = group.get("route_tile_key_count")
        if isinstance(tile_count, int) and not isinstance(tile_count, bool):
            route_tile_key_total += tile_count
    return {
        "artifact_name": contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
        "schema_or_contract_version": CROSS_GROUP_CONTEXT_DIAGNOSTICS_SCHEMA_VERSION,
        "producer": "fpl26_agent.features.cross_group",
        "status": "ok",
        "source": "candidate snapshot + RapidWright private route keys",
        "reference_group_id": report.get("reference_group_id"),
        "group_count": len(groups),
        "relationship_count": len(relationships),
        "route_pip_key_total": route_pip_key_total,
        "route_tile_key_total": route_tile_key_total,
    }


def _derived_evidence_flags_diagnostics_status(report: dict[str, Any]) -> dict[str, Any]:
    groups = report.get("candidate_groups", [])
    if not isinstance(groups, list):
        groups = []
    computed_count = 0
    source_unavailable_count = 0
    not_computed_count = 0
    true_counts = {flag_name: 0 for flag_name in EVIDENCE_FLAG_NAMES}
    for group in groups:
        if not isinstance(group, dict):
            continue
        flags = group.get("flags")
        if not isinstance(flags, dict):
            continue
        for flag_name in EVIDENCE_FLAG_NAMES:
            diagnostic = flags.get(flag_name)
            if not isinstance(diagnostic, dict):
                continue
            if diagnostic.get("value") is True:
                true_counts[flag_name] += 1
            status = diagnostic.get("status")
            if status == "computed":
                computed_count += 1
            elif status == "source_unavailable":
                source_unavailable_count += 1
            elif status == "not_computed":
                not_computed_count += 1
    return {
        "artifact_name": contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT,
        "schema_or_contract_version": (
            DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_SCHEMA_VERSION
        ),
        "producer": "fpl26_agent.features.evidence_flags",
        "status": "ok",
        "source": "candidate snapshot + global context raw evidence",
        "candidate_group_count": len(groups),
        "flag_count": len(groups) * len(EVIDENCE_FLAG_NAMES),
        "computed_flag_count": computed_count,
        "source_unavailable_flag_count": source_unavailable_count,
        "not_computed_flag_count": not_computed_count,
        "true_counts": true_counts,
    }


def _selector_validation_status(
    selector_validation_export: SelectorValidationExport,
) -> dict[str, Any]:
    results = selector_validation_export.results
    failed_results = [
        result.candidate_group_id
        for result in results
        if result.status != "ok"
    ]
    truncated_results = [
        result.candidate_group_id
        for result in results
        if result.validation.get("truncated_by_cap") is True
    ]
    return {
        "artifact_name": contracts.SELECTOR_VALIDATION_ARTIFACT,
        "schema_or_contract_version": VIVADO_SELECTOR_VALIDATION_SCHEMA,
        "producer": "fpl26_agent.features.vivado_timing.selector_validation",
        "status": "ok" if not failed_results else "diagnostic",
        "source": "Vivado get_timing_paths",
        "target_clock": selector_validation_export.target_clock,
        "setup_query": {
            "max_paths_requested": selector_validation_export.max_paths_requested,
            "nworst_requested": selector_validation_export.nworst_requested,
        },
        "queried_selector_count": len(results),
        "failed_selector_count": len(failed_results),
        "failed_candidate_group_ids": failed_results,
        "truncated_by_cap_count": len(truncated_results),
        "truncated_candidate_group_ids": truncated_results,
    }


def _vivado_critical_paths_status(
    critical_path_export: VivadoCriticalPathExport,
) -> dict[str, Any]:
    worst_slack_ns = (
        critical_path_export.paths[0].slack_ns if critical_path_export.paths else None
    )
    return {
        "artifact_name": contracts.VIVADO_CRITICAL_PATHS_ARTIFACT,
        "schema_or_contract_version": VIVADO_CRITICAL_PATH_EXPORT_SCHEMA,
        "producer": "fpl26_agent.features.vivado_timing",
        "status": "ok",
        "source": "Vivado get_timing_paths",
        "target_clock": critical_path_export.target_clock,
        "query": {
            "mode": critical_path_export.query_mode,
            "setup": critical_path_export.setup,
            "max_paths_requested": critical_path_export.max_paths_requested,
            "nworst_requested": critical_path_export.nworst_requested,
        },
        "path_count": len(critical_path_export.paths),
        "worst_slack_ns": worst_slack_ns,
    }


def _global_context_status(global_context: dict[str, Any]) -> dict[str, Any]:
    analysis_scope = global_context.get("analysis_scope", {})
    baseline_timing = global_context.get("baseline_timing", {})
    physical_pressure = global_context.get("physical_pressure", {})
    utilization = (
        physical_pressure.get("utilization", {})
        if isinstance(physical_pressure, dict)
        else {}
    )
    unavailable_utilization_fields = [
        field
        for field in (
            "lut_percent",
            "ff_percent",
            "bram_percent",
            "dsp_percent",
            "uram_percent",
        )
        if isinstance(utilization, dict) and isinstance(utilization.get(field), dict)
    ]
    setup = baseline_timing.get("setup", {}) if isinstance(baseline_timing, dict) else {}
    hold = baseline_timing.get("hold", {}) if isinstance(baseline_timing, dict) else {}
    vivado_congestion = global_context.get("vivado_congestion_summary", {})
    rapidwright_pressure = global_context.get("rapidwright_routing_pressure_summary", {})
    pressure_regions = (
        rapidwright_pressure.get("top_pressure_regions", [])
        if isinstance(rapidwright_pressure, dict)
        else []
    )
    return {
        "artifact_name": contracts.GLOBAL_CONTEXT_ARTIFACT,
        "schema_or_contract_version": contracts.GLOBAL_CONTEXT_SCHEMA_VERSION,
        "producer": "fpl26_agent.features.global_context",
        "status": "ok",
        "source": baseline_timing.get("source")
        if isinstance(baseline_timing, dict)
        else None,
        "target_clock": analysis_scope.get("target_clock")
        if isinstance(analysis_scope, dict)
        else None,
        "checkpoint_id": analysis_scope.get("checkpoint_id")
        if isinstance(analysis_scope, dict)
        else None,
        "setup_wns_ns": setup.get("wns_ns") if isinstance(setup, dict) else None,
        "hold_whs_ns": hold.get("whs_ns") if isinstance(hold, dict) else None,
        "clock_period_ns": baseline_timing.get("clock_period_ns")
        if isinstance(baseline_timing, dict)
        else None,
        "unavailable_utilization_fields": unavailable_utilization_fields,
        "vivado_congestion_collected": (
            vivado_congestion.get("collected")
            if isinstance(vivado_congestion, dict)
            else None
        ),
        "vivado_congestion_area_count": (
            vivado_congestion.get("num_reported_congestion_areas")
            if isinstance(vivado_congestion, dict)
            else None
        ),
        "rapidwright_route_pressure_computed": (
            rapidwright_pressure.get("computed")
            if isinstance(rapidwright_pressure, dict)
            else None
        ),
        "rapidwright_pressure_region_count": (
            len(pressure_regions) if isinstance(pressure_regions, list) else None
        ),
        "previous_attempt_count": len(global_context.get("previous_attempts", [])),
    }


def _rapidwright_mapping_report_status(report: dict[str, Any]) -> dict[str, Any]:
    candidate_groups = report.get("candidate_groups", [])
    group_count = len(candidate_groups) if isinstance(candidate_groups, list) else 0
    summary = report.get("summary", {})
    resolved_totals = {
        "pins": 0,
        "cells": 0,
        "nets": 0,
        "sites": 0,
        "tiles": 0,
        "routed_nets": 0,
        "pips": 0,
    }
    if isinstance(candidate_groups, list):
        for group in candidate_groups:
            if not isinstance(group, dict):
                continue
            resolved = group.get("resolved", {})
            if not isinstance(resolved, dict):
                continue
            for field_name in resolved_totals:
                value = resolved.get(field_name)
                if isinstance(value, int) and not isinstance(value, bool):
                    resolved_totals[field_name] += value
    return {
        "artifact_name": contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT,
        "schema_or_contract_version": RAPIDWRIGHT_MAPPING_REPORT_SCHEMA,
        "producer": "RapidWright CandidateGroupFeatureService mapping",
        "status": "ok",
        "source": report.get("source", RAPIDWRIGHT_MAPPING_REPORT_SOURCE),
        "target_clock": report.get("target_clock"),
        "candidate_group_count": group_count,
        "groups_with_unresolved_objects": (
            summary.get("groups_with_unresolved_objects")
            if isinstance(summary, dict)
            else None
        ),
        "total_unresolved_pins": (
            summary.get("total_unresolved_pins") if isinstance(summary, dict) else None
        ),
        "total_unresolved_cells": (
            summary.get("total_unresolved_cells") if isinstance(summary, dict) else None
        ),
        "total_unresolved_nets": (
            summary.get("total_unresolved_nets") if isinstance(summary, dict) else None
        ),
        "resolved_totals": resolved_totals,
    }


def _rapidwright_enrichment_status(report: dict[str, Any]) -> dict[str, Any]:
    candidate_groups = report.get("candidate_groups", [])
    group_count = len(candidate_groups) if isinstance(candidate_groups, list) else 0
    geometry_group_count = 0
    complete_endpoint_geometry_count = 0
    unavailable_geometry_fields = 0
    route_branch_group_count = 0
    route_branch_count = 0
    route_branch_diagnostic_count = 0
    fanout_group_count = 0
    hot_net_count = 0
    fanout_diagnostic_count = 0
    blocker_group_count = 0
    blocker_diagnostic_count = 0
    overlap_group_count = 0
    pressure_overlap_region_count = 0
    vivado_overlap_area_count = 0
    if isinstance(candidate_groups, list):
        for group in candidate_groups:
            if not isinstance(group, dict):
                continue
            geometry = group.get("geometry")
            if isinstance(geometry, dict):
                if geometry.get("source") == RAPIDWRIGHT_MAPPING_REPORT_SOURCE:
                    geometry_group_count += 1
                if (
                    isinstance(geometry.get("launch_data_pin_xy"), list)
                    and isinstance(geometry.get("capture_data_pin_centroid_xy"), list)
                ):
                    complete_endpoint_geometry_count += 1
                for value in geometry.values():
                    if isinstance(value, dict) and value.get("available") is False:
                        unavailable_geometry_fields += 1
            route_branches = group.get("route_branches")
            if isinstance(route_branches, list):
                route_branch_group_count += 1
                route_branch_count += len(route_branches)
            route_diagnostics = group.get("route_branch_diagnostics")
            if isinstance(route_diagnostics, list):
                route_branch_diagnostic_count += len(route_diagnostics)
            fanout = group.get("fanout")
            if isinstance(fanout, dict) and fanout.get("source") == (
                "RapidWright netlist/connectivity"
            ):
                fanout_group_count += 1
                value = fanout.get("hot_net_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    hot_net_count += value
            fanout_diagnostics = group.get("fanout_diagnostics")
            if isinstance(fanout_diagnostics, list):
                fanout_diagnostic_count += len(fanout_diagnostics)
            blockers = group.get("blockers")
            if isinstance(blockers, dict) and blockers.get("source") == (
                "Vivado properties + RapidWright object metadata"
            ):
                blocker_group_count += 1
            blocker_diagnostics = group.get("blocker_diagnostics")
            if isinstance(blocker_diagnostics, list):
                blocker_diagnostic_count += len(blocker_diagnostics)
            overlap = group.get("congestion_and_pressure_overlap")
            if isinstance(overlap, dict):
                vivado_overlap = overlap.get("vivado")
                pressure_overlap = overlap.get("rapidwright_pressure")
                if isinstance(vivado_overlap, dict) and isinstance(pressure_overlap, dict):
                    overlap_group_count += 1
                    vivado_areas = vivado_overlap.get("areas")
                    if isinstance(vivado_areas, list):
                        vivado_overlap_area_count += len(vivado_areas)
                    pressure_regions = pressure_overlap.get("regions")
                    if isinstance(pressure_regions, list):
                        pressure_overlap_region_count += len(pressure_regions)
    summary = report.get("summary", {})
    route_pressure_summary = report.get("rapidwright_routing_pressure_summary", {})
    pressure_regions = (
        route_pressure_summary.get("top_pressure_regions", [])
        if isinstance(route_pressure_summary, dict)
        else []
    )
    return {
        "artifact_name": contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT,
        "schema_or_contract_version": RAPIDWRIGHT_ENRICHMENT_SCHEMA,
        "producer": "RapidWright CandidateGroupFeatureService enrichment",
        "status": "ok",
        "source": report.get("source", RAPIDWRIGHT_MAPPING_REPORT_SOURCE),
        "target_clock": report.get("target_clock"),
        "candidate_group_count": group_count,
        "geometry_group_count": geometry_group_count,
        "complete_endpoint_geometry_count": complete_endpoint_geometry_count,
        "unavailable_geometry_field_count": unavailable_geometry_fields,
        "route_branch_group_count": route_branch_group_count,
        "route_branch_count": route_branch_count,
        "route_branch_diagnostic_count": route_branch_diagnostic_count,
        "fanout_group_count": fanout_group_count,
        "hot_net_count": hot_net_count,
        "fanout_diagnostic_count": fanout_diagnostic_count,
        "blocker_group_count": blocker_group_count,
        "blocker_diagnostic_count": blocker_diagnostic_count,
        "congestion_pressure_overlap_group_count": overlap_group_count,
        "vivado_overlap_area_count": vivado_overlap_area_count,
        "rapidwright_pressure_overlap_region_count": pressure_overlap_region_count,
        "rapidwright_route_pressure_computed": (
            route_pressure_summary.get("computed")
            if isinstance(route_pressure_summary, dict)
            else None
        ),
        "rapidwright_pressure_region_count": (
            len(pressure_regions) if isinstance(pressure_regions, list) else None
        ),
        "groups_with_geometry_diagnostics": (
            summary.get("groups_with_geometry_diagnostics")
            if isinstance(summary, dict)
            else None
        ),
        "groups_with_route_branches": (
            summary.get("groups_with_route_branches")
            if isinstance(summary, dict)
            else None
        ),
        "total_route_branch_candidates": (
            summary.get("total_route_branch_candidates")
            if isinstance(summary, dict)
            else None
        ),
        "groups_with_hot_fanout_nets": (
            summary.get("groups_with_hot_fanout_nets")
            if isinstance(summary, dict)
            else None
        ),
        "total_hot_fanout_nets": (
            summary.get("total_hot_fanout_nets")
            if isinstance(summary, dict)
            else None
        ),
    }


def _failed_artifact(
    *,
    artifact_name: str,
    schema_or_contract_version: str,
    producer: str,
    reason: str,
    error: str,
) -> dict[str, Any]:
    return {
        "artifact_name": artifact_name,
        "schema_or_contract_version": schema_or_contract_version,
        "producer": producer,
        "status": "failed",
        "reason": reason,
        "error": error,
    }


def _pending_artifact(
    *,
    artifact_name: str,
    schema_or_contract_version: str,
    producer: str,
    reason: str,
) -> dict[str, Any]:
    return {
        "artifact_name": artifact_name,
        "schema_or_contract_version": schema_or_contract_version,
        "producer": producer,
        "status": "pending",
        "reason": reason,
    }


def _verify_identity_consistency(reload_provenance: EngineReloadProvenance) -> None:
    expected = reload_provenance.checkpoint
    if reload_provenance.vivado_checkpoint != expected:
        raise FeatureExtractionBenchmarkError(
            "Vivado checkpoint identity mismatch after reload"
        )
    if reload_provenance.rw_checkpoint != expected:
        raise FeatureExtractionBenchmarkError(
            "RapidWright checkpoint identity mismatch after reload"
        )


def _reload_provenance_dict(
    reload_provenance: EngineReloadProvenance | None,
) -> dict[str, Any] | None:
    if reload_provenance is None:
        return None
    return {
        "action": reload_provenance.action,
        "checkpoint": reload_provenance.checkpoint.to_dict(),
        "vivado_checkpoint": reload_provenance.vivado_checkpoint.to_dict(),
        "rapidwright_checkpoint": reload_provenance.rw_checkpoint.to_dict(),
    }


def _checkpoint_id(input_identity: dict[str, Any]) -> str:
    sha256 = input_identity.get("sha256")
    if isinstance(sha256, str) and sha256:
        return f"iter_00_start_{sha256[:16]}"
    return "iter_00_start"


def _candidate_group_ids(snapshot: dict[str, Any]) -> list[str]:
    groups = snapshot.get("candidate_path_groups", [])
    if not isinstance(groups, list):
        return []
    result: list[str] = []
    for group in groups:
        if not isinstance(group, dict):
            continue
        candidate_group_id = group.get("candidate_group_id")
        if isinstance(candidate_group_id, str):
            result.append(candidate_group_id)
    return result


def _close_tools(
    *,
    vivado: VivadoSession | None,
    rw_worker: RwWorkerClient | None,
) -> dict[str, dict[str, str]]:
    results: dict[str, dict[str, str]] = {}
    if rw_worker is not None:
        try:
            rw_worker.close()
            results["rapidwright"] = {"status": "closed"}
        except Exception as exc:
            results["rapidwright"] = {
                "status": "close_failed",
                "error": _exception_summary(exc),
            }
    if vivado is not None:
        try:
            vivado.close()
            results["vivado"] = {"status": "closed"}
        except Exception as exc:
            results["vivado"] = {
                "status": "close_failed",
                "error": _exception_summary(exc),
            }
    return results


def _apply_generated_dcp_cleanup(
    *,
    official_output: Path,
    scratch_root: Path,
    case_output_dir: Path,
    case_work_dir: Path,
    save_output_dcp: bool,
) -> DcpCleanupResult:
    removed: list[Path] = []
    retained: list[Path] = []
    errors: list[dict[str, str]] = []
    allowed_roots = (case_output_dir, case_work_dir)
    if save_output_dcp:
        retained.extend(existing_checkpoint_bundle_paths(official_output))
    else:
        removed.extend(
            discard_checkpoint_bundle_safely(
                official_output,
                label="official_output",
                allowed_roots=allowed_roots,
                errors=errors,
            )
        )
    removed.extend(
        discard_directory_safely(
            scratch_root,
            label="scratch_root",
            allowed_roots=(case_work_dir,),
            errors=errors,
        )
    )
    return DcpCleanupResult(
        removed_paths=tuple(sorted(set(removed))),
        retained_paths=tuple(sorted(set(retained))),
        errors=tuple(errors),
    )


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _exception_summary(exc: BaseException) -> str:
    return f"{exc.__class__.__name__}: {exc}"


def _print_case_record(record: dict[str, Any]) -> None:
    print(f"Case {record['case_index']}/{record['case_total']}: {record['case_name']}")
    print(f"Status: {record['status']}")
    print(f"Elapsed: {record['elapsed_sec']:.3f}s")
    print(f"Artifacts: {record['artifact_dir']}")
    cleanup = record["dcp_cleanup"]
    print(
        "DCP cleanup: "
        f"removed={len(cleanup['removed_paths'])}, "
        f"retained={len(cleanup['retained_paths'])}, "
        f"errors={len(cleanup['errors'])}"
    )
    if "failure" in record:
        print(f"Failure: {record['failure']['operation']}: {record['failure']['error']}")


if __name__ == "__main__":
    raise SystemExit(main())
