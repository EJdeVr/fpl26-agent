from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import math
from pathlib import Path
from typing import Any

from fpl26_agent.config import FeatureExtractionConfig, PolicyThresholds
from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from fpl26_agent.features.core.cache import FeatureStageCache
from fpl26_agent.features.core.design_state import FeatureDesignState
from fpl26_agent.features.extraction import (
    EvidenceFeatureSnapshot,
    FeatureEvidenceExtractionConfig,
    FeatureEvidenceExtractionResult,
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
    feature_cache: FeatureStageCache | None = None,
    lifecycle: Any | None = None,
    design_state: FeatureDesignState | None = None,
    diagnostics_policy: RunDiagnosticsPolicy | None = None,
) -> CurrentMeasurement:
    from fpl26_agent.runtime.measurement_provider import MeasurementProvider

    provider = MeasurementProvider(
        vivado_session=vivado_session,
        rw_worker=rw_worker,
        checkpoint_identity=checkpoint_identity,
        benchmark_id=benchmark_id,
        contest_clock=contest_clock,
        feature_extraction=feature_extraction,
        thresholds=thresholds,
        critical_path_count=critical_path_count,
        vivado_congestion_report_path=vivado_congestion_report_path,
        feature_evidence_config=feature_evidence_config,
        feature_cache=feature_cache,
        lifecycle=lifecycle,
        design_state=design_state,
        diagnostics_policy=diagnostics_policy,
    )
    return provider.get_current_measurement(previous_attempts=previous_attempts)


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
    branch_extraction_report: Any | None = None,
) -> tuple[ContestCriticalPath, ...]:
    paths = getattr(vivado_path_export, "paths", None)
    if not isinstance(paths, Sequence) or isinstance(paths, (str, bytes, bytearray)):
        raise ValueError("vivado_critical_path_export.paths must be a sequence")
    if not paths:
        raise ValueError("vivado_critical_path_export.paths must not be empty")
    result: list[ContestCriticalPath] = []
    segments_by_rank = _branch_segments_by_path_rank(branch_extraction_report)
    for index, path in enumerate(paths):
        record = _contest_critical_path_from_record(
            path,
            index,
            segments_by_rank=segments_by_rank,
        )
        result.append(record)
    return tuple(result)


def _contest_critical_path_from_record(
    path: Any,
    index: int,
    *,
    segments_by_rank: Mapping[int, Sequence[Mapping[str, Any]]],
) -> ContestCriticalPath:
    path_rank = _positive_int(_path_attr(path, "path_rank"), f"paths[{index}].path_rank")
    ordered_nets = _optional_string_tuple(
        _path_optional_attr(path, "ordered_nets"),
        f"paths[{index}].ordered_nets",
    )
    net_source_pins = _optional_string_tuple(
        _path_optional_attr(path, "net_source_pins"),
        f"paths[{index}].net_source_pins",
    )
    net_sink_pins = _optional_string_tuple(
        _path_optional_attr(path, "net_sink_pins"),
        f"paths[{index}].net_sink_pins",
    )
    if ordered_nets is None or net_source_pins is None or net_sink_pins is None:
        segments = tuple(segments_by_rank.get(path_rank, ()))
        ordered_nets = tuple(
            _non_empty_string(segment.get("net_name"), f"paths[{index}].net_name")
            for segment in segments
        )
        net_source_pins = tuple(
            _non_empty_string(segment.get("source_pin"), f"paths[{index}].source_pin")
            for segment in segments
        )
        net_sink_pins = tuple(
            _non_empty_string(segment.get("sink_pin"), f"paths[{index}].sink_pin")
            for segment in segments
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
        path_index=path_rank,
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
        cells=_ordered_cells_for_path(path, index),
        nets=ordered_nets,
        net_source_pins=net_source_pins,
        net_sink_pins=net_sink_pins,
    )


def _branch_segments_by_path_rank(
    branch_extraction_report: Any | None,
) -> dict[int, tuple[Mapping[str, Any], ...]]:
    if branch_extraction_report is None:
        return {}
    payload = (
        branch_extraction_report.to_dict()
        if hasattr(branch_extraction_report, "to_dict")
        else branch_extraction_report
    )
    if not isinstance(payload, Mapping):
        return {}
    raw_segments = payload.get("segments")
    if not isinstance(raw_segments, Sequence) or isinstance(
        raw_segments,
        (str, bytes, bytearray),
    ):
        return {}
    by_rank: dict[int, list[Mapping[str, Any]]] = {}
    for segment in raw_segments:
        if not isinstance(segment, Mapping):
            continue
        rank = _positive_int(segment.get("path_rank"), "branch_segment.path_rank")
        by_rank.setdefault(rank, []).append(segment)
    return {
        rank: tuple(
            sorted(
                segments,
                key=lambda item: _non_negative_int(
                    item.get("segment_index"),
                    "branch_segment.segment_index",
                ),
            )
        )
        for rank, segments in by_rank.items()
    }


def _ordered_cells_for_path(path: Any, index: int) -> tuple[str, ...]:
    ordered_cells = _path_optional_attr(path, "ordered_cells")
    if ordered_cells is not None:
        return _string_tuple(ordered_cells, f"paths[{index}].ordered_cells")
    cells: list[str] = []
    seen: set[str] = set()
    for pin_name in _string_tuple(
        _path_attr(path, "ordered_pins"),
        f"paths[{index}].ordered_pins",
    ):
        if "/" not in pin_name:
            continue
        cell_name, _pin = pin_name.rsplit("/", 1)
        cell_name = cell_name.strip()
        if not cell_name or cell_name in seen:
            continue
        seen.add(cell_name)
        cells.append(cell_name)
    return tuple(cells)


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


def _path_optional_attr(path: Any, name: str) -> Any:
    if isinstance(path, Mapping):
        return path.get(name)
    return getattr(path, name, None)


def _optional_string_tuple(value: Any, field: str) -> tuple[str, ...] | None:
    if value is None:
        return None
    return _string_tuple(value, field)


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
