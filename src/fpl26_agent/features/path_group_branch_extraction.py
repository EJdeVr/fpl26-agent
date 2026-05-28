from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from fpl26_agent.feature_extraction_limits import validate_feature_extraction_limit
from fpl26_agent.features.rapidwright_mapping import (
    RW_MAX_BRANCH_WALK_PIPS_DEFAULT,
    RW_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY_DEFAULT,
)
from fpl26_agent.features.vivado_timing import VivadoPathGroupSeedPoolExport
from fpl26_agent.types import CheckpointIdentity


PATH_GROUP_BRANCH_EXTRACTION_REQUEST_SCHEMA = (
    "path_group_branch_extraction_request_v1"
)
PATH_GROUP_BRANCH_EXTRACTION_SCHEMA = "rapidwright_path_group_branch_extraction_v1"
PATH_GROUP_BRANCH_EXTRACTION_SOURCE = "RapidWright routed DCP"
PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT = "path_group_branch_extraction.json"

BRANCH_STATUS_RESOLVED = "resolved"
BRANCH_STATUS_UNRESOLVED = "unresolved"
BRANCH_STATUSES = {BRANCH_STATUS_RESOLVED, BRANCH_STATUS_UNRESOLVED}

UNRESOLVED_REASON_SINK_PIN_UNRESOLVED = "sink_pin_unresolved"
UNRESOLVED_REASON_SOURCE_PIN_UNRESOLVED = "source_pin_unresolved"
UNRESOLVED_REASON_NET_UNRESOLVED = "net_unresolved"
UNRESOLVED_REASON_NO_PIPS = "no_pips"
UNRESOLVED_REASON_SOURCE_UNRESOLVED = "source_unresolved"
UNRESOLVED_REASON_SINK_UNRESOLVED = "sink_unresolved"
UNRESOLVED_REASON_DISCONNECTED = "disconnected"
UNRESOLVED_REASON_SITE_INTERNAL_ONLY = "site_internal_only"
UNRESOLVED_REASON_BUDGET_LIMITED = "budget_limited"
UNRESOLVED_REASON_UNSUPPORTED_ROUTE_SHAPE = "unsupported_route_shape"
ALLOWED_UNRESOLVED_REASONS = {
    UNRESOLVED_REASON_SINK_PIN_UNRESOLVED,
    UNRESOLVED_REASON_SOURCE_PIN_UNRESOLVED,
    UNRESOLVED_REASON_NET_UNRESOLVED,
    UNRESOLVED_REASON_NO_PIPS,
    UNRESOLVED_REASON_SOURCE_UNRESOLVED,
    UNRESOLVED_REASON_SINK_UNRESOLVED,
    UNRESOLVED_REASON_DISCONNECTED,
    UNRESOLVED_REASON_SITE_INTERNAL_ONLY,
    UNRESOLVED_REASON_BUDGET_LIMITED,
    UNRESOLVED_REASON_UNSUPPORTED_ROUTE_SHAPE,
}

REQUIRED_CACHE_METRIC_FIELDS = (
    "route_map_cache_hits",
    "route_map_cache_misses",
    "branch_cache_hits",
    "branch_cache_misses",
    "pips_inspected",
    "max_branch_length",
)


class PathGroupBranchExtractionError(ValueError):
    """Raised when path-group branch extraction payloads or reports are malformed."""


@dataclass(frozen=True)
class PathGroupBranchExtractionReport:
    payload: Mapping[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return _json_copy(self.payload)

    @property
    def requested_segment_count(self) -> int:
        return _non_negative_int(
            self.payload.get("requested_segment_count"),
            "requested_segment_count",
        )

    @property
    def resolved_segment_count(self) -> int:
        return _non_negative_int(
            self.payload.get("resolved_segment_count"),
            "resolved_segment_count",
        )

    @property
    def unresolved_segment_count(self) -> int:
        return _non_negative_int(
            self.payload.get("unresolved_segment_count"),
            "unresolved_segment_count",
        )


def build_path_group_branch_extraction_payload(
    *,
    checkpoint: CheckpointIdentity | Mapping[str, Any],
    seed_pool_export: VivadoPathGroupSeedPoolExport | Mapping[str, Any],
    rw_max_net_pips_for_branch_extraction: int = (
        RW_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY_DEFAULT
    ),
    rw_max_branch_walk_pips: int = RW_MAX_BRANCH_WALK_PIPS_DEFAULT,
) -> dict[str, Any]:
    max_net_pips = validate_feature_extraction_limit(
        rw_max_net_pips_for_branch_extraction,
        "rw_max_net_pips_for_branch_geometry",
        exception_type=PathGroupBranchExtractionError,
    )
    max_branch_walk = validate_feature_extraction_limit(
        rw_max_branch_walk_pips,
        "rw_max_branch_walk_pips",
        exception_type=PathGroupBranchExtractionError,
    )
    checkpoint_payload = _checkpoint_payload(checkpoint)
    seed_pool_payload = _seed_pool_payload(seed_pool_export)
    seed_paths: list[dict[str, Any]] = []
    seen_path_ids: set[str] = set()
    segment_count = 0
    for path_index, path in enumerate(_seed_paths(seed_pool_payload)):
        path_id = _seed_path_id(path)
        if path_id in seen_path_ids:
            raise PathGroupBranchExtractionError(f"duplicate seed path id: {path_id}")
        seen_path_ids.add(path_id)
        path_rank = _positive_int(path.get("path_rank"), f"paths[{path_index}].path_rank")
        slack_ns = _finite_float(path.get("slack_ns"), f"paths[{path_index}].slack_ns")
        startpoint = _non_empty_string(
            path.get("timing_startpoint_pin"),
            f"paths[{path_index}].timing_startpoint_pin",
        )
        endpoint = _non_empty_string(
            path.get("timing_endpoint_pin"),
            f"paths[{path_index}].timing_endpoint_pin",
        )
        ordered_nets = _string_sequence(
            path.get("ordered_nets"),
            f"paths[{path_index}].ordered_nets",
        )
        source_pins = _string_sequence(
            path.get("net_source_pins"),
            f"paths[{path_index}].net_source_pins",
        )
        sink_pins = _string_sequence(
            path.get("net_sink_pins"),
            f"paths[{path_index}].net_sink_pins",
        )
        if len(ordered_nets) != len(source_pins) or len(ordered_nets) != len(sink_pins):
            raise PathGroupBranchExtractionError(
                "ordered_nets, net_source_pins, and net_sink_pins must align for "
                f"{path_id}: nets={len(ordered_nets)} sources={len(source_pins)} "
                f"sinks={len(sink_pins)}"
            )
        segments = []
        for segment_index, (net_name, source_pin, sink_pin) in enumerate(
            zip(ordered_nets, source_pins, sink_pins, strict=True)
        ):
            segments.append(
                {
                    "path_id": path_id,
                    "path_rank": path_rank,
                    "segment_index": segment_index,
                    "net_name": net_name,
                    "source_pin": source_pin,
                    "sink_pin": sink_pin,
                }
            )
        segment_count += len(segments)
        seed_paths.append(
            {
                "path_id": path_id,
                "path_rank": path_rank,
                "slack_ns": slack_ns,
                "timing_startpoint_pin": startpoint,
                "timing_endpoint_pin": endpoint,
                "segments": segments,
            }
        )
    seed_paths.sort(key=lambda item: (item["path_rank"], item["path_id"]))
    return {
        "schema_version": PATH_GROUP_BRANCH_EXTRACTION_REQUEST_SCHEMA,
        "checkpoint": checkpoint_payload,
        "seed_pool": {
            "schema_version": seed_pool_payload.get("path_group_seed_pool_export_schema"),
            "target_clock": seed_pool_payload.get("target_clock"),
            "query": _json_copy(seed_pool_payload.get("query", {})),
        },
        "requested_seed_path_count": len(seed_paths),
        "requested_segment_count": segment_count,
        "seed_paths": seed_paths,
        "limits": {
            "max_net_pips_for_branch_extraction": max_net_pips,
            "max_branch_walk_pips": max_branch_walk,
        },
    }


def extract_path_group_seed_branches(
    rw_worker: Any,
    *,
    checkpoint: CheckpointIdentity | Mapping[str, Any],
    seed_pool_export: VivadoPathGroupSeedPoolExport | Mapping[str, Any],
    rw_max_net_pips_for_branch_extraction: int = (
        RW_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY_DEFAULT
    ),
    rw_max_branch_walk_pips: int = RW_MAX_BRANCH_WALK_PIPS_DEFAULT,
) -> PathGroupBranchExtractionReport:
    payload = build_path_group_branch_extraction_payload(
        checkpoint=checkpoint,
        seed_pool_export=seed_pool_export,
        rw_max_net_pips_for_branch_extraction=(
            rw_max_net_pips_for_branch_extraction
        ),
        rw_max_branch_walk_pips=rw_max_branch_walk_pips,
    )
    if payload["requested_segment_count"] == 0:
        return empty_path_group_branch_extraction_report(payload)
    response = rw_worker.extract_path_group_seed_branches(request_payload=payload)
    return validate_path_group_branch_extraction_report(
        response.result,
        expected_payload=payload,
    )


def empty_path_group_branch_extraction_report(
    request_payload: Mapping[str, Any],
) -> PathGroupBranchExtractionReport:
    report = {
        "schema_version": PATH_GROUP_BRANCH_EXTRACTION_SCHEMA,
        "status": "ok",
        "source": PATH_GROUP_BRANCH_EXTRACTION_SOURCE,
        "checkpoint_identity": _json_copy(request_payload.get("checkpoint", {})),
        "requested_seed_path_count": _non_negative_int(
            request_payload.get("requested_seed_path_count"),
            "requested_seed_path_count",
        ),
        "requested_segment_count": 0,
        "resolved_segment_count": 0,
        "unresolved_segment_count": 0,
        "segments": [],
        "cache_metrics": {field: 0 for field in REQUIRED_CACHE_METRIC_FIELDS},
        "limits": _json_copy(request_payload.get("limits", {})),
    }
    return validate_path_group_branch_extraction_report(
        report,
        expected_payload=request_payload,
    )


def validate_path_group_branch_extraction_report(
    report: Mapping[str, Any],
    *,
    expected_payload: Mapping[str, Any] | None = None,
) -> PathGroupBranchExtractionReport:
    if not isinstance(report, Mapping):
        raise PathGroupBranchExtractionError(
            "RapidWright path-group branch extraction report must be an object"
        )
    if report.get("schema_version") != PATH_GROUP_BRANCH_EXTRACTION_SCHEMA:
        raise PathGroupBranchExtractionError(
            "RapidWright path-group branch extraction report schema_version mismatch"
        )
    if report.get("status") != "ok":
        raise PathGroupBranchExtractionError(
            "RapidWright path-group branch extraction report status must be ok"
        )
    if report.get("source") != PATH_GROUP_BRANCH_EXTRACTION_SOURCE:
        raise PathGroupBranchExtractionError(
            "RapidWright path-group branch extraction report source mismatch"
        )
    checkpoint_identity = _mapping(
        report.get("checkpoint_identity"),
        "checkpoint_identity",
    )
    requested_seed_count = _non_negative_int(
        report.get("requested_seed_path_count"),
        "requested_seed_path_count",
    )
    requested_segment_count = _non_negative_int(
        report.get("requested_segment_count"),
        "requested_segment_count",
    )
    resolved_count = _non_negative_int(
        report.get("resolved_segment_count"),
        "resolved_segment_count",
    )
    unresolved_count = _non_negative_int(
        report.get("unresolved_segment_count"),
        "unresolved_segment_count",
    )
    if resolved_count + unresolved_count != requested_segment_count:
        raise PathGroupBranchExtractionError(
            "resolved_segment_count plus unresolved_segment_count must match "
            "requested_segment_count"
        )
    segments = _sequence(report.get("segments"), "segments")
    if len(segments) != requested_segment_count:
        raise PathGroupBranchExtractionError("segments length mismatch")
    previous_order: tuple[int, str, int] | None = None
    actual_resolved = 0
    actual_unresolved = 0
    unresolved_reason_counts: dict[str, int] = {}
    site_internal_or_hard_macro_count = 0
    zero_pip_site_internal_count = 0
    routed_unresolved_count = 0
    for index, segment_value in enumerate(segments):
        segment = _mapping(segment_value, f"segments[{index}]")
        path_id = _non_empty_string(segment.get("path_id"), f"segments[{index}].path_id")
        path_rank = _positive_int(segment.get("path_rank"), f"segments[{index}].path_rank")
        segment_index = _non_negative_int(
            segment.get("segment_index"),
            f"segments[{index}].segment_index",
        )
        order = (path_rank, path_id, segment_index)
        if previous_order is not None and order < previous_order:
            raise PathGroupBranchExtractionError("segments are not deterministically ordered")
        previous_order = order
        for field in ("net_name", "source_pin", "sink_pin"):
            _non_empty_string(segment.get(field), f"segments[{index}].{field}")
        status = _non_empty_string(
            segment.get("branch_status"),
            f"segments[{index}].branch_status",
        )
        if status not in BRANCH_STATUSES:
            raise PathGroupBranchExtractionError(
                f"segments[{index}].branch_status invalid: {status}"
            )
        if status == BRANCH_STATUS_RESOLVED:
            actual_resolved += 1
            _validate_resolved_segment(segment, index)
        else:
            actual_unresolved += 1
            reason = _non_empty_string(
                segment.get("unresolved_reason"),
                f"segments[{index}].unresolved_reason",
            )
            if reason not in ALLOWED_UNRESOLVED_REASONS:
                raise PathGroupBranchExtractionError(
                    f"segments[{index}].unresolved_reason invalid: {reason}"
                )
            unresolved_reason_counts[reason] = unresolved_reason_counts.get(reason, 0) + 1
            net_pip_count = _non_negative_int(
                segment.get("net_pip_count"),
                f"segments[{index}].net_pip_count",
            )
            if reason == UNRESOLVED_REASON_SITE_INTERNAL_ONLY:
                site_internal_or_hard_macro_count += 1
                if net_pip_count == 0:
                    zero_pip_site_internal_count += 1
            else:
                routed_unresolved_count += 1
    if actual_resolved != resolved_count or actual_unresolved != unresolved_count:
        raise PathGroupBranchExtractionError("segment status counts mismatch")
    metrics = _mapping(report.get("cache_metrics"), "cache_metrics")
    for field in REQUIRED_CACHE_METRIC_FIELDS:
        _non_negative_int(metrics.get(field), f"cache_metrics.{field}")
    limits = _mapping(report.get("limits"), "limits")
    _positive_int(
        limits.get("max_net_pips_for_branch_extraction"),
        "limits.max_net_pips_for_branch_extraction",
    )
    _positive_int(limits.get("max_branch_walk_pips"), "limits.max_branch_walk_pips")
    if expected_payload is not None:
        _validate_report_against_request(
            report_checkpoint=checkpoint_identity,
            requested_seed_count=requested_seed_count,
            requested_segment_count=requested_segment_count,
            report_limits=limits,
            expected_payload=expected_payload,
        )
    _reject_non_finite_numbers(report)
    normalized = _json_copy(report)
    normalized["segment_diagnostics"] = {
        "resolved_route_segment_count": actual_resolved,
        "site_internal_or_hard_macro_segment_count": (
            site_internal_or_hard_macro_count
        ),
        "zero_pip_site_internal_or_hard_macro_segment_count": (
            zero_pip_site_internal_count
        ),
        "routed_unresolved_segment_count": routed_unresolved_count,
        "unresolved_reason_counts": dict(sorted(unresolved_reason_counts.items())),
    }
    return PathGroupBranchExtractionReport(normalized)


def _validate_resolved_segment(segment: Mapping[str, Any], index: int) -> None:
    if "unresolved_reason" in segment:
        raise PathGroupBranchExtractionError(
            f"segments[{index}] is resolved but carries unresolved_reason"
        )
    pip_names = _string_sequence(segment.get("pip_names"), f"segments[{index}].pip_names")
    if not pip_names:
        raise PathGroupBranchExtractionError(
            f"segments[{index}] resolved segment must contain deterministic PIP names"
        )
    branch_pip_count = _positive_int(
        segment.get("branch_pip_count"),
        f"segments[{index}].branch_pip_count",
    )
    if branch_pip_count != len(pip_names):
        raise PathGroupBranchExtractionError(
            f"segments[{index}].branch_pip_count mismatch"
        )
    branch_node_count = _non_negative_int(
        segment.get("branch_node_count"),
        f"segments[{index}].branch_node_count",
    )
    if branch_node_count < branch_pip_count + 1:
        raise PathGroupBranchExtractionError(
            f"segments[{index}].branch_node_count must cover branch PIP endpoints"
        )
    net_pip_count = _positive_int(
        segment.get("net_pip_count"),
        f"segments[{index}].net_pip_count",
    )
    if net_pip_count < branch_pip_count:
        raise PathGroupBranchExtractionError(
            f"segments[{index}].net_pip_count is smaller than branch_pip_count"
        )
    if "node_names" in segment:
        node_names = _string_sequence(
            segment.get("node_names"),
            f"segments[{index}].node_names",
        )
        if len(node_names) != branch_node_count:
            raise PathGroupBranchExtractionError(
                f"segments[{index}].branch_node_count mismatch"
            )


def _validate_report_against_request(
    *,
    report_checkpoint: Mapping[str, Any],
    requested_seed_count: int,
    requested_segment_count: int,
    report_limits: Mapping[str, Any],
    expected_payload: Mapping[str, Any],
) -> None:
    expected_checkpoint = _checkpoint_payload(
        _mapping(expected_payload.get("checkpoint"), "expected_payload.checkpoint")
    )
    actual_checkpoint = _checkpoint_payload(report_checkpoint)
    if actual_checkpoint != expected_checkpoint:
        raise PathGroupBranchExtractionError("checkpoint_identity mismatch")
    if requested_seed_count != _non_negative_int(
        expected_payload.get("requested_seed_path_count"),
        "expected_payload.requested_seed_path_count",
    ):
        raise PathGroupBranchExtractionError("requested_seed_path_count mismatch")
    if requested_segment_count != _non_negative_int(
        expected_payload.get("requested_segment_count"),
        "expected_payload.requested_segment_count",
    ):
        raise PathGroupBranchExtractionError("requested_segment_count mismatch")
    expected_limits = _mapping(expected_payload.get("limits"), "expected_payload.limits")
    if {
        "max_net_pips_for_branch_extraction": _positive_int(
            report_limits.get("max_net_pips_for_branch_extraction"),
            "limits.max_net_pips_for_branch_extraction",
        ),
        "max_branch_walk_pips": _positive_int(
            report_limits.get("max_branch_walk_pips"),
            "limits.max_branch_walk_pips",
        ),
    } != {
        "max_net_pips_for_branch_extraction": _positive_int(
            expected_limits.get("max_net_pips_for_branch_extraction"),
            "expected_payload.limits.max_net_pips_for_branch_extraction",
        ),
        "max_branch_walk_pips": _positive_int(
            expected_limits.get("max_branch_walk_pips"),
            "expected_payload.limits.max_branch_walk_pips",
        ),
    }:
        raise PathGroupBranchExtractionError("limits mismatch")


def _seed_pool_payload(
    seed_pool_export: VivadoPathGroupSeedPoolExport | Mapping[str, Any],
) -> Mapping[str, Any]:
    payload = (
        seed_pool_export.to_dict()
        if isinstance(seed_pool_export, VivadoPathGroupSeedPoolExport)
        else seed_pool_export
    )
    if not isinstance(payload, Mapping):
        raise PathGroupBranchExtractionError("seed_pool_export must be an object")
    paths = payload.get("paths")
    if not isinstance(paths, Sequence) or isinstance(paths, (str, bytes, bytearray)):
        raise PathGroupBranchExtractionError("seed_pool_export.paths must be a list")
    return payload


def _seed_paths(seed_pool_payload: Mapping[str, Any]) -> Sequence[Mapping[str, Any]]:
    result = []
    for index, item in enumerate(_sequence(seed_pool_payload.get("paths"), "paths")):
        result.append(_mapping(item, f"paths[{index}]"))
    return result


def _seed_path_id(path: Mapping[str, Any]) -> str:
    rank = _positive_int(path.get("path_rank"), "path_rank")
    return f"seed_path_{rank:04d}"


def _checkpoint_payload(
    checkpoint: CheckpointIdentity | Mapping[str, Any],
) -> dict[str, Any]:
    payload = checkpoint.to_dict() if isinstance(checkpoint, CheckpointIdentity) else checkpoint
    if not isinstance(payload, Mapping):
        raise PathGroupBranchExtractionError("checkpoint must be an object")
    return {
        "path": _non_empty_string(payload.get("path"), "checkpoint.path"),
        "byte_count": _non_negative_int(payload.get("byte_count"), "checkpoint.byte_count"),
        "sha256": _non_empty_string(payload.get("sha256"), "checkpoint.sha256"),
    }


def _mapping(value: Any, field: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise PathGroupBranchExtractionError(f"{field} must be an object")
    return value


def _sequence(value: Any, field: str) -> Sequence[Any]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise PathGroupBranchExtractionError(f"{field} must be a list")
    return value


def _string_sequence(value: Any, field: str) -> list[str]:
    return [
        _non_empty_string(item, f"{field}[{index}]")
        for index, item in enumerate(_sequence(value, field))
    ]


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PathGroupBranchExtractionError(f"{field} must be a non-empty string")
    return value.strip()


def _positive_int(value: Any, field: str) -> int:
    result = _non_negative_int(value, field)
    if result <= 0:
        raise PathGroupBranchExtractionError(f"{field} must be positive")
    return result


def _non_negative_int(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise PathGroupBranchExtractionError(f"{field} must be an integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise PathGroupBranchExtractionError(f"{field} must be an integer") from exc
    if result != value and not (isinstance(value, float) and value.is_integer()):
        raise PathGroupBranchExtractionError(f"{field} must be an integer")
    if result < 0:
        raise PathGroupBranchExtractionError(f"{field} must be non-negative")
    return result


def _finite_float(value: Any, field: str) -> float:
    if isinstance(value, bool):
        raise PathGroupBranchExtractionError(f"{field} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise PathGroupBranchExtractionError(f"{field} must be a finite number") from exc
    if not math.isfinite(result):
        raise PathGroupBranchExtractionError(f"{field} must be finite")
    return result


def _json_copy(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_copy(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_copy(item) for item in value]
    return value


def _reject_non_finite_numbers(value: Any) -> None:
    if isinstance(value, bool):
        return
    if isinstance(value, (int, str)) or value is None:
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise PathGroupBranchExtractionError(
                "RapidWright branch extraction report contains a non-finite number"
            )
        return
    if isinstance(value, Mapping):
        for item in value.values():
            _reject_non_finite_numbers(item)
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for item in value:
            _reject_non_finite_numbers(item)
