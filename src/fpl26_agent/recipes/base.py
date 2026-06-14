from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Mapping, Protocol

from jsonschema import Draft202012Validator

from fpl26_agent.config import repo_root
from fpl26_agent.actions.presets import ActionPreset
from fpl26_agent.types import EquivalenceMode
from fpl26_agent.utils.json_io import read_json


RECIPE_PROVENANCE_SCHEMA_VERSION = 1
PHYSICAL_ONLY_RECIPE_EQUIVALENCE = EquivalenceMode.RECIPE_CERTIFICATE


class RecipeMutationStatus(str, Enum):
    NOT_ATTEMPTED = "NOT_ATTEMPTED"
    MUTATED_SCRATCH = "MUTATED_SCRATCH"
    FAILED = "FAILED"


class RecipeScopeKind(str, Enum):
    NONE = "none"
    PHYSOPT_DESIGN = "physopt_design"
    SELECTIVE_REROUTE = "selective_reroute"
    LOCAL_REPLACE = "local_replace"
    LOAD_SPLIT = "load_split"
    HARDBLOCK_LUT_FF_CLONE = "hardblock_lut_ff_clone"
    HARDBLOCK_NEIGHBOUR_REPAIR = "hardblock_neighbour_repair"
    DETOUR_MOVE_MENU = "detour_move_menu"
    ROUTE_REGION_REPAIR = "route_region_repair"
    HARDBLOCK_INTERFACE_REROUTE = "hardblock_interface_reroute"


@dataclass(frozen=True)
class RecipeExecutionRequest:
    candidate_id: str
    iteration: int
    catalog_entry: ActionPreset
    snapshot: Any
    scratch_checkpoint_path: Path
    contest_clock: str
    vivado_session: object
    rw_worker: object | None = None
    critical_paths: tuple[object, ...] = ()
    open_checkpoint_before_execution: bool = True
    policy_thresholds: object | None = None
    source_checkpoint_identity: object | None = None
    artifact_dir: Path | None = None

    @property
    def action_id(self) -> str:
        return self.catalog_entry.action_id

    @property
    def action_params(self) -> Mapping[str, Any]:
        return self.catalog_entry.params


@dataclass(frozen=True)
class RecipeProvenance:
    candidate_id: str
    iteration: int
    action_id: str
    preset_ref: str | None
    action_params: Mapping[str, Any]
    scratch_checkpoint_path: Path
    mutation_status: RecipeMutationStatus
    recipe_name: str
    scope_kind: RecipeScopeKind = RecipeScopeKind.NONE
    scope_data: Mapping[str, Any] = field(default_factory=dict)
    scope_digest: str | None = None
    failure_reason_code: str | None = None
    equivalence_mode: EquivalenceMode = PHYSICAL_ONLY_RECIPE_EQUIVALENCE
    recipe_version: str | None = None
    schema_version: int = RECIPE_PROVENANCE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.mutation_status == RecipeMutationStatus.FAILED and not self.failure_reason_code:
            raise ValueError("Failed recipe provenance requires a failure reason code")
        if (
            self.mutation_status != RecipeMutationStatus.FAILED
            and self.failure_reason_code is not None
        ):
            raise ValueError("Successful recipe provenance cannot carry a failure reason code")

    def to_dict(self) -> dict[str, Any]:
        scope_digest = self.scope_digest or stable_scope_digest(
            scope_kind=self.scope_kind,
            scope_data=self.scope_data,
        )
        return {
            "schema_version": self.schema_version,
            "candidate_id": self.candidate_id,
            "iteration": self.iteration,
            "action_id": self.action_id,
            "preset_ref": self.preset_ref,
            "equivalence_mode": self.equivalence_mode.value,
            "action_params": dict(self.action_params),
            "scratch_checkpoint_path": str(self.scratch_checkpoint_path),
            "mutation_status": self.mutation_status.value,
            "recipe_name": self.recipe_name,
            "recipe_version": self.recipe_version,
            "scope_kind": self.scope_kind.value,
            "scope_data": _json_ready(self.scope_data),
            "scope_digest": scope_digest,
            "failure_reason_code": self.failure_reason_code,
        }


@dataclass(frozen=True)
class RecipeExecutionResult:
    scratch_checkpoint_path: Path
    action_params: Mapping[str, Any]
    provenance: RecipeProvenance
    mutated: bool
    failure_reason_code: str | None = None
    equivalence_mode: EquivalenceMode = PHYSICAL_ONLY_RECIPE_EQUIVALENCE
    fast_gate_evidence: object | None = None
    provenance_artifact_path: Path | None = None

    def __post_init__(self) -> None:
        if self.mutated and self.failure_reason_code is not None:
            raise ValueError("Mutated recipe result cannot carry a failure reason code")
        if not self.mutated and self.failure_reason_code is None:
            raise ValueError("Unmutated recipe result requires a failure reason code")
        if self.provenance.equivalence_mode != self.equivalence_mode:
            raise ValueError("Recipe result and provenance equivalence modes must match")

    @classmethod
    def mutated_scratch(
        cls,
        *,
        scratch_checkpoint_path: str | Path,
        action_params: Mapping[str, Any],
        provenance: RecipeProvenance,
        fast_gate_evidence: object | None = None,
    ) -> RecipeExecutionResult:
        if provenance.mutation_status != RecipeMutationStatus.MUTATED_SCRATCH:
            raise ValueError("Mutated recipe results require MUTATED_SCRATCH provenance")
        return cls(
            scratch_checkpoint_path=Path(scratch_checkpoint_path),
            action_params=dict(action_params),
            provenance=provenance,
            mutated=True,
            failure_reason_code=None,
            equivalence_mode=provenance.equivalence_mode,
            fast_gate_evidence=fast_gate_evidence,
        )

    @classmethod
    def failed(
        cls,
        *,
        scratch_checkpoint_path: str | Path,
        action_params: Mapping[str, Any],
        provenance: RecipeProvenance,
        failure_reason_code: str,
    ) -> RecipeExecutionResult:
        if provenance.mutation_status != RecipeMutationStatus.FAILED:
            raise ValueError("Failed recipe results require FAILED provenance")
        if provenance.failure_reason_code != failure_reason_code:
            raise ValueError("Result and provenance failure reason codes must match")
        return cls(
            scratch_checkpoint_path=Path(scratch_checkpoint_path),
            action_params=dict(action_params),
            provenance=provenance,
            mutated=False,
            failure_reason_code=failure_reason_code,
            equivalence_mode=provenance.equivalence_mode,
        )


class Recipe(Protocol):
    name: str
    version: str
    equivalence_mode: EquivalenceMode

    def execute(self, request: RecipeExecutionRequest) -> RecipeExecutionResult:
        ...


def stable_scope_digest(
    *,
    scope_kind: RecipeScopeKind,
    scope_data: Mapping[str, Any],
) -> str:
    payload = {
        "scope_kind": scope_kind.value,
        "scope_data": _json_ready(scope_data),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "recipe-scope-sha256:" + hashlib.sha256(encoded).hexdigest()


def validate_recipe_provenance(provenance: RecipeProvenance) -> None:
    schema = read_json(repo_root() / "schemas" / "recipe_provenance.schema.json")
    Draft202012Validator(schema).validate(provenance.to_dict())


def _json_ready(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Mapping):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_json_ready(item) for item in value]
    if isinstance(value, list):
        return [_json_ready(item) for item in value]
    return value
