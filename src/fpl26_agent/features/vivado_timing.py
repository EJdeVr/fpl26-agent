from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fpl26_agent.feature_extraction_limits import validate_feature_extraction_limit
from fpl26_agent.sessions.vivado_session import VivadoSession, tcl_word


TIMING_TRUTH_SNAPSHOT_SCHEMA = "timing_truth_snapshot_v1"
TIMING_TRUTH_SNAPSHOT_ARTIFACT = "timing_truth_snapshot.json"
PATH_GROUP_SEED_POOL_EXPORT_SCHEMA = "path_group_seed_pool_v1"
TIMING_TRUTH_SOURCE = "Vivado get_timing_paths"
TIMING_TRUTH_RECORD_PREFIX = "FPL26_TIMING_TRUTH_SNAPSHOT"
TIMING_TRUTH_SUMMARY_RECORD_PREFIX = "FPL26_TIMING_TRUTH_SUMMARY"
TIMING_PATH_RECORD_PREFIX = "FPL26_FEATURE_TIMING_PATH"
PATH_GROUP_SEED_POOL_RECORD_PREFIX = "FPL26_PATH_GROUP_SEED_POOL_EXPORT"
TIMING_ERROR_RECORD_PREFIX = "FPL26_FEATURE_TIMING_ERROR"
TCL_RECORD_SCHEMA_VERSION = 1
DELAY_PERCENT_TOLERANCE = 0.05
TIMING_PATH_MAX_ORDERED_PINS_DEFAULT = 4096
PATH_GROUP_SEED_POOL_SIZE_DEFAULT = 500
PATH_GROUP_SEED_POOL_NWORST_DEFAULT = 500
PATH_GROUP_SEED_POOL_UNIQUE_PROBE_TIMEOUT_SEC_DEFAULT = 180
PATH_GROUP_SEED_POOL_FALLBACK_SIZE_DEFAULT = 1000
PATH_GROUP_SEED_POOL_FALLBACK_NWORST_DEFAULT = 1
PATH_GROUP_SEED_POOL_MODE = "path_group_seed_pool"
PATH_GROUP_SEED_POOL_ARTIFACT = "path_group_seed_pool_export.json"
SEED_POOL_STRATEGY_UNIQUE = "unique_pins_500_500"
SEED_POOL_STRATEGY_UNIQUE_PROBE = "unique_pins_500_500_probe"
SEED_POOL_STRATEGY_NONUNIQUE = "nonunique_configured"
SEED_POOL_STRATEGY_FALLBACK = "nonunique_after_unique_timeout"


@dataclass
class SeedPoolQueryStrategyState:
    selected_strategy: str | None = None
    unique_probe_attempted: bool = False
    history: list[dict[str, object]] = field(default_factory=list)

    def cache_fingerprint_payload(self) -> dict[str, object]:
        return {
            "selected_strategy": self.selected_strategy,
            "unique_probe_attempted": self.unique_probe_attempted,
        }

    def record_unique_probe_success(self) -> None:
        self.unique_probe_attempted = True
        self.selected_strategy = SEED_POOL_STRATEGY_UNIQUE
        self.history.append({"event": "unique_probe_success"})

    def record_nonunique_configured(self) -> None:
        self.selected_strategy = SEED_POOL_STRATEGY_NONUNIQUE
        self.history.append({"event": "nonunique_configured"})

    def record_unique_probe_timeout(
        self,
        *,
        diagnostics: Mapping[str, object] | None = None,
        termination: Mapping[str, object] | None = None,
    ) -> None:
        self.unique_probe_attempted = True
        self.selected_strategy = SEED_POOL_STRATEGY_FALLBACK
        self.history.append(
            {
                "event": "unique_probe_timeout",
                "diagnostics": dict(diagnostics or {}),
                "termination": dict(termination or {}),
            }
        )


class VivadoTimingExportError(RuntimeError):
    """Raised when the Vivado timing-truth export is absent or malformed."""


@dataclass(frozen=True)
class TimingTruthSummary:
    target_clock: str
    clock_period_ns: float
    setup_wns_ns: float
    setup_tns_ns: float
    setup_num_failing_endpoints: int
    hold_whs_ns: float
    hold_ths_ns: float
    hold_num_failing_endpoints: int
    source: str = "Vivado report_timing_summary"

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "target_clock": self.target_clock,
            "clock_period_ns": self.clock_period_ns,
            "setup": {
                "wns_ns": self.setup_wns_ns,
                "tns_ns": self.setup_tns_ns,
                "num_failing_endpoints": self.setup_num_failing_endpoints,
            },
            "hold": {
                "whs_ns": self.hold_whs_ns,
                "ths_ns": self.hold_ths_ns,
                "num_failing_endpoints": self.hold_num_failing_endpoints,
            },
        }


@dataclass(frozen=True)
class TimingTruthSeedPathRecord:
    path_rank: int
    path_id: str
    slack_ns: float
    requirement_ns: float
    datapath_delay_ns: float
    net_delay_ns: float
    logic_delay_ns: float
    net_delay_percent: float
    logic_delay_percent: float
    logic_levels: int
    setup_clock_skew_ns: float
    original_vivado_clock_group: str
    timing_startpoint_pin: str
    timing_endpoint_pin: str
    ordered_pins: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "path_rank": self.path_rank,
            "path_id": self.path_id,
            "slack_ns": self.slack_ns,
            "requirement_ns": self.requirement_ns,
            "datapath_delay_ns": self.datapath_delay_ns,
            "net_delay_ns": self.net_delay_ns,
            "logic_delay_ns": self.logic_delay_ns,
            "net_delay_percent": self.net_delay_percent,
            "logic_delay_percent": self.logic_delay_percent,
            "logic_levels": self.logic_levels,
            "setup_clock_skew_ns": self.setup_clock_skew_ns,
            "original_vivado_clock_group": self.original_vivado_clock_group,
            "timing_startpoint_pin": self.timing_startpoint_pin,
            "timing_endpoint_pin": self.timing_endpoint_pin,
            "ordered_pins": list(self.ordered_pins),
        }


@dataclass(frozen=True)
class VivadoPathGroupSeedRecord:
    path_rank: int
    slack_ns: float
    requirement_ns: float
    datapath_delay_ns: float
    net_delay_ns: float
    logic_delay_ns: float
    net_delay_percent: float
    logic_delay_percent: float
    logic_levels: int
    setup_clock_skew_ns: float
    original_vivado_clock_group: str
    timing_startpoint_pin: str
    timing_endpoint_pin: str
    ordered_pins: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "path_rank": self.path_rank,
            "slack_ns": self.slack_ns,
            "requirement_ns": self.requirement_ns,
            "datapath_delay_ns": self.datapath_delay_ns,
            "net_delay_ns": self.net_delay_ns,
            "logic_delay_ns": self.logic_delay_ns,
            "net_delay_percent": self.net_delay_percent,
            "logic_delay_percent": self.logic_delay_percent,
            "logic_levels": self.logic_levels,
            "setup_clock_skew_ns": self.setup_clock_skew_ns,
            "original_vivado_clock_group": self.original_vivado_clock_group,
            "timing_startpoint_pin": self.timing_startpoint_pin,
            "timing_endpoint_pin": self.timing_endpoint_pin,
            "ordered_pins": list(self.ordered_pins),
        }


@dataclass(frozen=True)
class VivadoPathGroupSeedPoolExport:
    target_clock: str
    query_mode: str
    setup: bool
    max_paths_requested: int
    nworst_requested: int
    unique_pins: bool
    sort_by: str
    slack_lesser_than: float | None
    slack_filter_applied_in: str
    no_report_unconstrained: bool
    timing_path_max_ordered_pins: int
    queried_path_count: int
    failing_path_count: int
    filtered_non_failing_path_count: int
    paths: tuple[VivadoPathGroupSeedRecord, ...]
    query_strategy: str = SEED_POOL_STRATEGY_UNIQUE

    def to_dict(self) -> dict[str, Any]:
        return {
            "path_group_seed_pool_export_schema": PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
            "source": TIMING_TRUTH_SOURCE,
            "target_clock": self.target_clock,
            "query": {
                "mode": self.query_mode,
                "strategy": self.query_strategy,
                "setup": self.setup,
                "max_paths_requested": self.max_paths_requested,
                "nworst_requested": self.nworst_requested,
                "unique_pins": self.unique_pins,
                "sort_by": self.sort_by,
                "slack_lesser_than": self.slack_lesser_than,
                "slack_filter_applied_in": self.slack_filter_applied_in,
                "no_report_unconstrained": self.no_report_unconstrained,
                "timing_path_max_ordered_pins": self.timing_path_max_ordered_pins,
                "queried_path_count": self.queried_path_count,
                "failing_path_count": self.failing_path_count,
                "filtered_non_failing_path_count": (
                    self.filtered_non_failing_path_count
                ),
            },
            "paths": [path.to_dict() for path in self.paths],
        }


@dataclass(frozen=True)
class VivadoTimingTruthSnapshot:
    target_clock: str
    query_mode: str
    setup: bool
    max_paths_requested: int
    nworst_requested: int
    unique_pins: bool
    sort_by: str
    slack_lesser_than: float | None
    slack_filter_applied_in: str
    no_report_unconstrained: bool
    timing_path_max_ordered_pins: int
    queried_path_count: int
    failing_path_count: int
    filtered_non_failing_path_count: int
    clock_period_ns: float
    include_timing_summary: bool
    timing_summary: TimingTruthSummary | None
    paths: tuple[TimingTruthSeedPathRecord, ...]
    query_strategy: str = SEED_POOL_STRATEGY_UNIQUE

    def to_dict(self) -> dict[str, Any]:
        return {
            "timing_truth_snapshot_schema": TIMING_TRUTH_SNAPSHOT_SCHEMA,
            "source": TIMING_TRUTH_SOURCE,
            "target_clock": self.target_clock,
            "query": {
                "mode": self.query_mode,
                "strategy": self.query_strategy,
                "setup": self.setup,
                "max_paths_requested": self.max_paths_requested,
                "nworst_requested": self.nworst_requested,
                "unique_pins": self.unique_pins,
                "sort_by": self.sort_by,
                "slack_lesser_than": self.slack_lesser_than,
                "slack_filter_applied_in": self.slack_filter_applied_in,
                "no_report_unconstrained": self.no_report_unconstrained,
                "timing_path_max_ordered_pins": self.timing_path_max_ordered_pins,
                "queried_path_count": self.queried_path_count,
                "failing_path_count": self.failing_path_count,
                "filtered_non_failing_path_count": (
                    self.filtered_non_failing_path_count
                ),
                "clock_period_ns": self.clock_period_ns,
                "include_timing_summary": self.include_timing_summary,
            },
            "timing_summary": (
                None if self.timing_summary is None else self.timing_summary.to_dict()
            ),
            "paths": [path.to_dict() for path in self.paths],
        }

    def to_seed_pool_export(self) -> VivadoPathGroupSeedPoolExport:
        return VivadoPathGroupSeedPoolExport(
            target_clock=self.target_clock,
            query_mode=PATH_GROUP_SEED_POOL_MODE,
            query_strategy=self.query_strategy,
            setup=self.setup,
            max_paths_requested=self.max_paths_requested,
            nworst_requested=self.nworst_requested,
            unique_pins=self.unique_pins,
            sort_by=self.sort_by,
            slack_lesser_than=self.slack_lesser_than,
            slack_filter_applied_in=self.slack_filter_applied_in,
            no_report_unconstrained=self.no_report_unconstrained,
            timing_path_max_ordered_pins=self.timing_path_max_ordered_pins,
            queried_path_count=self.queried_path_count,
            failing_path_count=self.failing_path_count,
            filtered_non_failing_path_count=self.filtered_non_failing_path_count,
            paths=tuple(_seed_record_from_timing_path(path) for path in self.paths),
        )


def export_timing_truth_snapshot(
    vivado_session: VivadoSession,
    target_clock: str,
    *,
    seed_pool_size: int = PATH_GROUP_SEED_POOL_SIZE_DEFAULT,
    seed_pool_nworst: int = PATH_GROUP_SEED_POOL_NWORST_DEFAULT,
    seed_pool_unique_pins: bool = True,
    seed_pool_slack_lesser_than: float | None = None,
    query_strategy: str = SEED_POOL_STRATEGY_UNIQUE,
    timing_path_max_ordered_pins: int = TIMING_PATH_MAX_ORDERED_PINS_DEFAULT,
    include_timing_summary: bool = True,
    timeout_sec: int | float | None = None,
) -> VivadoTimingTruthSnapshot:
    if not isinstance(target_clock, str) or not target_clock.strip():
        raise VivadoTimingExportError("target_clock must be a non-empty string")
    seed_pool_size = validate_feature_extraction_limit(
        seed_pool_size,
        "path_group_seed_pool_size",
        exception_type=VivadoTimingExportError,
    )
    seed_pool_nworst = validate_feature_extraction_limit(
        seed_pool_nworst,
        "path_group_seed_pool_nworst",
        exception_type=VivadoTimingExportError,
    )
    timing_path_max_ordered_pins = validate_feature_extraction_limit(
        timing_path_max_ordered_pins,
        "timing_path_max_ordered_pins",
        exception_type=VivadoTimingExportError,
    )
    if not isinstance(seed_pool_unique_pins, bool):
        raise VivadoTimingExportError("seed_pool_unique_pins must be boolean")
    if seed_pool_slack_lesser_than is not None:
        if not isinstance(seed_pool_slack_lesser_than, (int, float)):
            raise VivadoTimingExportError("seed_pool_slack_lesser_than must be numeric")
        if not math.isfinite(float(seed_pool_slack_lesser_than)):
            raise VivadoTimingExportError("seed_pool_slack_lesser_than must be finite")
    if not isinstance(query_strategy, str) or not query_strategy.strip():
        raise VivadoTimingExportError("query_strategy must be a non-empty string")
    tcl_path = Path(vivado_session.project_root) / "tcl" / "feature_extraction.tcl"
    include_summary = "true" if include_timing_summary else "false"
    unique_pins = "true" if seed_pool_unique_pins else "false"
    slack_lesser_than = (
        "-"
        if seed_pool_slack_lesser_than is None
        else f"{float(seed_pool_slack_lesser_than):.6f}"
    )
    script = "\n".join(
        [
            f"source {tcl_word(tcl_path)}",
            (
                "fpl26_export_timing_truth_snapshot "
                f"{tcl_word(target_clock.strip())} "
                f"{seed_pool_size} {seed_pool_nworst} "
                f"{timing_path_max_ordered_pins} {include_summary} "
                f"{unique_pins} {tcl_word(slack_lesser_than)} "
                f"{tcl_word(query_strategy.strip())}"
            ),
        ]
    )
    output = vivado_session.run_tcl(
        script,
        timeout_sec=timeout_sec,
        operation="export_timing_truth_snapshot",
    ).stdout
    return parse_timing_truth_snapshot_output(output)


def parse_timing_truth_snapshot_output(output: str) -> VivadoTimingTruthSnapshot:
    header_fields: dict[str, str] | None = None
    summary_fields: dict[str, str] | None = None
    paths: list[TimingTruthSeedPathRecord] = []
    for line in output.splitlines():
        if line.startswith(TIMING_ERROR_RECORD_PREFIX + " "):
            fields = _parse_status_line(line, TIMING_ERROR_RECORD_PREFIX)
            step = fields.get("step", "unknown")
            reason = fields.get("reason", "export_failed")
            message = fields.get("message", "")
            raise VivadoTimingExportError(
                f"Vivado timing-truth export failed at {step}: {reason}: {message}"
            )
        if line.startswith(TIMING_TRUTH_RECORD_PREFIX + " "):
            if header_fields is not None:
                raise VivadoTimingExportError("Duplicate timing-truth header record")
            header_fields = _parse_status_line(line, TIMING_TRUTH_RECORD_PREFIX)
            continue
        if line.startswith(TIMING_TRUTH_SUMMARY_RECORD_PREFIX + " "):
            if summary_fields is not None:
                raise VivadoTimingExportError("Duplicate timing-truth summary record")
            summary_fields = _parse_status_line(line, TIMING_TRUTH_SUMMARY_RECORD_PREFIX)
            continue
        if line.startswith(TIMING_PATH_RECORD_PREFIX + " "):
            fields = _parse_status_line(line, TIMING_PATH_RECORD_PREFIX)
            paths.append(_parse_timing_truth_path(fields, expected_rank=len(paths) + 1))

    if header_fields is None:
        raise VivadoTimingExportError(
            f"Missing {TIMING_TRUTH_RECORD_PREFIX} record in Vivado output"
        )
    return _parse_timing_truth_header(
        header_fields,
        summary_fields=summary_fields,
        paths=tuple(paths),
    )


def parse_path_group_seed_pool_output(output: str) -> VivadoPathGroupSeedPoolExport:
    header_fields: dict[str, str] | None = None
    paths: list[VivadoPathGroupSeedRecord] = []
    for line in output.splitlines():
        if line.startswith(TIMING_ERROR_RECORD_PREFIX + " "):
            fields = _parse_status_line(line, TIMING_ERROR_RECORD_PREFIX)
            step = fields.get("step", "unknown")
            reason = fields.get("reason", "export_failed")
            message = fields.get("message", "")
            raise VivadoTimingExportError(
                f"Vivado path-group seed-pool export failed at {step}: "
                f"{reason}: {message}"
            )
        if line.startswith(PATH_GROUP_SEED_POOL_RECORD_PREFIX + " "):
            if header_fields is not None:
                raise VivadoTimingExportError(
                    "Duplicate path-group seed-pool export header record"
                )
            header_fields = _parse_status_line(
                line,
                PATH_GROUP_SEED_POOL_RECORD_PREFIX,
            )
            continue
        if line.startswith(TIMING_PATH_RECORD_PREFIX + " "):
            fields = _parse_status_line(line, TIMING_PATH_RECORD_PREFIX)
            paths.append(_parse_seed_pool_path_record(fields, expected_rank=len(paths) + 1))

    if header_fields is None:
        raise VivadoTimingExportError(
            f"Missing {PATH_GROUP_SEED_POOL_RECORD_PREFIX} record in Vivado output"
        )
    return _parse_seed_pool_header(header_fields, tuple(paths))


def _parse_timing_truth_header(
    fields: dict[str, str],
    *,
    summary_fields: dict[str, str] | None,
    paths: tuple[TimingTruthSeedPathRecord, ...],
) -> VivadoTimingTruthSnapshot:
    _validate_header_common(fields, expected_source=TIMING_TRUTH_SOURCE)
    setup = _require_bool(fields, "setup")
    if not setup:
        raise VivadoTimingExportError("Timing-truth snapshot must be setup analysis")
    queried_path_count = _non_negative_int_field(fields, "queried_path_count")
    failing_path_count = _non_negative_int_field(fields, "failing_path_count")
    if queried_path_count != len(paths):
        raise VivadoTimingExportError(
            "Timing-truth queried path count mismatch: "
            f"header={queried_path_count} parsed={len(paths)}"
        )
    if queried_path_count < failing_path_count:
        raise VivadoTimingExportError("queried_path_count must be >= failing_path_count")
    include_summary = _require_bool(fields, "include_timing_summary")
    clock_period_ns = _require_float(fields, "clock_period_ns")
    if clock_period_ns <= 0.0:
        raise VivadoTimingExportError("clock_period_ns must be positive")
    summary = None
    if summary_fields is not None:
        summary = _parse_timing_summary(summary_fields)
        if summary.target_clock != _require_field(fields, "target_clock"):
            raise VivadoTimingExportError("Timing summary target_clock mismatch")
        if abs(summary.clock_period_ns - clock_period_ns) > 0.000001:
            raise VivadoTimingExportError("Timing summary clock_period_ns mismatch")
    if include_summary and summary is None:
        raise VivadoTimingExportError("Timing summary was requested but not emitted")
    timing_path_max_ordered_pins = _positive_int_field(
        fields,
        "timing_path_max_ordered_pins",
    )
    _verify_minimal_seed_path_limits_match_header(paths, timing_path_max_ordered_pins)
    _verify_seed_pool_slack_order(paths)
    return VivadoTimingTruthSnapshot(
        target_clock=_require_field(fields, "target_clock"),
        query_mode=_require_field(fields, "mode"),
        query_strategy=fields.get("strategy") or SEED_POOL_STRATEGY_UNIQUE,
        setup=setup,
        max_paths_requested=_positive_int_field(fields, "max_paths_requested"),
        nworst_requested=_positive_int_field(fields, "nworst_requested"),
        unique_pins=_require_bool(fields, "unique_pins"),
        sort_by=_require_field(fields, "sort_by"),
        slack_lesser_than=_optional_float(fields, "slack_lesser_than"),
        slack_filter_applied_in=_require_field(fields, "slack_filter_applied_in"),
        no_report_unconstrained=_require_bool(fields, "no_report_unconstrained"),
        timing_path_max_ordered_pins=timing_path_max_ordered_pins,
        queried_path_count=queried_path_count,
        failing_path_count=failing_path_count,
        filtered_non_failing_path_count=_non_negative_int_field(
            fields,
            "filtered_non_failing_path_count",
        ),
        clock_period_ns=clock_period_ns,
        include_timing_summary=include_summary,
        timing_summary=summary,
        paths=paths,
    )


def _parse_seed_pool_header(
    fields: dict[str, str],
    paths: tuple[VivadoPathGroupSeedRecord, ...],
) -> VivadoPathGroupSeedPoolExport:
    _validate_header_common(fields, expected_source=TIMING_TRUTH_SOURCE)
    setup = _require_bool(fields, "setup")
    if not setup:
        raise VivadoTimingExportError("Path-group seed-pool export must be setup analysis")
    _validate_seed_query(fields)
    queried_path_count = _non_negative_int_field(fields, "queried_path_count")
    failing_path_count = _non_negative_int_field(fields, "failing_path_count")
    filtered = _non_negative_int_field(fields, "filtered_non_failing_path_count")
    if queried_path_count != len(paths):
        raise VivadoTimingExportError(
            "Path-group seed-pool queried path count mismatch: "
            f"header={queried_path_count} parsed={len(paths)}"
        )
    if queried_path_count < failing_path_count:
        raise VivadoTimingExportError("queried_path_count must be >= failing_path_count")
    if filtered > queried_path_count:
        raise VivadoTimingExportError("filtered_non_failing_path_count too large")
    timing_path_max_ordered_pins = _positive_int_field(
        fields,
        "timing_path_max_ordered_pins",
    )
    _verify_minimal_seed_path_limits_match_header(paths, timing_path_max_ordered_pins)
    _verify_seed_pool_slack_order(paths)
    return VivadoPathGroupSeedPoolExport(
        target_clock=_require_field(fields, "target_clock"),
        query_mode=_require_field(fields, "mode"),
        query_strategy=fields.get("strategy") or SEED_POOL_STRATEGY_UNIQUE,
        setup=setup,
        max_paths_requested=_positive_int_field(fields, "max_paths_requested"),
        nworst_requested=_positive_int_field(fields, "nworst_requested"),
        unique_pins=_require_bool(fields, "unique_pins"),
        sort_by=_require_field(fields, "sort_by"),
        slack_lesser_than=_optional_float(fields, "slack_lesser_than"),
        slack_filter_applied_in=_require_field(fields, "slack_filter_applied_in"),
        no_report_unconstrained=_require_bool(fields, "no_report_unconstrained"),
        timing_path_max_ordered_pins=timing_path_max_ordered_pins,
        queried_path_count=queried_path_count,
        failing_path_count=failing_path_count,
        filtered_non_failing_path_count=filtered,
        paths=paths,
    )


def _validate_header_common(
    fields: dict[str, str],
    *,
    expected_source: str,
) -> None:
    schema_version = _require_int(fields, "schema_version")
    if schema_version != TCL_RECORD_SCHEMA_VERSION:
        raise VivadoTimingExportError(
            f"Unexpected Tcl timing schema_version: {schema_version}"
        )
    status = _require_field(fields, "status")
    if status != "ok":
        raise VivadoTimingExportError(f"Vivado timing export status was not ok: {status}")
    source = _require_field(fields, "source")
    if source != expected_source:
        raise VivadoTimingExportError(f"Unexpected Vivado timing source: {source}")


def _validate_seed_query(fields: Mapping[str, str]) -> None:
    checks = {
        "sort_by": _require_field(fields, "sort_by") == "slack",
        "slack_filter_applied_in": _require_field(fields, "slack_filter_applied_in")
        in {"vivado", "python", "none"},
        "no_report_unconstrained": _require_bool(fields, "no_report_unconstrained")
        is True,
    }
    for field, ok in checks.items():
        if not ok:
            raise VivadoTimingExportError(f"Invalid seed-pool query metadata: {field}")
    slack_lesser_than = _optional_float(fields, "slack_lesser_than")
    if _require_field(fields, "slack_filter_applied_in") == "vivado":
        if slack_lesser_than is None or slack_lesser_than != 0.0:
            raise VivadoTimingExportError("Vivado seed-pool filter must use slack < 0.0")
    if _require_field(fields, "slack_filter_applied_in") == "none" and slack_lesser_than is not None:
        raise VivadoTimingExportError("Unfiltered seed-pool query must not report slack_lesser_than")


def _parse_timing_truth_path(
    fields: dict[str, str],
    *,
    expected_rank: int,
) -> TimingTruthSeedPathRecord:
    _validate_path_schema(fields, expected_rank=expected_rank)
    path_id = fields.get("path_id") or f"timing_path_{expected_rank:04d}"
    record = TimingTruthSeedPathRecord(
        path_rank=expected_rank,
        path_id=_require_field({"path_id": path_id}, "path_id"),
        slack_ns=_require_float(fields, "slack_ns"),
        requirement_ns=_require_float(fields, "requirement_ns"),
        datapath_delay_ns=_require_float(fields, "datapath_delay_ns"),
        net_delay_ns=_require_float(fields, "net_delay_ns"),
        logic_delay_ns=_require_float(fields, "logic_delay_ns"),
        net_delay_percent=_require_float(fields, "net_delay_percent"),
        logic_delay_percent=_require_float(fields, "logic_delay_percent"),
        logic_levels=_non_negative_int_field(fields, "logic_levels"),
        setup_clock_skew_ns=_require_float(fields, "setup_clock_skew_ns"),
        original_vivado_clock_group=_require_field(
            fields,
            "original_vivado_clock_group",
        ),
        timing_startpoint_pin=_parse_single_name(
            _require_field(fields, "timing_startpoint_pin"),
            "timing_startpoint_pin",
        ),
        timing_endpoint_pin=_parse_single_name(
            _require_field(fields, "timing_endpoint_pin"),
            "timing_endpoint_pin",
        ),
        ordered_pins=_require_non_empty_names(fields, "ordered_pins"),
    )
    _validate_path_record(record)
    return record


def _parse_seed_pool_path_record(
    fields: dict[str, str],
    *,
    expected_rank: int,
) -> VivadoPathGroupSeedRecord:
    timing_record = _parse_timing_truth_path(fields, expected_rank=expected_rank)
    return _seed_record_from_timing_path(timing_record)


def _seed_record_from_timing_path(path: TimingTruthSeedPathRecord) -> VivadoPathGroupSeedRecord:
    return VivadoPathGroupSeedRecord(
        path_rank=path.path_rank,
        slack_ns=path.slack_ns,
        requirement_ns=path.requirement_ns,
        datapath_delay_ns=path.datapath_delay_ns,
        net_delay_ns=path.net_delay_ns,
        logic_delay_ns=path.logic_delay_ns,
        net_delay_percent=path.net_delay_percent,
        logic_delay_percent=path.logic_delay_percent,
        logic_levels=path.logic_levels,
        setup_clock_skew_ns=path.setup_clock_skew_ns,
        original_vivado_clock_group=path.original_vivado_clock_group,
        timing_startpoint_pin=path.timing_startpoint_pin,
        timing_endpoint_pin=path.timing_endpoint_pin,
        ordered_pins=path.ordered_pins,
    )


def _validate_path_schema(fields: Mapping[str, str], *, expected_rank: int) -> None:
    schema_version = _require_int(fields, "schema_version")
    if schema_version != TCL_RECORD_SCHEMA_VERSION:
        raise VivadoTimingExportError(
            f"Unexpected timing path schema_version: {schema_version}"
        )
    path_rank = _positive_int_field(fields, "path_rank")
    if path_rank != expected_rank:
        raise VivadoTimingExportError(
            f"Timing path rank mismatch: expected {expected_rank}, got {path_rank}"
        )


def _validate_path_record(path: TimingTruthSeedPathRecord | VivadoPathGroupSeedRecord) -> None:
    if path.datapath_delay_ns <= 0.0:
        raise VivadoTimingExportError("datapath_delay_ns must be positive")
    if path.net_delay_ns < 0.0 or path.logic_delay_ns < 0.0:
        raise VivadoTimingExportError("delay components must be non-negative")
    _verify_delay_percent(
        reported=path.net_delay_percent,
        delay_ns=path.net_delay_ns,
        datapath_delay_ns=path.datapath_delay_ns,
        field="net_delay_percent",
    )
    _verify_delay_percent(
        reported=path.logic_delay_percent,
        delay_ns=path.logic_delay_ns,
        datapath_delay_ns=path.datapath_delay_ns,
        field="logic_delay_percent",
    )


def _parse_timing_summary(fields: dict[str, str]) -> TimingTruthSummary:
    _validate_header_common(fields, expected_source="Vivado report_timing_summary")
    clock_period_ns = _require_float(fields, "clock_period_ns")
    if clock_period_ns <= 0.0:
        raise VivadoTimingExportError("clock_period_ns must be positive")
    return TimingTruthSummary(
        target_clock=_require_field(fields, "target_clock"),
        clock_period_ns=clock_period_ns,
        setup_wns_ns=_require_float(fields, "setup_wns_ns"),
        setup_tns_ns=_require_float(fields, "setup_tns_ns"),
        setup_num_failing_endpoints=_non_negative_int_field(
            fields,
            "setup_num_failing_endpoints",
        ),
        hold_whs_ns=_require_float(fields, "hold_whs_ns"),
        hold_ths_ns=_require_float(fields, "hold_ths_ns"),
        hold_num_failing_endpoints=_non_negative_int_field(
            fields,
            "hold_num_failing_endpoints",
        ),
    )


def _verify_minimal_seed_path_limits_match_header(
    paths: Sequence[TimingTruthSeedPathRecord | VivadoPathGroupSeedRecord],
    max_ordered_pins: int,
) -> None:
    for path in paths:
        if len(path.ordered_pins) > max_ordered_pins:
            raise VivadoTimingExportError(
                f"Path rank {path.path_rank} ordered_pins exceeds timing export header"
            )


def _verify_seed_pool_slack_order(
    paths: Sequence[TimingTruthSeedPathRecord | VivadoPathGroupSeedRecord],
) -> None:
    previous: float | None = None
    for path in paths:
        _validate_path_record(path)
        if previous is not None and path.slack_ns < previous:
            raise VivadoTimingExportError("Seed paths are not ordered by slack")
        previous = path.slack_ns


def _verify_delay_percent(
    *,
    reported: float,
    delay_ns: float,
    datapath_delay_ns: float,
    field: str,
) -> None:
    expected = 100.0 * delay_ns / datapath_delay_ns
    if abs(reported - expected) > DELAY_PERCENT_TOLERANCE:
        raise VivadoTimingExportError(
            f"{field} mismatch: reported={reported} expected={expected}"
        )


def _parse_status_line(line: str, prefix: str) -> dict[str, str]:
    parts = line.strip().split()
    if not parts or parts[0] != prefix:
        raise VivadoTimingExportError(f"Expected prefix {prefix!r}: {line!r}")
    fields: dict[str, str] = {}
    for token in parts[1:]:
        if "=" not in token:
            raise VivadoTimingExportError(f"Malformed key=value token {token!r}")
        key, encoded_value = token.split("=", 1)
        if not key:
            raise VivadoTimingExportError(f"Empty key in line: {line!r}")
        if key in fields:
            raise VivadoTimingExportError(f"Duplicate key {key!r} in line: {line!r}")
        fields[key] = _decode_status_value(encoded_value)
    return fields


def _decode_status_value(value: str) -> str:
    decoded: list[str] = []
    index = 0
    while index < len(value):
        character = value[index]
        if character != "%":
            decoded.append(character)
            index += 1
            continue
        if index + 2 >= len(value):
            raise VivadoTimingExportError(f"Malformed percent escape in value: {value!r}")
        hex_text = value[index + 1 : index + 3]
        try:
            decoded.append(chr(int(hex_text, 16)))
        except ValueError as exc:
            raise VivadoTimingExportError(
                f"Malformed percent escape %{hex_text} in value: {value!r}"
            ) from exc
        index += 3
    return "".join(decoded)


def _require_field(fields: Mapping[str, str], key: str) -> str:
    value = fields.get(key)
    if value is None or value == "":
        raise VivadoTimingExportError(f"Missing required field: {key}")
    return value


def _require_float(fields: Mapping[str, str], key: str) -> float:
    value = _require_field(fields, key)
    try:
        result = float(value)
    except ValueError as exc:
        raise VivadoTimingExportError(f"Invalid float field {key!r}: {value!r}") from exc
    if not math.isfinite(result):
        raise VivadoTimingExportError(f"Non-finite float field {key!r}: {value!r}")
    return result


def _optional_float(fields: Mapping[str, str], key: str) -> float | None:
    value = fields.get(key)
    if value is None or value in ("", "-"):
        return None
    try:
        result = float(value)
    except ValueError as exc:
        raise VivadoTimingExportError(f"Invalid float field {key!r}: {value!r}") from exc
    if not math.isfinite(result):
        raise VivadoTimingExportError(f"Non-finite float field {key!r}: {value!r}")
    return result


def _require_int(fields: Mapping[str, str], key: str) -> int:
    value = _require_field(fields, key)
    try:
        return int(value)
    except ValueError as exc:
        raise VivadoTimingExportError(f"Invalid integer field {key!r}: {value!r}") from exc


def _non_negative_int_field(fields: Mapping[str, str], key: str) -> int:
    result = _require_int(fields, key)
    if result < 0:
        raise VivadoTimingExportError(f"{key} must be non-negative")
    return result


def _positive_int_field(fields: Mapping[str, str], key: str) -> int:
    result = _require_int(fields, key)
    if result < 1:
        raise VivadoTimingExportError(f"{key} must be positive")
    return result


def _require_bool(fields: Mapping[str, str], key: str) -> bool:
    value = _require_field(fields, key).lower()
    if value == "true":
        return True
    if value == "false":
        return False
    raise VivadoTimingExportError(f"Invalid boolean field {key!r}: {fields.get(key)!r}")


def _parse_name_list(value: str) -> tuple[str, ...]:
    if value in ("", "-"):
        return ()
    names: list[str] = []
    current: list[str] = []
    escaping = False
    for character in value:
        if escaping:
            if character == "p":
                current.append("|")
            elif character == "s":
                current.append(" ")
            else:
                current.append(character)
            escaping = False
        elif character == "\\":
            escaping = True
        elif character == "|":
            names.append("".join(current))
            current = []
        else:
            current.append(character)
    if escaping:
        current.append("\\")
    names.append("".join(current))
    return tuple(name for name in names if name)


def _parse_single_name(value: str, field_name: str) -> str:
    names = _parse_name_list(value)
    if len(names) != 1:
        raise VivadoTimingExportError(
            f"Expected exactly one escaped name in {field_name}: {value!r}"
        )
    return names[0]


def _require_non_empty_names(fields: Mapping[str, str], key: str) -> tuple[str, ...]:
    names = _parse_name_list(_require_field(fields, key))
    if not names:
        raise VivadoTimingExportError(f"{key} must contain at least one name")
    return names
