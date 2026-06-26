from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import yaml

from fpl26_agent.diagnostics.policy import VALID_DIAGNOSTICS_PROFILES
try:
    from .boundary_controller import (
        BOUNDARY_CONTROLLER,
        BOUNDARY_PLANNER,
        boundary_action_id,
        has_action_request,
        normalize_boundary_requests,
    )
except ImportError:  # pragma: no cover - direct script loading path
    from boundary_controller import (
        BOUNDARY_CONTROLLER,
        BOUNDARY_PLANNER,
        boundary_action_id,
        has_action_request,
        normalize_boundary_requests,
    )


POLICY_SCENARIO = "policy"
FEATURE_EXTRACTION_SCENARIO = "feature_extraction"
DEFAULT_SCENARIOS = ("physopt.design",)
SMOKE_ACTION_SCENARIOS = (
    "physopt.design",
    "physopt.directive",
)
LLM_PLANNERS = frozenset(("llm-manual", "llm-codex", "llm-openrouter"))
PLANNER_MODES = frozenset(
    ("current-policy", "scripted", "null", BOUNDARY_PLANNER, *LLM_PLANNERS)
)
LIMIT_DEFAULT_SENTINEL = object()
UNLIMITED_LIMIT_STRINGS = frozenset({"none", "null", "unlimited", "off"})


@dataclass(frozen=True)
class BenchmarkSpec:
    id: str
    path_filter: str | None = None


@dataclass(frozen=True)
class ScenarioSpec:
    id: str
    planner: str = "current-policy"
    runtime: str = "loop"
    controller: str | None = None
    action_id: str | None = None
    max_iterations: int | None = None
    actions: tuple[Mapping[str, Any], ...] = ()
    requests: tuple[Mapping[str, Any], ...] = ()

    @property
    def controller_scenario(self) -> str:
        if self.controller == BOUNDARY_CONTROLLER:
            return BOUNDARY_CONTROLLER
        if self.id == FEATURE_EXTRACTION_SCENARIO:
            return FEATURE_EXTRACTION_SCENARIO
        return self.action_id or POLICY_SCENARIO


@dataclass(frozen=True)
class RunSettings:
    max_iterations: int | None | object
    output_dir: Path
    work_dir: Path
    compile_worker: str
    save_output_dcp: bool
    save_scratch_dcps: bool
    diagnostics_profile: str
    replay_boundary_requests: bool
    llm_debug: bool | None = None
    llm_prompt_timeout_sec: int | None = None
    llm_codex_cli_executable: str | None = None
    llm_codex_reasoning_effort: str | None = None
    llm_openrouter_api_key: str | None = None
    llm_openrouter_model: str | None = None
    llm_openrouter_reasoning_effort: str | None = None
    llm_openrouter_api_url: str | None = None
    llm_max_feature_request_rounds_per_iteration: int | None = None
    llm_print_conversation: bool | None = None
    llm_print_previous_attempts: bool | None = None


@dataclass(frozen=True)
class BenchmarkManifest:
    run: Mapping[str, Any]
    benchmarks: tuple[BenchmarkSpec, ...]
    scenarios: tuple[ScenarioSpec, ...]


def load_manifest(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    with path.open("r", encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle)
    if loaded is None:
        return {}
    if not isinstance(loaded, Mapping):
        raise ValueError(f"Benchmark manifest must be a mapping: {path}")
    return dict(loaded)


def manifest_run_options(manifest: Mapping[str, Any]) -> Mapping[str, Any]:
    run = manifest.get("run", {})
    if run is None:
        return {}
    if not isinstance(run, Mapping):
        raise ValueError("Manifest 'run' must be a mapping")
    return run


def manifest_path(value: object, *, default: Path) -> Path:
    if value is None:
        return default
    return Path(str(value))


def manifest_int(
    value: object,
    *,
    default: int | None | str,
    field_name: str = "manifest value",
) -> int | None | str:
    if value is None:
        return default
    if isinstance(value, str):
        return parse_limit_arg(value, field_name=field_name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(
            f"{field_name} must be a positive integer, 0, null, or one of: "
            "none, null, unlimited, off"
        )
    if value == 0:
        return None
    if value < 0:
        raise ValueError(f"{field_name} must be non-negative")
    return value


def parse_limit_arg(value: str, *, field_name: str = "limit") -> int | None:
    stripped = str(value).strip().lower()
    if stripped in UNLIMITED_LIMIT_STRINGS:
        return None
    try:
        parsed = int(stripped)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"{field_name} must be a positive integer, 0, or one of: "
            "none, null, unlimited, off"
        ) from exc
    if parsed == 0:
        return None
    if parsed < 0:
        raise argparse.ArgumentTypeError(f"{field_name} must be non-negative")
    return parsed


def manifest_bool(value: object, *, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    raise ValueError(f"Expected boolean manifest value, got {value!r}")


def manifest_diagnostics_profile(value: object, *, default: str) -> str:
    if value is None:
        profile = default
    elif isinstance(value, str):
        profile = value
    else:
        raise ValueError(f"Expected string diagnostics_profile, got {value!r}")
    if profile not in VALID_DIAGNOSTICS_PROFILES:
        raise ValueError(
            "diagnostics_profile must be one of: "
            + ", ".join(sorted(VALID_DIAGNOSTICS_PROFILES))
        )
    return profile


def run_settings_from_inputs(
    args: argparse.Namespace,
    manifest: Mapping[str, Any],
) -> RunSettings:
    run_options = manifest_run_options(manifest)
    llm_options = manifest_mapping(run_options.get("llm"), default={})
    compile_worker = str(run_options.get("compile_worker") or args.compile_worker)
    if compile_worker not in {"auto", "always", "never"}:
        raise ValueError("compile_worker must be one of: auto, always, never")
    max_iterations = (
        manifest_int(
            run_options.get("max_iterations"),
            default=None,
            field_name="run.max_iterations",
        )
        if "max_iterations" in run_options
        else getattr(args, "max_iterations", LIMIT_DEFAULT_SENTINEL)
    )
    return RunSettings(
        max_iterations=max_iterations,
        output_dir=manifest_path(run_options.get("output_dir"), default=args.output_dir),
        work_dir=manifest_path(run_options.get("work_dir"), default=args.work_dir),
        compile_worker=compile_worker,
        save_output_dcp=manifest_bool(
            run_options.get("save_output_dcp"),
            default=args.save_output_dcp,
        ),
        save_scratch_dcps=manifest_bool(
            run_options.get("save_scratch_dcps"),
            default=args.save_scratch_dcps,
        ),
        diagnostics_profile=manifest_diagnostics_profile(
            run_options.get("diagnostics_profile"),
            default=args.diagnostics_profile,
        ),
        replay_boundary_requests=manifest_bool(
            run_options.get("replay_boundary_requests"),
            default=args.replay_boundary_requests,
        ),
        llm_debug=manifest_optional_bool(
            llm_options.get("debug"),
            cli_value=getattr(args, "llm_debug", False),
        ),
        llm_prompt_timeout_sec=manifest_positive_int_or_none(
            llm_options.get("prompt_timeout_sec"),
            default=getattr(args, "llm_prompt_timeout_sec", None),
            field_name="llm.prompt_timeout_sec",
        ),
        llm_codex_cli_executable=manifest_optional_nonempty_str(
            llm_options.get("codex_cli_executable"),
            default=getattr(args, "codex_cli_executable", None),
            field_name="llm.codex_cli_executable",
        ),
        llm_codex_reasoning_effort=manifest_optional_nonempty_str(
            llm_options.get("codex_reasoning_effort"),
            default=getattr(args, "codex_reasoning_effort", None),
            field_name="llm.codex_reasoning_effort",
        ),
        llm_openrouter_api_key=manifest_optional_nonempty_str(
            llm_options.get("openrouter_api_key"),
            default=getattr(args, "openrouter_api_key", None),
            field_name="llm.openrouter_api_key",
        ),
        llm_openrouter_model=manifest_optional_nonempty_str(
            llm_options.get("openrouter_model"),
            default=getattr(args, "openrouter_model", None),
            field_name="llm.openrouter_model",
        ),
        llm_openrouter_reasoning_effort=manifest_optional_nonempty_str(
            llm_options.get("openrouter_reasoning_effort"),
            default=getattr(args, "openrouter_reasoning_effort", None),
            field_name="llm.openrouter_reasoning_effort",
        ),
        llm_openrouter_api_url=manifest_optional_nonempty_str(
            llm_options.get("openrouter_api_url"),
            default=getattr(args, "openrouter_api_url", None),
            field_name="llm.openrouter_api_url",
        ),
        llm_max_feature_request_rounds_per_iteration=manifest_positive_int_or_none(
            llm_options.get("max_feature_request_rounds_per_iteration"),
            default=getattr(args, "llm_max_feature_request_rounds", None),
            field_name="llm.max_feature_request_rounds_per_iteration",
        ),
        llm_print_conversation=manifest_optional_bool(
            llm_options.get("print_conversation"),
            cli_value=getattr(args, "llm_print_conversation", False),
        ),
        llm_print_previous_attempts=manifest_optional_bool(
            llm_options.get("print_previous_attempts"),
            cli_value=getattr(args, "llm_print_previous_attempts", False),
        ),
    )


def manifest_mapping(value: object, *, default: Mapping[str, Any]) -> Mapping[str, Any]:
    if value is None:
        return default
    if isinstance(value, Mapping):
        return value
    raise ValueError(f"Expected manifest mapping, got {value!r}")


def manifest_optional_bool(value: object, *, cli_value: bool) -> bool | None:
    if value is not None:
        return manifest_bool(value, default=False)
    return True if cli_value else None


def manifest_positive_int_or_none(
    value: object,
    *,
    default: int | None,
    field_name: str,
) -> int | None:
    selected = default if value is None else value
    if selected is None:
        return None
    if not isinstance(selected, int) or isinstance(selected, bool) or selected <= 0:
        raise ValueError(f"{field_name} must be a positive integer")
    return selected


def manifest_optional_nonempty_str(
    value: object,
    *,
    default: str | None,
    field_name: str,
) -> str | None:
    selected = default if value is None else value
    if selected is None:
        return None
    if not isinstance(selected, str) or not selected.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return selected.strip()


def benchmark_specs_from_inputs(
    args: argparse.Namespace,
    manifest: Mapping[str, Any],
) -> tuple[BenchmarkSpec, ...]:
    raw_benchmarks = manifest.get("benchmarks")
    if raw_benchmarks is None:
        return (BenchmarkSpec(id=args.filter or "cli", path_filter=args.filter),)
    if not isinstance(raw_benchmarks, list) or not raw_benchmarks:
        raise ValueError("Manifest 'benchmarks' must be a non-empty list")
    specs: list[BenchmarkSpec] = []
    for item in raw_benchmarks:
        if not isinstance(item, Mapping):
            raise ValueError("Each manifest benchmark must be a mapping")
        benchmark_id = item.get("id")
        if not isinstance(benchmark_id, str) or not benchmark_id:
            raise ValueError("Each manifest benchmark requires a non-empty string 'id'")
        path_filter = item.get("filter", benchmark_id)
        if path_filter is not None and not isinstance(path_filter, str):
            raise ValueError(f"Benchmark {benchmark_id!r} filter must be a string")
        specs.append(BenchmarkSpec(id=benchmark_id, path_filter=path_filter))
    if args.filter:
        needle = str(args.filter).lower()
        specs = [
            spec
            for spec in specs
            if needle in spec.id.lower()
            or (spec.path_filter is not None and needle in spec.path_filter.lower())
        ]
        if not specs:
            raise ValueError(f"Unknown manifest benchmark filter: {args.filter}")
    return tuple(specs)


def scenario_specs_from_inputs(
    args: argparse.Namespace,
    manifest: Mapping[str, Any],
) -> tuple[ScenarioSpec, ...]:
    raw_scenarios = manifest.get("scenarios")
    if raw_scenarios is None:
        return tuple(
            _cli_scenario_spec(
                scenario,
                planner=args.planner,
                runtime=args.runtime,
            )
            for scenario in parse_scenarios(
                args.scenarios or ",".join(DEFAULT_SCENARIOS)
            )
        )
    if not isinstance(raw_scenarios, list) or not raw_scenarios:
        raise ValueError("Manifest 'scenarios' must be a non-empty list")
    requested_manifest_scenarios: set[str] | None = None
    if getattr(args, "scenarios", None):
        requested_manifest_scenarios = set(parse_manifest_scenario_filter(args.scenarios))
    specs: list[ScenarioSpec] = []
    for item in raw_scenarios:
        if not isinstance(item, Mapping):
            raise ValueError("Each manifest scenario must be a mapping")
        scenario_id = item.get("id")
        if not isinstance(scenario_id, str) or not scenario_id:
            raise ValueError("Each manifest scenario requires a non-empty string 'id'")
        if requested_manifest_scenarios is not None and scenario_id not in requested_manifest_scenarios:
            continue
        controller = item.get("controller")
        if controller is not None:
            if controller != BOUNDARY_CONTROLLER:
                raise ValueError(
                    f"Scenario {scenario_id!r} controller must be {BOUNDARY_CONTROLLER!r}"
                )
        planner = item.get(
            "planner",
            "null" if scenario_id == FEATURE_EXTRACTION_SCENARIO else "current-policy",
        )
        if planner is None:
            planner = "null"
        if not isinstance(planner, str) or not planner:
            raise ValueError(f"Scenario {scenario_id!r} planner must be a string")
        if planner not in PLANNER_MODES:
            choices = ", ".join(sorted(PLANNER_MODES))
            raise ValueError(
                f"Scenario {scenario_id!r} planner must be one of: {choices}"
            )
        if planner == BOUNDARY_PLANNER and controller != BOUNDARY_CONTROLLER:
            raise ValueError(
                f"Scenario {scenario_id!r} planner 'boundary' requires controller {BOUNDARY_CONTROLLER!r}"
            )
        runtime = item.get("runtime", "loop")
        if runtime != "loop":
            raise ValueError(
                f"Scenario {scenario_id!r} runtime must be 'loop'"
            )
        requests = normalize_boundary_requests(
            item.get("requests", ()),
            scenario_id=scenario_id,
        )
        if requests and controller != BOUNDARY_CONTROLLER:
            raise ValueError(
                f"Scenario {scenario_id!r} requests require controller {BOUNDARY_CONTROLLER!r}"
            )
        if controller == BOUNDARY_CONTROLLER and not requests:
            raise ValueError(
                f"Scenario {scenario_id!r} planner-boundary controller requires requests"
            )
        action_id = item.get("action_id")
        if action_id is not None and not isinstance(action_id, str):
            raise ValueError(f"Scenario {scenario_id!r} action_id must be a string")
        boundary_action = boundary_action_id(requests)
        if action_id is not None and boundary_action is not None and action_id != boundary_action:
            raise ValueError(
                f"Scenario {scenario_id!r} action_id must match boundary action request action_id"
            )
        if action_id is None:
            action_id = boundary_action
        actions = item.get("actions", ())
        action_records = normalize_manifest_actions(actions, scenario_id=scenario_id)
        if planner in LLM_PLANNERS:
            if controller is not None:
                raise ValueError(
                    f"Scenario {scenario_id!r} LLM planner modes must not set controller"
                )
            if action_id is not None or action_records:
                raise ValueError(
                    f"Scenario {scenario_id!r} LLM planner modes must not force actions"
                )
        if controller == BOUNDARY_CONTROLLER and action_records:
            raise ValueError(
                f"Scenario {scenario_id!r} planner-boundary scenarios must not define actions"
            )
        if scenario_id == FEATURE_EXTRACTION_SCENARIO:
            if runtime != "loop":
                raise ValueError("feature_extraction scenario requires runtime 'loop'")
            if planner != "null":
                raise ValueError("feature_extraction scenario requires planner 'null'")
            if action_id is not None or action_records:
                raise ValueError("feature_extraction scenario must not define actions")
            if has_action_request(requests):
                raise ValueError("feature_extraction scenario must not propose actions")
        elif controller == BOUNDARY_CONTROLLER and boundary_action is not None:
            if planner != BOUNDARY_PLANNER:
                raise ValueError(
                    f"Scenario {scenario_id!r} boundary action requests require planner 'boundary'"
                )
        max_iterations = (
            manifest_int(
                item.get("max_iterations"),
                default=None,
                field_name=f"scenario {scenario_id!r} max_iterations",
            )
            if "max_iterations" in item
            else None
        )
        if scenario_id == FEATURE_EXTRACTION_SCENARIO and max_iterations is None:
            max_iterations = 0
        _validate_scenario_iterations(scenario_id, max_iterations)
        specs.append(
            ScenarioSpec(
                id=scenario_id,
                planner=planner,
                runtime=str(runtime),
                controller=controller,
                action_id=action_id,
                max_iterations=max_iterations,
                actions=action_records,
                requests=requests,
            )
        )
    if requested_manifest_scenarios is not None:
        found = {spec.id for spec in specs}
        missing = sorted(requested_manifest_scenarios - found)
        if missing:
            raise ValueError(f"Unknown manifest scenario(s): {', '.join(missing)}")
    return tuple(specs)


def _cli_scenario_spec(
    scenario: str,
    *,
    planner: str,
    runtime: str,
) -> ScenarioSpec:
    if scenario == FEATURE_EXTRACTION_SCENARIO:
        return ScenarioSpec(
            id=scenario,
            planner="null",
            runtime="loop",
            action_id=None,
            max_iterations=0,
        )
    return ScenarioSpec(
        id=scenario,
        planner=planner,
        runtime=runtime,
        action_id=None if scenario == POLICY_SCENARIO or planner in LLM_PLANNERS else scenario,
    )


def _validate_scenario_iterations(scenario_id: str, value: object) -> None:
    if value is None:
        return
    if not isinstance(value, int):
        raise ValueError(
            f"Scenario {scenario_id!r} max_iterations must be an integer"
        )
    if scenario_id == FEATURE_EXTRACTION_SCENARIO:
        if value != 0:
            raise ValueError(
                "feature_extraction scenario requires max_iterations 0"
            )
        return
    if value <= 0:
        raise ValueError(
            f"Scenario {scenario_id!r} max_iterations must be a positive integer"
        )


def normalize_manifest_actions(
    actions: object,
    *,
    scenario_id: str,
) -> tuple[Mapping[str, Any], ...]:
    if actions in (None, ()):
        return ()
    if not isinstance(actions, list):
        raise ValueError(f"Scenario {scenario_id!r} actions must be a list")
    normalized: list[Mapping[str, Any]] = []
    for index, action in enumerate(actions):
        if not isinstance(action, Mapping):
            raise ValueError(f"Scenario {scenario_id!r} action {index} must be a mapping")
        action_id = action.get("action_id")
        if not isinstance(action_id, str) or not action_id:
            raise ValueError(f"Scenario {scenario_id!r} action {index} requires action_id")
        params = action.get("params", {})
        if not isinstance(params, Mapping):
            raise ValueError(f"Scenario {scenario_id!r} action {index} params must be a mapping")
        rationale = action.get("rationale", "")
        if not isinstance(rationale, str):
            raise ValueError(f"Scenario {scenario_id!r} action {index} rationale must be a string")
        source = action.get("source", "scripted")
        if not isinstance(source, str) or not source:
            raise ValueError(f"Scenario {scenario_id!r} action {index} source must be a non-empty string")
        normalized.append(
            {
                "action_id": action_id,
                "params": dict(params),
                "rationale": rationale,
                "source": source,
            }
        )
    return tuple(normalized)


def parse_scenarios(value: str) -> tuple[str, ...]:
    scenarios = tuple(item.strip() for item in value.split(",") if item.strip())
    if not scenarios:
        raise ValueError("At least one scenario is required")
    allowed = (
        set(DEFAULT_SCENARIOS)
        | set(SMOKE_ACTION_SCENARIOS)
        | {POLICY_SCENARIO, FEATURE_EXTRACTION_SCENARIO}
    )
    unknown = sorted(set(scenarios) - allowed)
    if unknown:
        raise ValueError(f"Unknown scenario(s): {', '.join(unknown)}")
    return scenarios


def parse_manifest_scenario_filter(value: str) -> tuple[str, ...]:
    scenarios = tuple(item.strip() for item in value.split(",") if item.strip())
    if not scenarios:
        raise ValueError("At least one scenario is required")
    return scenarios
