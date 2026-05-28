from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import yaml


POLICY_SCENARIO = "policy"
FEATURE_EXTRACTION_SCENARIO = "feature_extraction"
DEFAULT_SCENARIOS = ("physopt.runtime",)
SMOKE_ACTION_SCENARIOS = (
    "physopt.runtime",
    "physopt.explore",
    "physopt.routing_opt",
    "physopt.critical_pin_opt",
    "physopt.hold_fix",
    "physopt.aggressive_hold_fix",
    "physopt.clock_opt",
    "physopt.restruct_opt",
    "physopt.placement_opt",
    "physopt.critical_cell_opt",
)


@dataclass(frozen=True)
class BenchmarkSpec:
    id: str
    path_filter: str | None = None


@dataclass(frozen=True)
class ScenarioSpec:
    id: str
    planner: str = "current-policy"
    runtime: str = "loop"
    action_id: str | None = None
    max_iterations: int | None = None
    actions: tuple[Mapping[str, Any], ...] = ()

    @property
    def controller_scenario(self) -> str:
        if self.id == FEATURE_EXTRACTION_SCENARIO:
            return FEATURE_EXTRACTION_SCENARIO
        return self.action_id or POLICY_SCENARIO


@dataclass(frozen=True)
class RunSettings:
    max_iterations: int | None
    output_dir: Path
    work_dir: Path
    compile_worker: str
    save_output_dcp: bool
    save_scratch_dcps: bool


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


def manifest_int(value: object, *, default: int | None) -> int | None:
    if value is None:
        return default
    if not isinstance(value, int):
        raise ValueError(f"Expected integer manifest value, got {value!r}")
    return value


def manifest_bool(value: object, *, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    raise ValueError(f"Expected boolean manifest value, got {value!r}")


def run_settings_from_inputs(
    args: argparse.Namespace,
    manifest: Mapping[str, Any],
) -> RunSettings:
    run_options = manifest_run_options(manifest)
    compile_worker = str(run_options.get("compile_worker") or args.compile_worker)
    if compile_worker not in {"auto", "always", "never"}:
        raise ValueError("compile_worker must be one of: auto, always, never")
    return RunSettings(
        max_iterations=manifest_int(
            run_options.get("max_iterations"),
            default=args.max_iterations,
        ),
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
    )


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
            for scenario in parse_scenarios(args.scenarios)
        )
    if not isinstance(raw_scenarios, list) or not raw_scenarios:
        raise ValueError("Manifest 'scenarios' must be a non-empty list")
    specs: list[ScenarioSpec] = []
    for item in raw_scenarios:
        if not isinstance(item, Mapping):
            raise ValueError("Each manifest scenario must be a mapping")
        scenario_id = item.get("id")
        if not isinstance(scenario_id, str) or not scenario_id:
            raise ValueError("Each manifest scenario requires a non-empty string 'id'")
        planner = item.get(
            "planner",
            "null" if scenario_id == FEATURE_EXTRACTION_SCENARIO else "current-policy",
        )
        if planner is None:
            planner = "null"
        if not isinstance(planner, str) or not planner:
            raise ValueError(f"Scenario {scenario_id!r} planner must be a string")
        runtime = item.get("runtime", "loop")
        if runtime not in {"compat", "loop"}:
            raise ValueError(
                f"Scenario {scenario_id!r} runtime must be one of: compat, loop"
            )
        action_id = item.get("action_id")
        if action_id is not None and not isinstance(action_id, str):
            raise ValueError(f"Scenario {scenario_id!r} action_id must be a string")
        actions = item.get("actions", ())
        action_records = normalize_manifest_actions(actions, scenario_id=scenario_id)
        if scenario_id == FEATURE_EXTRACTION_SCENARIO:
            if runtime != "loop":
                raise ValueError("feature_extraction scenario requires runtime 'loop'")
            if planner != "null":
                raise ValueError("feature_extraction scenario requires planner 'null'")
            if action_id is not None or action_records:
                raise ValueError("feature_extraction scenario must not define actions")
        max_iterations = item.get("max_iterations")
        if scenario_id == FEATURE_EXTRACTION_SCENARIO and max_iterations is None:
            max_iterations = 0
        _validate_scenario_iterations(scenario_id, max_iterations)
        specs.append(
            ScenarioSpec(
                id=scenario_id,
                planner=planner,
                runtime=str(runtime),
                action_id=action_id,
                max_iterations=max_iterations,
                actions=action_records,
            )
        )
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
        action_id=None if scenario == POLICY_SCENARIO else scenario,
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
