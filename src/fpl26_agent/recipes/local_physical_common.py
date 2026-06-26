from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, is_dataclass
from pathlib import Path
from typing import Any

from fpl26_agent.config import repo_root
from fpl26_agent.recipes.physopt_directive import (
    PHYSOPT_ACCEPTED_DIRECTIVE_NAMES,
    PHYSOPT_COMPREHENSIVE_DIRECTIVE,
    PHYSOPT_COMPREHENSIVE_OPTION_ARGS,
)
from fpl26_agent.sessions.vivado_session import tcl_word


LOCAL_REPLACE_CELL_SCOPES = ("comb_only", "comb_plus_local_ffs")
LOCAL_REPLACE_SCOPE_PROFILES = ("compact", "normal", "wide_halo")
LOCAL_REPLACE_PROFILE_LIMITS: dict[str, dict[str, dict[str, int]]] = {
    "comb_only": {
        "compact": {
            "max_accepted_sites": 2,
            "route_halo_tiles": 0,
            "max_move_cells": 12,
            "max_ripup_nets": 48,
            "max_net_loads": 64,
        },
        "normal": {
            "max_accepted_sites": 4,
            "route_halo_tiles": 1,
            "max_move_cells": 24,
            "max_ripup_nets": 96,
            "max_net_loads": 64,
        },
        "wide_halo": {
            "max_accepted_sites": 6,
            "route_halo_tiles": 1,
            "max_move_cells": 40,
            "max_ripup_nets": 160,
            "max_net_loads": 64,
        },
    },
    "comb_plus_local_ffs": {
        "compact": {
            "max_accepted_sites": 1,
            "route_halo_tiles": 0,
            "max_move_cells": 8,
            "max_ripup_nets": 48,
            "max_net_loads": 64,
        },
        "normal": {
            "max_accepted_sites": 2,
            "route_halo_tiles": 1,
            "max_move_cells": 16,
            "max_ripup_nets": 96,
            "max_net_loads": 64,
        },
        "wide_halo": {
            "max_accepted_sites": 4,
            "route_halo_tiles": 1,
            "max_move_cells": 32,
            "max_ripup_nets": 160,
            "max_net_loads": 64,
        },
    },
}

CUSTOM_PLACEMENT_DIRECTIVES = (
    "Default",
    "ExtraTimingOpt",
    "ExtraNetDelay_low",
    "ExtraNetDelay_medium",
    "AltSpreadLogic_low",
    "Explore",
)
CUSTOM_ROUTE_MODES = (
    "selected_nets_delay",
    "full_default",
    "full_no_timing_relaxation",
    "full_higher_delay_cost",
    "full_explore",
)
CUSTOM_FULL_ROUTE_MODES = (
    "full_default",
    "full_no_timing_relaxation",
    "full_higher_delay_cost",
    "full_explore",
)
LOCAL_PLACEMENT_DIRECTIVES = CUSTOM_PLACEMENT_DIRECTIVES
LOCAL_ROUTE_MODES = CUSTOM_FULL_ROUTE_MODES
HARDBLOCK_NEIGHBOUR_SCOPE_PROFILES = (
    "compact_interface",
    "normal_interface",
    "wide_interface",
)
HARDBLOCK_NEIGHBOUR_PROFILE_LIMITS: dict[str, dict[str, int]] = {
    "compact_interface": {
        "max_accepted_sites": 4,
        "route_halo_tiles": 0,
        "max_move_cells": 32,
        "max_ripup_nets": 128,
        "max_net_loads": 128,
    },
    "normal_interface": {
        "max_accepted_sites": 8,
        "route_halo_tiles": 1,
        "max_move_cells": 96,
        "max_ripup_nets": 320,
        "max_net_loads": 128,
    },
    "wide_interface": {
        "max_accepted_sites": 16,
        "route_halo_tiles": 1,
        "max_move_cells": 160,
        "max_ripup_nets": 640,
        "max_net_loads": 128,
    },
}
HARDBLOCK_NEIGHBOUR_PLACEMENT_DIRECTIVES = CUSTOM_PLACEMENT_DIRECTIVES
HARDBLOCK_NEIGHBOUR_ROUTE_MODES = CUSTOM_FULL_ROUTE_MODES
TARGET_GROUP_ID_RE = re.compile(r"^(?:pg_[0-9a-f]{10}(?:[0-9a-f]{2})?|PG_AUTO_[0-9]+)$")
LOCAL_REPLACE_RECORD_RE = re.compile(r"^(FPL26_LOCAL_REPLACE_[A-Z_]+)\s+(.*)$")
RIPUP_ROUTE_REPAIR_RECORD_RE = re.compile(r"^(FPL26_RIPUP_ROUTE_REPAIR_[A-Z_]+)\s+(.*)$")
FOLLOWUP_MAX_LOCAL_FMAX_LOSS_FIELD = "max_local_fmax_loss_mhz"
FOLLOWUP_REQUIRED_LOCAL_DELTA_FIELD = "required_local_delta_fmax_mhz_at_least"
FOLLOWUP_LEGACY_LOCAL_DELTA_FIELD = "run_if_local_fmax_delta_mhz_at_least"


@dataclass(frozen=True)
class CustomRecipeFollowup:
    directive: str
    max_local_fmax_loss_mhz: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "directive": self.directive,
            FOLLOWUP_MAX_LOCAL_FMAX_LOSS_FIELD: self.max_local_fmax_loss_mhz,
        }


@dataclass(frozen=True)
class CustomRecipeFollowupOutcome:
    local_delta_fmax_mhz: float | None
    followup_ran: bool
    followup_metrics: Mapping[str, Any] | None


def resolve_target_group_ids(snapshot_source: Any, target: Mapping[str, Any]) -> tuple[str, ...]:
    snapshot = _candidate_snapshot(snapshot_source)
    mode = target.get("mode")
    if mode == "most_critical_group":
        group_id = snapshot.get("current_most_critical_group_id")
        if not isinstance(group_id, str) or not group_id:
            raise ValueError("missing_most_critical_group")
        return (group_id,)
    if mode == "groups":
        group_ids = target.get("group_ids")
        if not isinstance(group_ids, Sequence) or isinstance(group_ids, (str, bytes, bytearray)):
            raise ValueError("invalid_target_group_ids")
        normalized = tuple(str(value) for value in group_ids if isinstance(value, str) and value)
        if not normalized:
            raise ValueError("invalid_target_group_ids")
        available = candidate_group_ids(snapshot)
        missing = [group_id for group_id in normalized if group_id not in available]
        if missing:
            raise ValueError("unknown_target_group_id")
        return normalized
    raise ValueError("unsupported_target_mode")


def candidate_group_ids(snapshot_source: Any) -> set[str]:
    snapshot = _candidate_snapshot(snapshot_source)
    groups = snapshot.get("candidate_path_groups")
    result: set[str] = set()
    if isinstance(groups, Sequence) and not isinstance(groups, (str, bytes, bytearray)):
        for group in groups:
            if isinstance(group, Mapping) and isinstance(group.get("candidate_group_id"), str):
                result.add(group["candidate_group_id"])
    return result


def extract_scope_seeds(feature_result: Any, target_groups: Sequence[str], seed_limit: int = 256) -> dict[str, Any]:
    target_set = set(target_groups)
    payloads = [
        _json_ready(getattr(feature_result, "rapidwright_enrichment_report", None)),
        _json_ready(getattr(feature_result, "rapidwright_mapping_report", None)),
        _json_ready(getattr(feature_result, "path_group_clustering", None)),
        _json_ready(getattr(feature_result, "feature_snapshot", None)),
    ]
    group_objects: list[Any] = []
    for payload in payloads:
        group_objects.extend(_objects_for_groups(payload, target_set))
    cells: list[str] = []
    nets: list[str] = []
    for obj in group_objects:
        _collect_seed_names(obj, cells=cells, nets=nets)
    return {
        "seed_source": "feature_extraction_rapidwright_enrichment",
        "target_groups": list(target_groups),
        "cell_names": _dedupe(cells, seed_limit),
        "net_names": _dedupe(nets, seed_limit),
        "raw_group_object_count": len(group_objects),
        "seed_limit": int(seed_limit),
    }


def write_scope_name_file(path: Path, values: Sequence[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(str(value) for value in values) + "\n", encoding="utf-8")
    return path


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_json_ready(value), indent=2, sort_keys=True), encoding="utf-8")


def normalize_custom_followup(
    value: Any,
    *,
    default_max_local_fmax_loss_mhz: float,
    error_prefix: str,
) -> CustomRecipeFollowup | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ValueError(f"invalid_{error_prefix}_followup")
    directive = value.get("directive")
    if not isinstance(directive, str) or directive not in PHYSOPT_ACCEPTED_DIRECTIVE_NAMES:
        raise ValueError(f"invalid_{error_prefix}_followup_directive")
    loss = value.get(FOLLOWUP_MAX_LOCAL_FMAX_LOSS_FIELD)
    if loss is None:
        legacy_threshold = value.get(
            FOLLOWUP_REQUIRED_LOCAL_DELTA_FIELD,
            value.get(FOLLOWUP_LEGACY_LOCAL_DELTA_FIELD, None),
        )
        if isinstance(legacy_threshold, (int, float)) and not isinstance(legacy_threshold, bool):
            loss = max(0.0, -float(legacy_threshold))
        else:
            loss = default_max_local_fmax_loss_mhz
    if not isinstance(loss, (int, float)) or isinstance(loss, bool) or float(loss) < 0.0:
        raise ValueError(f"invalid_{error_prefix}_followup_threshold")
    return CustomRecipeFollowup(
        directive=directive,
        max_local_fmax_loss_mhz=float(loss),
    )


def run_custom_followup_if_allowed(
    *,
    request: Any,
    followup: CustomRecipeFollowup | None,
    local_metrics: Mapping[str, Any],
    artifact_dir: Path,
    timeout_sec: int | float | None = None,
) -> CustomRecipeFollowupOutcome:
    local_delta = _local_delta_fmax_mhz(request=request, local_metrics=local_metrics)
    if followup is None:
        return CustomRecipeFollowupOutcome(
            local_delta_fmax_mhz=local_delta,
            followup_ran=False,
            followup_metrics=None,
        )
    max_loss = followup.max_local_fmax_loss_mhz
    if local_delta is None:
        raise RuntimeError(
            "custom_followup_local_delta_unknown: "
            f"max_local_fmax_loss_mhz={max_loss:.6f} "
            f"followup_directive={followup.directive}"
        )
    if local_delta >= 0.0:
        return CustomRecipeFollowupOutcome(
            local_delta_fmax_mhz=local_delta,
            followup_ran=False,
            followup_metrics=None,
        )
    if local_delta < -max_loss:
        observed = "unknown" if local_delta is None else f"{local_delta:.6f}"
        raise RuntimeError(
            "custom_followup_local_loss_too_large: "
            f"observed_local_delta_fmax_mhz={observed} "
            f"max_local_fmax_loss_mhz={max_loss:.6f} "
            f"followup_directive={followup.directive}"
        )
    physopt_run = _run_followup_physopt(
        request=request,
        directive=followup.directive,
        artifact_dir=artifact_dir,
        timeout_sec=timeout_sec,
    )
    followup_metrics = asdict(request.vivado_session.query_contest_clock(request.contest_clock))
    write_json(artifact_dir / "followup_physopt.json", _physopt_run_dict(physopt_run))
    return CustomRecipeFollowupOutcome(
        local_delta_fmax_mhz=local_delta,
        followup_ran=True,
        followup_metrics=followup_metrics,
    )


def parse_local_replace_records(stdout: str) -> dict[str, list[dict[str, str]]]:
    records: dict[str, list[dict[str, str]]] = {}
    for line in stdout.splitlines():
        match = LOCAL_REPLACE_RECORD_RE.match(line.strip())
        if not match:
            continue
        name, payload = match.groups()
        records.setdefault(name, []).append(_parse_record_fields(payload))
    return records


def parse_ripup_route_repair_records(stdout: str) -> dict[str, list[dict[str, str]]]:
    records: dict[str, list[dict[str, str]]] = {}
    for line in stdout.splitlines():
        match = RIPUP_ROUTE_REPAIR_RECORD_RE.match(line.strip())
        if not match:
            continue
        name, payload = match.groups()
        records.setdefault(name, []).append(_parse_record_fields(payload))
    return records


def run_ripup_route_repair(
    *,
    vivado_session: Any,
    route_mode: str,
    net_names: Sequence[str],
    timeout_sec: int | float | None = None,
) -> str:
    script = "\n".join(
        [
            f"source {tcl_word(repo_root() / 'tcl' / 'ripup_route_repair.tcl')}",
            (
                "fpl26_ripup_route_repair "
                f"{tcl_word(route_mode)} "
                f"{_tcl_list_word(net_names)}"
            ),
        ]
    )
    stdout = vivado_session.run_tcl(
        script,
        timeout_sec=timeout_sec,
        operation="ripup_route_repair",
    ).stdout
    records = parse_ripup_route_repair_records(stdout)
    done = records.get("FPL26_RIPUP_ROUTE_REPAIR_DONE", [])
    if not done or done[-1].get("status") != "ok":
        raise RuntimeError("ripup_route_repair_tcl_failed")
    return stdout


def apply_local_replace_tcl(
    *,
    vivado_session: Any,
    artifact_dir: Path,
    contest_clock: str,
    move_cells_file: Path,
    ripup_nets_file: Path,
    max_move_cells: int,
    max_ripup_nets: int,
    placement_directive: str,
    route_mode: str,
    timeout_sec: int | float | None = None,
) -> str:
    script = "\n".join(
        [
            f"source {tcl_word(repo_root() / 'tcl' / 'local_replace.tcl')}",
            (
                "fpl26_local_replace_apply_scope "
                f"{tcl_word(artifact_dir)} "
                f"{tcl_word(contest_clock)} "
                f"{tcl_word(move_cells_file)} "
                f"{tcl_word(ripup_nets_file)} "
                f"{int(max_move_cells)} "
                f"{int(max_ripup_nets)} "
                f"{tcl_word(placement_directive)} "
                f"{tcl_word(route_mode)}"
            ),
        ]
    )
    stdout = vivado_session.run_tcl(
        script,
        timeout_sec=timeout_sec,
        operation="local_replace",
    ).stdout
    records = parse_local_replace_records(stdout)
    done = records.get("FPL26_LOCAL_REPLACE_DONE", [])
    if not done or done[-1].get("status") != "ok":
        raise RuntimeError("local_replace_tcl_failed")
    return stdout


def _local_delta_fmax_mhz(*, request: Any, local_metrics: Mapping[str, Any]) -> float | None:
    before_metric = getattr(request.snapshot, "metrics", None)
    before_fmax = getattr(before_metric, "fmax_mhz", None)
    local_fmax = local_metrics.get("fmax_mhz") if isinstance(local_metrics, Mapping) else None
    if before_fmax is None or local_fmax is None:
        return None
    return float(local_fmax) - float(before_fmax)


def _run_followup_physopt(
    *,
    request: Any,
    directive: str,
    artifact_dir: Path,
    timeout_sec: int | float | None = None,
) -> Any:
    if directive == PHYSOPT_COMPREHENSIVE_DIRECTIVE:
        return request.vivado_session.run_physopt_design(
            preset_name=request.action_id,
            physopt_directive=directive,
            physopt_mode="physopt_design",
            physopt_options=PHYSOPT_COMPREHENSIVE_OPTION_ARGS,
            path_group_names=(),
            target_candidate_group_ids=(),
            group_path_commands=(),
            cleanup_group_path_commands=(),
            temporary_timing_constraint=None,
            report_dir=artifact_dir / "followup_reports",
            timeout_sec=timeout_sec,
        )
    return request.vivado_session.run_physopt_directive_design(
        preset_name=request.action_id,
        directive=directive,
        temporary_timing_constraint=None,
        report_dir=artifact_dir / "followup_reports",
        timeout_sec=timeout_sec,
    )


def _physopt_run_dict(physopt_run: Any) -> dict[str, Any]:
    if hasattr(physopt_run, "to_dict") and callable(physopt_run.to_dict):
        value = physopt_run.to_dict()
        if isinstance(value, Mapping):
            return dict(value)
    if is_dataclass(physopt_run) and not isinstance(physopt_run, type):
        value = asdict(physopt_run)
        if isinstance(value, Mapping):
            return dict(value)
    result: dict[str, Any] = {}
    for name in ("reports", "stdout", "cleanup_succeeded"):
        if hasattr(physopt_run, name):
            result[name] = getattr(physopt_run, name)
    if not result:
        result["repr"] = repr(physopt_run)
    return result


def _candidate_snapshot(snapshot_source: Any) -> Mapping[str, Any]:
    value = getattr(snapshot_source, "feature_snapshot", snapshot_source)
    if hasattr(value, "candidate_path_group_snapshot"):
        snapshot = value.candidate_path_group_snapshot
    elif isinstance(value, Mapping):
        snapshot = value.get("candidate_path_group_snapshot", value)
    else:
        snapshot = None
    if not isinstance(snapshot, Mapping):
        raise ValueError("invalid_candidate_path_group_snapshot")
    return snapshot


def _objects_for_groups(value: Any, target_groups: set[str]) -> list[Any]:
    result: list[Any] = []
    if isinstance(value, Mapping):
        group_id = value.get("candidate_group_id") or value.get("group_id")
        if isinstance(group_id, str) and group_id in target_groups:
            result.append(value)
        for item in value.values():
            result.extend(_objects_for_groups(item, target_groups))
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for item in value:
            result.extend(_objects_for_groups(item, target_groups))
    return result


def _collect_seed_names(value: Any, *, cells: list[str], nets: list[str]) -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            lowered = str(key).lower()
            if _cell_key(lowered):
                _collect_strings(item, cells)
            if _net_key(lowered):
                _collect_strings(item, nets)
            _collect_seed_names(item, cells=cells, nets=nets)
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for item in value:
            _collect_seed_names(item, cells=cells, nets=nets)


def _cell_key(key: str) -> bool:
    return "cell" in key and not any(
        token in key
        for token in ("count", "fraction", "percent", "type", "ref", "bbox", "mix", "schema")
    )


def _net_key(key: str) -> bool:
    return "net" in key and not any(
        token in key
        for token in ("delay", "percent", "count", "fraction", "utilization", "schema")
    )


def _collect_strings(value: Any, output: list[str]) -> None:
    if isinstance(value, str):
        if value and not value.startswith("<"):
            output.append(value)
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for item in value:
            _collect_strings(item, output)
    elif isinstance(value, Mapping):
        for item in value.values():
            _collect_strings(item, output)


def _dedupe(values: Sequence[str], limit: int) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        text = str(value).strip()
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
        if len(result) >= limit:
            break
    return result


def _parse_record_fields(payload: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for token in payload.split():
        if "=" not in token:
            continue
        key, value = token.split("=", 1)
        fields[key] = _unescape_value(value)
    return fields


def _unescape_value(value: str) -> str:
    def repl(match: re.Match[str]) -> str:
        return chr(int(match.group(1), 16))

    return re.sub(r"%([0-9A-Fa-f]{2})", repl, value)


def _tcl_list_word(values: Sequence[str]) -> str:
    return "[list " + " ".join(tcl_word(str(value)) for value in values) + "]"


def _json_ready(value: Any) -> Any:
    if hasattr(value, "to_dict") and callable(value.to_dict):
        return value.to_dict()
    if is_dataclass(value) and not isinstance(value, type):
        return _json_ready(asdict(value))
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_json_ready(item) for item in value]
    return value
