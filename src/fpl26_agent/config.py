from __future__ import annotations

import math
import os
import sysconfig
from copy import deepcopy
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Mapping

import yaml

ThreadBudgetSetting = int | Literal["auto"]


@dataclass(frozen=True)
class PathConfig:
    output_root: Path
    scratch_root: Path
    artifact_root: Path
    log_root: Path
    official_output_name: str
    scratch_prefix: str


@dataclass(frozen=True)
class ResourceConfig:
    logical_cores: ThreadBudgetSetting
    reserve_cores: int


@dataclass(frozen=True)
class VivadoConfig:
    executable: str
    startup_timeout_sec: int
    command_timeout_sec: int
    max_threads: ThreadBudgetSetting


@dataclass(frozen=True)
class RwWorkerConfig:
    java_executable: str
    classpath: tuple[Path, ...]
    jvm_args: tuple[str, ...]
    main_class: str
    startup_timeout_sec: int
    request_timeout_sec: int
    checkpoint_timeout_sec: int
    feature_timeout_sec: int


@dataclass(frozen=True)
class DesignScaleThresholds:
    small_lut_ff_max: int
    medium_lut_ff_max: int
    large_lut_ff_max: int

    def to_dict(self) -> dict[str, int]:
        return {
            "small_lut_ff_max": self.small_lut_ff_max,
            "medium_lut_ff_max": self.medium_lut_ff_max,
            "large_lut_ff_max": self.large_lut_ff_max,
        }


@dataclass(frozen=True)
class FeatureExtractionConfig:
    critical_path_count: int
    detour_top_n: int
    high_fanout_min: int
    route_fragility_detour_ratio_min: float
    site_headroom_margin_tiles: int
    design_scale: DesignScaleThresholds

    def to_dict(self) -> dict[str, int | float | dict[str, int]]:
        return {
            "critical_path_count": self.critical_path_count,
            "detour_top_n": self.detour_top_n,
            "high_fanout_min": self.high_fanout_min,
            "route_fragility_detour_ratio_min": self.route_fragility_detour_ratio_min,
            "site_headroom_margin_tiles": self.site_headroom_margin_tiles,
            "design_scale": self.design_scale.to_dict(),
        }


@dataclass(frozen=True)
class PolicyThresholds:
    shared_net_count_top20_min: int
    fanout_cluster_score_min: float
    routing_dominated_net_delay_fraction_min: float
    detour_ratio_min: float
    moderate_spread_tiles_mean_max: float
    near_zero_wns_abs_ns_max: float
    strong_hold_margin_ns_min: float
    weak_pathology_confidence_max: float
    llm_action_score_margin_max: float
    llm_disable_time_remaining_sec: int

    def to_dict(self) -> dict[str, int | float]:
        return {
            "shared_net_count_top20_min": self.shared_net_count_top20_min,
            "fanout_cluster_score_min": self.fanout_cluster_score_min,
            "routing_dominated_net_delay_fraction_min": (
                self.routing_dominated_net_delay_fraction_min
            ),
            "detour_ratio_min": self.detour_ratio_min,
            "moderate_spread_tiles_mean_max": self.moderate_spread_tiles_mean_max,
            "near_zero_wns_abs_ns_max": self.near_zero_wns_abs_ns_max,
            "strong_hold_margin_ns_min": self.strong_hold_margin_ns_min,
            "weak_pathology_confidence_max": self.weak_pathology_confidence_max,
            "llm_action_score_margin_max": self.llm_action_score_margin_max,
            "llm_disable_time_remaining_sec": self.llm_disable_time_remaining_sec,
        }


@dataclass(frozen=True)
class LoggingConfig:
    level: str
    json: bool


@dataclass(frozen=True)
class AgentConfig:
    schema_version: int
    contest_clock: str
    paths: PathConfig
    resources: ResourceConfig
    vivado: VivadoConfig
    rw_worker: RwWorkerConfig
    feature_extraction: FeatureExtractionConfig
    policy: PolicyThresholds
    logging: LoggingConfig
    repo_root: Path
    config_path: Path
    benchmark_id: str | None = None
    benchmark_overrides_path: Path | None = None
    benchmark_override_applied: bool = False


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def default_config_path() -> Path:
    return repo_root() / "configs" / "default.yaml"


def default_benchmark_overrides_path() -> Path:
    return repo_root() / "configs" / "public_benchmarks.yaml"


def load_config(
    config_path: str | Path | None = None,
    *,
    benchmark_id: str | None = None,
    benchmark_overrides_path: str | Path | None = None,
) -> AgentConfig:
    path = Path(config_path) if config_path is not None else default_config_path()
    path = path.expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Config file not found: {path}")

    raw = _load_yaml_mapping(path)
    raw, applied, overrides_path = _apply_benchmark_override(
        raw,
        benchmark_id=benchmark_id,
        override_path=benchmark_overrides_path,
    )
    root = repo_root()

    schema_version = _require_int(raw, "schema_version")
    if schema_version != 1:
        raise ValueError(f"Unsupported config schema_version: {schema_version}")

    contest_clock = _require_nonempty_str(raw, "contest_clock")
    paths_raw = _require_mapping(raw, "paths")
    resources_raw = _optional_mapping(raw, "resources")
    vivado_raw = _require_mapping(raw, "vivado")
    rw_worker_raw = _require_mapping(raw, "rw_worker")
    feature_extraction_raw = _require_mapping(raw, "feature_extraction")
    design_scale_raw = _require_mapping(feature_extraction_raw, "design_scale")
    policy_raw = _require_mapping(raw, "policy")
    logging_raw = _require_mapping(raw, "logging")
    design_scale = _design_scale_thresholds(design_scale_raw)

    return AgentConfig(
        schema_version=schema_version,
        contest_clock=contest_clock,
        paths=PathConfig(
            output_root=_resolve_config_path(paths_raw, "output_root", root),
            scratch_root=_resolve_config_path(paths_raw, "scratch_root", root),
            artifact_root=_resolve_config_path(paths_raw, "artifact_root", root),
            log_root=_resolve_config_path(paths_raw, "log_root", root),
            official_output_name=_require_nonempty_str(paths_raw, "official_output_name"),
            scratch_prefix=_require_nonempty_str(paths_raw, "scratch_prefix"),
        ),
        resources=ResourceConfig(
            logical_cores=_require_thread_budget_setting(
                resources_raw,
                "logical_cores",
                default="auto",
            ),
            reserve_cores=_require_nonnegative_int_with_default(
                resources_raw,
                "reserve_cores",
                default=0,
            ),
        ),
        vivado=VivadoConfig(
            executable=_require_nonempty_str(vivado_raw, "executable"),
            startup_timeout_sec=_require_positive_int(vivado_raw, "startup_timeout_sec"),
            command_timeout_sec=_require_positive_int(vivado_raw, "command_timeout_sec"),
            max_threads=_require_thread_budget_setting(
                vivado_raw,
                "max_threads",
                default="auto",
            ),
        ),
        rw_worker=RwWorkerConfig(
            java_executable=_require_nonempty_str(rw_worker_raw, "java_executable"),
            classpath=_resolve_classpath(rw_worker_raw, root),
            jvm_args=_optional_string_tuple(rw_worker_raw, "jvm_args"),
            main_class=_require_nonempty_str(rw_worker_raw, "main_class"),
            startup_timeout_sec=_require_positive_int(rw_worker_raw, "startup_timeout_sec"),
            request_timeout_sec=_require_positive_int(rw_worker_raw, "request_timeout_sec"),
            checkpoint_timeout_sec=_require_positive_int(
                rw_worker_raw, "checkpoint_timeout_sec"
            ),
            feature_timeout_sec=_require_positive_int(
                rw_worker_raw, "feature_timeout_sec"
            ),
        ),
        feature_extraction=FeatureExtractionConfig(
            critical_path_count=_require_positive_int(
                feature_extraction_raw, "critical_path_count"
            ),
            detour_top_n=_require_positive_int(feature_extraction_raw, "detour_top_n"),
            high_fanout_min=_require_nonnegative_int(
                feature_extraction_raw, "high_fanout_min"
            ),
            route_fragility_detour_ratio_min=_require_minimum_number(
                feature_extraction_raw,
                "route_fragility_detour_ratio_min",
                minimum=1.0,
            ),
            site_headroom_margin_tiles=_require_nonnegative_int(
                feature_extraction_raw, "site_headroom_margin_tiles"
            ),
            design_scale=design_scale,
        ),
        policy=PolicyThresholds(
            shared_net_count_top20_min=_require_nonnegative_int(
                policy_raw, "shared_net_count_top20_min"
            ),
            fanout_cluster_score_min=_require_number(
                policy_raw, "fanout_cluster_score_min"
            ),
            routing_dominated_net_delay_fraction_min=_require_number(
                policy_raw, "routing_dominated_net_delay_fraction_min"
            ),
            detour_ratio_min=_require_number(policy_raw, "detour_ratio_min"),
            moderate_spread_tiles_mean_max=_require_number(
                policy_raw, "moderate_spread_tiles_mean_max"
            ),
            near_zero_wns_abs_ns_max=_require_number(
                policy_raw, "near_zero_wns_abs_ns_max"
            ),
            strong_hold_margin_ns_min=_require_number(
                policy_raw, "strong_hold_margin_ns_min"
            ),
            weak_pathology_confidence_max=_require_number(
                policy_raw, "weak_pathology_confidence_max"
            ),
            llm_action_score_margin_max=_require_number(
                policy_raw, "llm_action_score_margin_max"
            ),
            llm_disable_time_remaining_sec=_require_positive_int(
                policy_raw, "llm_disable_time_remaining_sec"
            ),
        ),
        logging=LoggingConfig(
            level=_require_nonempty_str(logging_raw, "level").upper(),
            json=_require_bool(logging_raw, "json"),
        ),
        repo_root=root,
        config_path=path,
        benchmark_id=benchmark_id,
        benchmark_overrides_path=overrides_path,
        benchmark_override_applied=applied,
    )


def resolve_path(value: str | Path, *, base: Path | None = None) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = (base or repo_root()) / path
    return path.resolve()


def _load_yaml_mapping(path: Path) -> Mapping[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle)
    if not isinstance(loaded, Mapping):
        raise ValueError(f"Config root must be a mapping: {path}")
    return loaded


def _apply_benchmark_override(
    raw: Mapping[str, Any],
    *,
    benchmark_id: str | None,
    override_path: str | Path | None,
) -> tuple[Mapping[str, Any], bool, Path | None]:
    path = (
        Path(override_path).expanduser().resolve()
        if override_path is not None
        else default_benchmark_overrides_path()
    )
    if benchmark_id is None or not path.is_file():
        return raw, False, path if path.is_file() else None
    overrides = _load_yaml_mapping(path)
    schema_version = _require_int(overrides, "schema_version")
    if schema_version != 1:
        raise ValueError(f"Unsupported benchmark override schema_version: {schema_version}")
    benchmarks = _require_mapping(overrides, "benchmarks")
    entry = benchmarks.get(benchmark_id)
    if entry is None:
        return raw, False, path
    if not isinstance(entry, Mapping):
        raise ValueError(f"Benchmark override for {benchmark_id!r} must be a mapping")
    _validate_benchmark_override(entry)
    merged = deepcopy(dict(raw))
    _deep_merge(merged, entry)
    return merged, True, path


def _deep_merge(target: dict[str, Any], override: Mapping[str, Any]) -> None:
    for key, value in override.items():
        if isinstance(value, Mapping):
            existing = target.get(key)
            if not isinstance(existing, dict):
                target[key] = deepcopy(dict(value))
            else:
                _deep_merge(existing, value)
        else:
            target[key] = value


_POLICY_OVERRIDE_KEYS = {
    "shared_net_count_top20_min",
    "fanout_cluster_score_min",
    "routing_dominated_net_delay_fraction_min",
    "detour_ratio_min",
    "moderate_spread_tiles_mean_max",
    "near_zero_wns_abs_ns_max",
    "strong_hold_margin_ns_min",
    "weak_pathology_confidence_max",
    "llm_action_score_margin_max",
    "llm_disable_time_remaining_sec",
}

_FEATURE_OVERRIDE_KEYS = {
    "critical_path_count",
    "detour_top_n",
    "high_fanout_min",
    "route_fragility_detour_ratio_min",
    "site_headroom_margin_tiles",
    "design_scale",
}

_DESIGN_SCALE_OVERRIDE_KEYS = {
    "small_lut_ff_max",
    "medium_lut_ff_max",
    "large_lut_ff_max",
}


def _validate_benchmark_override(entry: Mapping[str, Any]) -> None:
    for key, value in entry.items():
        if key == "policy":
            _validate_override_section("policy", value, _POLICY_OVERRIDE_KEYS)
        elif key == "feature_extraction":
            _validate_feature_override(value)
        else:
            raise ValueError(f"Unsupported benchmark override section: {key}")


def _validate_feature_override(value: Any) -> None:
    if not isinstance(value, Mapping):
        raise ValueError("Benchmark override section 'feature_extraction' must be a mapping")
    for key, item in value.items():
        if key not in _FEATURE_OVERRIDE_KEYS:
            raise ValueError(f"Unsupported benchmark override key: feature_extraction.{key}")
        if key == "design_scale":
            _validate_override_section(
                "feature_extraction.design_scale",
                item,
                _DESIGN_SCALE_OVERRIDE_KEYS,
            )


def _validate_override_section(section: str, value: Any, allowed_keys: set[str]) -> None:
    if not isinstance(value, Mapping):
        raise ValueError(f"Benchmark override section {section!r} must be a mapping")
    for key in value:
        if key not in allowed_keys:
            raise ValueError(f"Unsupported benchmark override key: {section}.{key}")


def _resolve_config_path(mapping: Mapping[str, Any], key: str, base: Path) -> Path:
    return resolve_path(_require_nonempty_str(mapping, key), base=base)


def _resolve_classpath(mapping: Mapping[str, Any], base: Path) -> tuple[Path, ...]:
    value = mapping.get("classpath")
    if isinstance(value, str):
        entries: Sequence[str] = [value]
    elif isinstance(value, list) and all(isinstance(entry, str) and entry.strip() for entry in value):
        entries = value
    else:
        raise ValueError("Config key 'classpath' must be a non-empty string or list of strings")
    return tuple(_resolve_classpath_entry(entry, base) for entry in entries)


def _resolve_classpath_entry(entry: str, base: Path) -> Path:
    if entry == "rapidwright":
        return discover_rapidwright_jar()
    return resolve_path(entry, base=base)


def discover_rapidwright_jar() -> Path:
    override = os.environ.get("FPL26_RAPIDWRIGHT_JAR")
    candidates: list[Path] = []
    if override:
        candidates.append(Path(override).expanduser())
    site_packages = sysconfig.get_paths().get("purelib")
    if site_packages:
        candidates.extend(Path(site_packages).glob("rapidwright/rapidwright-*-standalone-*.jar"))
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise FileNotFoundError(
        "RapidWright standalone jar not found; set FPL26_RAPIDWRIGHT_JAR or install the rapidwright Python package"
    )


def _require_mapping(mapping: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = mapping.get(key)
    if not isinstance(value, Mapping):
        raise ValueError(f"Config key '{key}' must be a mapping")
    return value


def _optional_mapping(mapping: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = mapping.get(key, {})
    if not isinstance(value, Mapping):
        raise ValueError(f"Config key '{key}' must be a mapping")
    return value


def _require_nonempty_str(mapping: Mapping[str, Any], key: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Config key '{key}' must be a non-empty string")
    return value


def _optional_string_tuple(mapping: Mapping[str, Any], key: str) -> tuple[str, ...]:
    value = mapping.get(key, ())
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        items: list[str] = []
        for index, item in enumerate(value):
            if not isinstance(item, str) or not item.strip():
                raise ValueError(
                    f"Config key '{key}[{index}]' must be a non-empty string"
                )
            items.append(item)
        return tuple(items)
    raise ValueError(f"Config key '{key}' must be a string or list of strings")


def _require_int(mapping: Mapping[str, Any], key: str) -> int:
    value = mapping.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"Config key '{key}' must be an integer")
    return value


def _require_positive_int(mapping: Mapping[str, Any], key: str) -> int:
    value = _require_int(mapping, key)
    if value <= 0:
        raise ValueError(f"Config key '{key}' must be positive")
    return value


def _require_nonnegative_int(mapping: Mapping[str, Any], key: str) -> int:
    value = _require_int(mapping, key)
    if value < 0:
        raise ValueError(f"Config key '{key}' must be non-negative")
    return value


def _require_nonnegative_int_with_default(
    mapping: Mapping[str, Any],
    key: str,
    *,
    default: int,
) -> int:
    value = mapping.get(key, default)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"Config key '{key}' must be an integer")
    if value < 0:
        raise ValueError(f"Config key '{key}' must be non-negative")
    return value


def _require_thread_budget_setting(
    mapping: Mapping[str, Any],
    key: str,
    *,
    default: ThreadBudgetSetting,
) -> ThreadBudgetSetting:
    value = mapping.get(key, default)
    if isinstance(value, str) and value.strip().lower() == "auto":
        return "auto"
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    raise ValueError(f"Config key '{key}' must be 'auto' or a positive integer")


def _require_number(mapping: Mapping[str, Any], key: str) -> float:
    value = mapping.get(key)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"Config key '{key}' must be a number")
    if not math.isfinite(value):
        raise ValueError(f"Config key '{key}' must be finite")
    return float(value)


def _require_minimum_number(mapping: Mapping[str, Any], key: str, *, minimum: float) -> float:
    value = _require_number(mapping, key)
    if value < minimum:
        raise ValueError(f"Config key '{key}' must be >= {minimum}")
    return value


def _design_scale_thresholds(mapping: Mapping[str, Any]) -> DesignScaleThresholds:
    small = _require_positive_int(mapping, "small_lut_ff_max")
    medium = _require_positive_int(mapping, "medium_lut_ff_max")
    large = _require_positive_int(mapping, "large_lut_ff_max")
    if not small < medium < large:
        raise ValueError(
            "Config feature_extraction.design_scale thresholds must satisfy "
            "small_lut_ff_max < medium_lut_ff_max < large_lut_ff_max"
        )
    return DesignScaleThresholds(
        small_lut_ff_max=small,
        medium_lut_ff_max=medium,
        large_lut_ff_max=large,
    )


def _require_bool(mapping: Mapping[str, Any], key: str) -> bool:
    value = mapping.get(key)
    if not isinstance(value, bool):
        raise ValueError(f"Config key '{key}' must be a boolean")
    return value
