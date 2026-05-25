from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, TypeAlias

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
    legacy_catalog_id: str | None = None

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
        if self.legacy_catalog_id is not None and not isinstance(self.legacy_catalog_id, str):
            raise ValueError(
                f"ActionSpec.legacy_catalog_id must be a string when set: {self.action_id}"
            )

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
            "legacy_catalog_id": self.legacy_catalog_id,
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
            "legacy_catalog_id": self.legacy_catalog_id,
        }
