from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol, TypeAlias

from fpl26_agent.types import EquivalenceMode


CandidateSource: TypeAlias = Literal["vivado", "rapidwright", "none", "unknown"]
ActionParameterSchema: TypeAlias = Mapping[str, Any]


@dataclass(frozen=True)
class ActionToolContract:
    requires_vivado: bool
    requires_rapidwright: bool
    mutates_vivado: bool
    mutates_rapidwright: bool
    candidate_source: CandidateSource = "unknown"

    def __post_init__(self) -> None:
        for field_name in (
            "requires_vivado",
            "requires_rapidwright",
            "mutates_vivado",
            "mutates_rapidwright",
        ):
            if not isinstance(getattr(self, field_name), bool):
                raise ValueError(f"ActionToolContract.{field_name} must be a bool")
        if self.candidate_source not in {"vivado", "rapidwright", "none", "unknown"}:
            raise ValueError(
                "ActionToolContract.candidate_source must be one of: "
                "vivado, rapidwright, none, unknown"
            )

    @property
    def reads_vivado_clean_best(self) -> bool:
        return self.requires_vivado

    @property
    def reads_rapidwright_clean_best(self) -> bool:
        return self.requires_rapidwright

    def to_runtime_contract(self):
        from fpl26_agent.runtime.tool_state import ActionToolContract as RuntimeContract

        return RuntimeContract(
            reads_vivado_clean_best=self.reads_vivado_clean_best,
            reads_rapidwright_clean_best=self.reads_rapidwright_clean_best,
            mutates_vivado=self.mutates_vivado,
            mutates_rapidwright=self.mutates_rapidwright,
            candidate_source=self.candidate_source,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "requires_vivado": self.requires_vivado,
            "requires_rapidwright": self.requires_rapidwright,
            "reads_vivado_clean_best": self.reads_vivado_clean_best,
            "reads_rapidwright_clean_best": self.reads_rapidwright_clean_best,
            "mutates_vivado": self.mutates_vivado,
            "mutates_rapidwright": self.mutates_rapidwright,
            "candidate_source": self.candidate_source,
        }


@dataclass(frozen=True)
class ActionSpec:
    action_id: str
    name: str
    description: str
    params_schema: ActionParameterSchema
    tool_contract: ActionToolContract
    equivalence_mode: EquivalenceMode | str
    estimated_runtime_sec: int | None = None
    tags: tuple[str, ...] = field(default_factory=tuple)
    preset_ref: str | None = None
    executable: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.action_id, str) or not self.action_id:
            raise ValueError("ActionSpec.action_id must be a non-empty string")
        if not isinstance(self.name, str) or not self.name:
            raise ValueError(f"ActionSpec.name must be a non-empty string: {self.action_id}")
        if not isinstance(self.description, str) or not self.description:
            raise ValueError(
                f"ActionSpec.description must be a non-empty string: {self.action_id}"
            )
        if not isinstance(self.params_schema, Mapping):
            raise ValueError(f"ActionSpec.params_schema must be a mapping: {self.action_id}")
        if not isinstance(self.tool_contract, ActionToolContract):
            raise ValueError(
                f"ActionSpec.tool_contract must be an ActionToolContract: {self.action_id}"
            )
        if not isinstance(self.equivalence_mode, (EquivalenceMode, str)):
            raise ValueError(
                f"ActionSpec.equivalence_mode must be an EquivalenceMode or string: "
                f"{self.action_id}"
            )
        if self.estimated_runtime_sec is not None:
            if not isinstance(self.estimated_runtime_sec, int) or isinstance(
                self.estimated_runtime_sec,
                bool,
            ):
                raise ValueError(
                    f"ActionSpec.estimated_runtime_sec must be an int when set: "
                    f"{self.action_id}"
                )
            if self.estimated_runtime_sec <= 0:
                raise ValueError(
                    f"ActionSpec.estimated_runtime_sec must be positive: {self.action_id}"
                )
        if any(not isinstance(tag, str) or not tag for tag in self.tags):
            raise ValueError(f"ActionSpec.tags must contain non-empty strings: {self.action_id}")
        if self.preset_ref is not None and not isinstance(self.preset_ref, str):
            raise ValueError(
                f"ActionSpec.preset_ref must be a string when set: {self.action_id}"
            )
        if not isinstance(self.executable, bool):
            raise ValueError(f"ActionSpec.executable must be a bool: {self.action_id}")

    @property
    def equivalence_mode_value(self) -> str:
        if isinstance(self.equivalence_mode, EquivalenceMode):
            return self.equivalence_mode.value
        return self.equivalence_mode

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "name": self.name,
            "description": self.description,
            "params_schema": dict(self.params_schema),
            "tool_contract": self.tool_contract.to_dict(),
            "equivalence_mode": self.equivalence_mode_value,
            "estimated_runtime_sec": self.estimated_runtime_sec,
            "tags": list(self.tags),
            "preset_ref": self.preset_ref,
            "executable": self.executable,
        }

    def compact_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "name": self.name,
            "description": self.description,
            "tool_contract": self.tool_contract.to_dict(),
            "equivalence_mode": self.equivalence_mode_value,
            "estimated_runtime_sec": self.estimated_runtime_sec,
            "tags": list(self.tags),
            "preset_ref": self.preset_ref,
            "executable": self.executable,
        }


@dataclass(frozen=True)
class PreparedAction:
    spec: ActionSpec
    action_id: str
    params: Mapping[str, Any]
    attempt_key: str
    rationale: str | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.action_id != self.spec.action_id:
            raise ValueError("PreparedAction.action_id must match spec.action_id")
        if not isinstance(self.params, Mapping):
            raise ValueError("PreparedAction.params must be a mapping")
        if not isinstance(self.attempt_key, str) or not self.attempt_key:
            raise ValueError("PreparedAction.attempt_key must be a non-empty string")
        if self.rationale is not None and not isinstance(self.rationale, str):
            raise ValueError("PreparedAction.rationale must be a string when set")
        if not isinstance(self.metadata, Mapping):
            raise ValueError("PreparedAction.metadata must be a mapping")

    @property
    def tool_contract(self) -> ActionToolContract:
        return self.spec.tool_contract

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "params": dict(self.params),
            "attempt_key": self.attempt_key,
            "rationale": self.rationale,
            "metadata": _json_ready(self.metadata),
            "spec": self.spec.compact_dict(),
        }


@dataclass(frozen=True)
class ActionExecutionRequest:
    context: Any
    prepared: PreparedAction
    iteration_index: int
    measurement_before: Any
    candidate_path: Path
    vivado_session: Any
    rw_worker: Any | None = None
    critical_paths: tuple[Any, ...] = ()
    policy_thresholds: Any | None = None
    source_checkpoint_identity: Any | None = None
    artifact_dir: Path | None = None

    def __post_init__(self) -> None:
        if self.iteration_index <= 0:
            raise ValueError("ActionExecutionRequest.iteration_index must be positive")
        object.__setattr__(self, "candidate_path", Path(self.candidate_path))
        object.__setattr__(self, "critical_paths", tuple(self.critical_paths))
        if self.artifact_dir is not None:
            object.__setattr__(self, "artifact_dir", Path(self.artifact_dir))


@dataclass(frozen=True)
class ActionExecutionResult:
    action_id: str
    attempt_key: str
    mutated: bool
    candidate_path: Path | None
    candidate_source: CandidateSource
    provenance: Any | None = None
    evidence: Mapping[str, Any] = field(default_factory=dict)
    action_params: Mapping[str, Any] = field(default_factory=dict)
    failure_reason: str | None = None
    raw_result: Any | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.action_id, str) or not self.action_id:
            raise ValueError("ActionExecutionResult.action_id must be a non-empty string")
        if not isinstance(self.attempt_key, str) or not self.attempt_key:
            raise ValueError("ActionExecutionResult.attempt_key must be a non-empty string")
        if not isinstance(self.mutated, bool):
            raise ValueError("ActionExecutionResult.mutated must be a bool")
        if self.candidate_path is not None:
            object.__setattr__(self, "candidate_path", Path(self.candidate_path))
        if self.candidate_source not in {"vivado", "rapidwright", "none", "unknown"}:
            raise ValueError(
                "ActionExecutionResult.candidate_source must be one of: "
                "vivado, rapidwright, none, unknown"
            )
        if not isinstance(self.evidence, Mapping):
            raise ValueError("ActionExecutionResult.evidence must be a mapping")
        if not isinstance(self.action_params, Mapping):
            raise ValueError("ActionExecutionResult.action_params must be a mapping")
        if self.failure_reason is not None and not isinstance(self.failure_reason, str):
            raise ValueError("ActionExecutionResult.failure_reason must be a string when set")

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "attempt_key": self.attempt_key,
            "mutated": self.mutated,
            "candidate_path": None if self.candidate_path is None else str(self.candidate_path),
            "candidate_source": self.candidate_source,
            "provenance": _json_ready(self.provenance),
            "evidence": _json_ready(self.evidence),
            "action_params": dict(self.action_params),
            "failure_reason": self.failure_reason,
        }


class Action(Protocol):
    @property
    def spec(self) -> ActionSpec:
        ...

    @property
    def tool_contract(self) -> ActionToolContract:
        ...

    def prepare(
        self,
        *,
        params: Mapping[str, Any] | None = None,
        rationale: str | None = None,
        source: str | None = None,
    ) -> PreparedAction:
        ...

    def execute(self, request: ActionExecutionRequest) -> ActionExecutionResult:
        ...


def _json_ready(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, EquivalenceMode):
        return value.value
    if isinstance(value, Mapping):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_ready(item) for item in value]
    if hasattr(value, "to_dict"):
        return value.to_dict()
    return value
