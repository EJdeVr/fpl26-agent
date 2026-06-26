from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import time
from typing import Any

from fpl26_agent.config import AgentConfig, PolicyThresholds
from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from fpl26_agent.resources import ResourcePlan
from fpl26_agent.validation.checkpoint_manager import CheckpointManager


@dataclass(frozen=True)
class RunPaths:
    input_dcp: Path
    official_output: Path
    scratch_root: Path
    artifact_root: Path
    log_root: Path
    worker_home: Path
    preserved_candidate_root: Path | None = None

    def __post_init__(self) -> None:
        for field_name in (
            "input_dcp",
            "official_output",
            "scratch_root",
            "artifact_root",
            "log_root",
            "worker_home",
        ):
            object.__setattr__(self, field_name, Path(getattr(self, field_name)).resolve())
        if self.preserved_candidate_root is not None:
            object.__setattr__(
                self,
                "preserved_candidate_root",
                Path(self.preserved_candidate_root).resolve(),
            )

    @classmethod
    def from_config(
        cls,
        *,
        input_dcp: str | Path,
        official_output: str | Path,
        config: AgentConfig,
        worker_home: str | Path | None = None,
        preserved_candidate_root: str | Path | None = None,
    ) -> RunPaths:
        output_parent = Path(official_output).resolve().parent
        return cls(
            input_dcp=Path(input_dcp),
            official_output=Path(official_output),
            scratch_root=config.paths.scratch_root,
            artifact_root=config.paths.artifact_root,
            log_root=config.paths.log_root,
            worker_home=(
                Path(worker_home)
                if worker_home is not None
                else output_parent / "rw_worker_home"
            ),
            preserved_candidate_root=(
                Path(preserved_candidate_root)
                if preserved_candidate_root is not None
                else output_parent / "preserved_candidates"
            ),
        )

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "input_dcp": str(self.input_dcp),
            "official_output": str(self.official_output),
            "scratch_root": str(self.scratch_root),
            "artifact_root": str(self.artifact_root),
            "log_root": str(self.log_root),
            "worker_home": str(self.worker_home),
            "preserved_candidate_root": (
                None
                if self.preserved_candidate_root is None
                else str(self.preserved_candidate_root)
            ),
        }


@dataclass(frozen=True)
class RunBudget:
    max_iterations: int | None
    started_monotonic: float
    max_seconds: float | None = None

    def __post_init__(self) -> None:
        if self.max_iterations is not None and self.max_iterations < 0:
            raise ValueError("RunBudget.max_iterations must be non-negative")
        if self.max_seconds is not None and self.max_seconds < 0:
            raise ValueError("RunBudget.max_seconds must be non-negative when set")

    @classmethod
    def start(
        cls,
        *,
        max_iterations: int | None,
        max_seconds: float | None = None,
    ) -> RunBudget:
        return cls(
            max_iterations=max_iterations,
            started_monotonic=time.perf_counter(),
            max_seconds=max_seconds,
        )

    def remaining_seconds(self, *, now_monotonic: float | None = None) -> float | None:
        if self.max_seconds is None:
            return None
        now = time.perf_counter() if now_monotonic is None else now_monotonic
        return max(0.0, self.max_seconds - (now - self.started_monotonic))

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "max_iterations": self.max_iterations,
            "started_monotonic": self.started_monotonic,
            "max_seconds": self.max_seconds,
            "remaining_seconds": self.remaining_seconds(),
        }


@dataclass(frozen=True)
class RunIdentity:
    run_id: str
    benchmark_id: str | None = None
    scenario_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or not self.run_id:
            raise ValueError("RunIdentity.run_id must be a non-empty string")
        for field_name in ("benchmark_id", "scenario_id"):
            value = getattr(self, field_name)
            if value is not None and not isinstance(value, str):
                raise ValueError(f"RunIdentity.{field_name} must be a string when set")

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "benchmark_id": self.benchmark_id,
            "scenario_id": self.scenario_id,
        }


@dataclass(frozen=True)
class RunContext:
    identity: RunIdentity
    config: AgentConfig
    policy_thresholds: PolicyThresholds
    resource_plan: ResourcePlan | None
    paths: RunPaths
    contest_clock: str
    checkpoint_manager: CheckpointManager
    budget: RunBudget
    vivado_session: Any | None = None
    rw_worker: Any | None = None
    action_registry: Any | None = None
    planner: Any | None = None
    feature_cache: Any | None = None
    measurement_provider_factory: Any | None = None
    timeline: Any | None = None
    seed_pool_strategy_state: Any | None = None
    live_report_callback: Any | None = None
    diagnostics_policy: RunDiagnosticsPolicy = field(
        default_factory=RunDiagnosticsPolicy.production,
    )

    @classmethod
    def from_config(
        cls,
        *,
        identity: RunIdentity,
        config: AgentConfig,
        input_dcp: str | Path,
        official_output: str | Path,
        max_iterations: int | None,
        max_seconds: float | None = None,
        resource_plan: ResourcePlan | None = None,
        vivado_session: Any | None = None,
        rw_worker: Any | None = None,
        action_registry: Any | None = None,
        planner: Any | None = None,
        feature_cache: Any | None = None,
        measurement_provider_factory: Any | None = None,
        timeline: Any | None = None,
        seed_pool_strategy_state: Any | None = None,
        live_report_callback: Any | None = None,
        diagnostics_policy: RunDiagnosticsPolicy | None = None,
        worker_home: str | Path | None = None,
        preserved_candidate_root: str | Path | None = None,
    ) -> RunContext:
        paths = RunPaths.from_config(
            input_dcp=input_dcp,
            official_output=official_output,
            config=config,
            worker_home=worker_home,
            preserved_candidate_root=preserved_candidate_root,
        )
        checkpoint_manager = CheckpointManager(
            input_dcp=paths.input_dcp,
            official_output=paths.official_output,
            scratch_root=paths.scratch_root,
            scratch_prefix=config.paths.scratch_prefix,
        )
        budget_seconds = (
            max_seconds
            if max_seconds is not None
            else config.runtime.run_wall_time_limit_sec
        )
        return cls(
            identity=identity,
            config=config,
            policy_thresholds=config.policy,
            resource_plan=resource_plan,
            paths=paths,
            contest_clock=config.contest_clock,
            checkpoint_manager=checkpoint_manager,
            budget=RunBudget.start(
                max_iterations=max_iterations,
                max_seconds=budget_seconds,
            ),
            vivado_session=vivado_session,
            rw_worker=rw_worker,
            action_registry=action_registry,
            planner=planner,
            feature_cache=feature_cache,
            measurement_provider_factory=measurement_provider_factory,
            timeline=timeline,
            seed_pool_strategy_state=seed_pool_strategy_state,
            live_report_callback=live_report_callback,
            diagnostics_policy=(
                diagnostics_policy
                if diagnostics_policy is not None
                else RunDiagnosticsPolicy.production()
            ),
        )

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "identity": self.identity.to_json_dict(),
            "contest_clock": self.contest_clock,
            "paths": self.paths.to_json_dict(),
            "policy_thresholds": self.policy_thresholds.to_dict(),
            "resource_plan": (
                None if self.resource_plan is None else self.resource_plan.to_dict()
            ),
            "budget": self.budget.to_json_dict(),
            "checkpoint_manager": {
                "input_dcp": str(self.checkpoint_manager.input_dcp),
                "official_output": str(self.checkpoint_manager.official_output),
                "scratch_root": str(self.checkpoint_manager.scratch_root),
                "scratch_prefix": self.checkpoint_manager.scratch_prefix,
            },
            "has_vivado_session": self.vivado_session is not None,
            "has_rw_worker": self.rw_worker is not None,
            "has_action_registry": self.action_registry is not None,
            "has_planner": self.planner is not None,
            "has_feature_cache": self.feature_cache is not None,
            "has_measurement_provider_factory": (
                self.measurement_provider_factory is not None
            ),
            "has_timeline": self.timeline is not None,
            "has_seed_pool_strategy_state": self.seed_pool_strategy_state is not None,
            "has_live_report_callback": self.live_report_callback is not None,
            "diagnostics_policy": self.diagnostics_policy.to_dict(),
        }
