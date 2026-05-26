from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
import math
from pathlib import Path
from typing import Any

from fpl26_agent.config import FeatureExtractionConfig, PolicyThresholds
from fpl26_agent.feature_extraction_limits import validate_feature_extraction_limit
from fpl26_agent.features.extraction import (
    FEATURE_EVIDENCE_PRODUCER,
    EvidenceFeatureSnapshot,
    FeatureEvidenceExtractionConfig,
    FeatureEvidenceExtractionResult,
    extract_feature_evidence,
)
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.contest_clock import ContestCriticalPath
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import CheckpointIdentity
from fpl26_agent.utils.timing_math import contest_fmax_mhz


@dataclass(frozen=True)
class CurrentMeasurement:
    checkpoint_identity: CheckpointIdentity
    benchmark_id: str
    contest_clock: str
    metrics: ContestClockMetrics
    critical_paths: tuple[object, ...]
    fast_gate: FastGateResult
    feature_snapshot: EvidenceFeatureSnapshot
    worker_features: Mapping[str, Any]
    feature_extraction_result: FeatureEvidenceExtractionResult | None = None


def measure_current_best(
    *,
    vivado_session: Any,
    rw_worker: Any,
    checkpoint_identity: CheckpointIdentity,
    benchmark_id: str,
    contest_clock: str,
    feature_extraction: FeatureExtractionConfig,
    thresholds: PolicyThresholds,
    critical_path_count: int | None = None,
    vivado_congestion_report_path: Path | None = None,
    feature_evidence_config: FeatureEvidenceExtractionConfig | None = None,
    previous_attempts: Sequence[Mapping[str, Any]] = (),
) -> CurrentMeasurement:
    path_count = (
        feature_extraction.critical_path_count
        if critical_path_count is None
        else critical_path_count
    )
    path_count = validate_feature_extraction_limit(
        path_count,
        "runtime_critical_path_count",
        policy_name="critical_path_count",
    )
    extraction_config = (
        feature_evidence_config
        if feature_evidence_config is not None
        else FeatureEvidenceExtractionConfig.from_runtime_config(
            feature_extraction=feature_extraction,
            thresholds=thresholds,
            critical_path_count=path_count,
        )
    )
    if feature_evidence_config is not None:
        configured_runtime_count = feature_evidence_config.runtime_critical_path_count
        if configured_runtime_count is None:
            extraction_config = replace(
                feature_evidence_config,
                runtime_critical_path_count=path_count,
            )
        elif configured_runtime_count != path_count:
            raise ValueError(
                "feature_evidence_config.runtime_critical_path_count "
                f"{configured_runtime_count} does not match requested runtime "
                f"critical_path_count {path_count}"
            )
    feature_result = extract_feature_evidence(
        benchmark_id=benchmark_id,
        iteration=0,
        target_clock=contest_clock,
        checkpoint_identity=checkpoint_identity,
        vivado_session=vivado_session,
        rw_worker=rw_worker,
        config=extraction_config,
        vivado_congestion_report_path=vivado_congestion_report_path,
        previous_attempts=previous_attempts,
    )
    metrics = _contest_metrics_from_feature_snapshot(
        feature_result.feature_snapshot,
        contest_clock=contest_clock,
    )
    critical_paths = _contest_critical_paths_from_vivado_export(
        feature_result.vivado_critical_path_export,
    )
    fast_gate = vivado_session.run_fast_gate()
    critical_path_export_source = _critical_path_export_source_metadata(
        feature_result.vivado_critical_path_export,
        derived_path_count=len(critical_paths),
    )
    worker_features = {
        "producer": FEATURE_EVIDENCE_PRODUCER,
        "source_of_truth": "evidence_first_feature_extraction",
        "legacy_flat_feature_source": False,
        "legacy_contest_critical_path_query_run": False,
        "metrics_source": "global_context.baseline_timing",
        "critical_paths_source": "vivado_critical_path_export",
        "critical_path_compatibility": critical_path_export_source,
        "artifact_names": sorted(feature_result.artifacts.keys()),
        "operation_log": [dict(entry) for entry in feature_result.operation_log],
    }
    return CurrentMeasurement(
        checkpoint_identity=checkpoint_identity,
        benchmark_id=benchmark_id,
        contest_clock=contest_clock,
        metrics=metrics,
        critical_paths=critical_paths,
        fast_gate=fast_gate,
        feature_snapshot=feature_result.feature_snapshot,
        worker_features=worker_features,
        feature_extraction_result=feature_result,
    )


def _contest_metrics_from_feature_snapshot(
    feature_snapshot: EvidenceFeatureSnapshot,
    *,
    contest_clock: str,
) -> ContestClockMetrics:
    global_context = feature_snapshot.global_context
    if not isinstance(global_context, Mapping):
        raise ValueError("feature_snapshot.global_context must be an object")
    baseline_timing = global_context.get("baseline_timing")
    if not isinstance(baseline_timing, Mapping):
        raise ValueError("global_context.baseline_timing missing")
    setup = baseline_timing.get("setup")
    if not isinstance(setup, Mapping):
        raise ValueError("global_context.baseline_timing.setup missing")
    period_ns = _finite_number(
        baseline_timing.get("clock_period_ns"),
        "global_context.baseline_timing.clock_period_ns",
    )
    if period_ns <= 0.0:
        raise ValueError("global_context.baseline_timing.clock_period_ns must be positive")
    wns_ns = _finite_number(
        setup.get("wns_ns"),
        "global_context.baseline_timing.setup.wns_ns",
    )
    return ContestClockMetrics(
        clock_name=_non_empty_string(contest_clock, "contest_clock"),
        period_ns=period_ns,
        wns_ns=wns_ns,
        fmax_mhz=contest_fmax_mhz(period_ns, wns_ns),
        path_group=contest_clock,
    )


def _contest_critical_paths_from_vivado_export(
    vivado_path_export: Any,
) -> tuple[ContestCriticalPath, ...]:
    paths = getattr(vivado_path_export, "paths", None)
    if not isinstance(paths, Sequence) or isinstance(paths, (str, bytes, bytearray)):
        raise ValueError("vivado_critical_path_export.paths must be a sequence")
    if not paths:
        raise ValueError("vivado_critical_path_export.paths must not be empty")
    result: list[ContestCriticalPath] = []
    for index, path in enumerate(paths):
        record = _contest_critical_path_from_record(path, index)
        result.append(record)
    return tuple(result)


def _contest_critical_path_from_record(path: Any, index: int) -> ContestCriticalPath:
    ordered_nets = _string_tuple(_path_attr(path, "ordered_nets"), f"paths[{index}].ordered_nets")
    net_source_pins = _string_tuple(
        _path_attr(path, "net_source_pins"),
        f"paths[{index}].net_source_pins",
    )
    net_sink_pins = _string_tuple(
        _path_attr(path, "net_sink_pins"),
        f"paths[{index}].net_sink_pins",
    )
    if len(net_source_pins) != len(ordered_nets) or len(net_sink_pins) != len(ordered_nets):
        raise ValueError(
            "Derived contest critical path branch pin fields must align with nets: "
            f"path_index={index} nets={len(ordered_nets)} "
            f"net_source_pins={len(net_source_pins)} net_sink_pins={len(net_sink_pins)}"
        )
    if any(not pin for pin in net_source_pins) or any(not pin for pin in net_sink_pins):
        raise ValueError(
            "Derived contest critical path branch pin fields must not contain empty names"
        )
    return ContestCriticalPath(
        path_index=_positive_int(_path_attr(path, "path_rank"), f"paths[{index}].path_rank"),
        slack_ns=_finite_number(_path_attr(path, "slack_ns"), f"paths[{index}].slack_ns"),
        requirement_ns=_finite_number(
            _path_attr(path, "requirement_ns"),
            f"paths[{index}].requirement_ns",
        ),
        datapath_delay_ns=_finite_number(
            _path_attr(path, "datapath_delay_ns"),
            f"paths[{index}].datapath_delay_ns",
        ),
        net_delay_ns=_finite_number(
            _path_attr(path, "net_delay_ns"),
            f"paths[{index}].net_delay_ns",
        ),
        logic_delay_ns=_finite_number(
            _path_attr(path, "logic_delay_ns"),
            f"paths[{index}].logic_delay_ns",
        ),
        logic_levels=_non_negative_int(
            _path_attr(path, "logic_levels"),
            f"paths[{index}].logic_levels",
        ),
        group=_non_empty_string(
            _path_attr(path, "original_vivado_clock_group"),
            f"paths[{index}].original_vivado_clock_group",
        ),
        startpoint_pin=_non_empty_string(
            _path_attr(path, "timing_startpoint_pin"),
            f"paths[{index}].timing_startpoint_pin",
        ),
        endpoint_pin=_non_empty_string(
            _path_attr(path, "timing_endpoint_pin"),
            f"paths[{index}].timing_endpoint_pin",
        ),
        pins=_string_tuple(_path_attr(path, "ordered_pins"), f"paths[{index}].ordered_pins"),
        cells=_string_tuple(
            _path_attr(path, "ordered_cells"),
            f"paths[{index}].ordered_cells",
        ),
        nets=ordered_nets,
        net_source_pins=net_source_pins,
        net_sink_pins=net_sink_pins,
    )


def _critical_path_export_source_metadata(
    vivado_path_export: Any,
    *,
    derived_path_count: int,
) -> dict[str, Any]:
    return {
        "source": "vivado_critical_path_export",
        "legacy_contest_critical_path_query_run": False,
        "derived_path_count": int(derived_path_count),
        "max_paths_requested": _positive_int(
            getattr(vivado_path_export, "max_paths_requested", None),
            "vivado_critical_path_export.max_paths_requested",
        ),
        "nworst_requested": _positive_int(
            getattr(vivado_path_export, "nworst_requested", None),
            "vivado_critical_path_export.nworst_requested",
        ),
        "queried_path_count": len(getattr(vivado_path_export, "paths", ())),
        "timing_path_max_ordered_pins": _positive_int(
            getattr(vivado_path_export, "timing_path_max_ordered_pins", None),
            "vivado_critical_path_export.timing_path_max_ordered_pins",
        ),
        "timing_path_max_ordered_cells": _positive_int(
            getattr(vivado_path_export, "timing_path_max_ordered_cells", None),
            "vivado_critical_path_export.timing_path_max_ordered_cells",
        ),
        "timing_path_max_branch_records": _positive_int(
            getattr(vivado_path_export, "timing_path_max_branch_records", None),
            "vivado_critical_path_export.timing_path_max_branch_records",
        ),
    }


def _path_attr(path: Any, name: str) -> Any:
    if isinstance(path, Mapping):
        if name not in path:
            raise ValueError(f"vivado critical path record missing {name}")
        return path[name]
    if not hasattr(path, name):
        raise ValueError(f"vivado critical path record missing {name}")
    return getattr(path, name)


def _string_tuple(value: Any, field: str) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(f"{field} must be a sequence of strings")
    result: list[str] = []
    for index, item in enumerate(value):
        result.append(_non_empty_string(item, f"{field}[{index}]"))
    return tuple(result)


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def _finite_number(value: Any, field: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"{field} must be finite")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{field} must be finite")
    return result


def _positive_int(value: Any, field: str) -> int:
    parsed = _non_negative_int(value, field)
    if parsed <= 0:
        raise ValueError(f"{field} must be positive")
    return parsed


def _non_negative_int(value: Any, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return value
