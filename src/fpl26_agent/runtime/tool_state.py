from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Literal

from fpl26_agent.types import CheckpointIdentity
from fpl26_agent.validation.checkpoint_lifecycle import (
    CandidateHandle,
    CandidateOutputSource,
    CheckpointLifecycle,
    EngineName,
    EngineRole,
    RecipeEngineContract,
)
from fpl26_agent.validation.checkpoint_manager import CheckpointManager


DesignEngineName = Literal["vivado", "rapidwright"]
CandidateSourceName = Literal["vivado", "rapidwright", "none", "unknown"]


class DesignEngine(str, Enum):
    VIVADO = "vivado"
    RAPIDWRIGHT = "rapidwright"


class DesignLoadState(str, Enum):
    UNKNOWN = "unknown"
    CLEAN_BEST = "clean_best"
    DIRTY_CANDIDATE = "dirty_candidate"
    SAVED_CANDIDATE = "saved_candidate"
    STALE = "stale"


@dataclass(frozen=True)
class ActionToolContract:
    reads_vivado_clean_best: bool = False
    reads_rapidwright_clean_best: bool = False
    mutates_vivado: bool = False
    mutates_rapidwright: bool = False
    candidate_source: CandidateSourceName = "unknown"
    requires_clean_reload_before_execution: bool = False
    requires_vivado_signoff_on_current_candidate: bool = True

    def __post_init__(self) -> None:
        for field_name in (
            "reads_vivado_clean_best",
            "reads_rapidwright_clean_best",
            "mutates_vivado",
            "mutates_rapidwright",
            "requires_clean_reload_before_execution",
            "requires_vivado_signoff_on_current_candidate",
        ):
            if not isinstance(getattr(self, field_name), bool):
                raise ValueError(f"ActionToolContract.{field_name} must be a bool")
        if self.candidate_source not in {"vivado", "rapidwright", "none", "unknown"}:
            raise ValueError(
                "ActionToolContract.candidate_source must be one of: "
                "vivado, rapidwright, none, unknown"
            )

    @classmethod
    def vivado_current_candidate(cls) -> ActionToolContract:
        return cls(
            reads_vivado_clean_best=True,
            mutates_vivado=True,
            candidate_source="vivado",
            requires_vivado_signoff_on_current_candidate=True,
        )

    @classmethod
    def rapidwright_damage_vivado_repair_candidate(cls) -> ActionToolContract:
        return cls(
            reads_vivado_clean_best=True,
            reads_rapidwright_clean_best=True,
            mutates_vivado=True,
            mutates_rapidwright=True,
            candidate_source="vivado",
            requires_vivado_signoff_on_current_candidate=True,
        )

    @classmethod
    def external_checkpoint_candidate(cls) -> ActionToolContract:
        return cls(
            reads_vivado_clean_best=True,
            reads_rapidwright_clean_best=True,
            candidate_source="none",
            requires_vivado_signoff_on_current_candidate=True,
        )

    @classmethod
    def from_recipe_engine_contract(
        cls,
        contract: RecipeEngineContract,
    ) -> ActionToolContract:
        return cls(
            reads_vivado_clean_best=contract.reads_vivado_best,
            reads_rapidwright_clean_best=contract.reads_rapidwright_best,
            mutates_vivado=contract.mutates_vivado,
            mutates_rapidwright=contract.mutates_rapidwright,
            candidate_source=_candidate_source_name(contract.output_source),
            requires_clean_reload_before_execution=(
                contract.requires_clean_reload_before_execution
            ),
            requires_vivado_signoff_on_current_candidate=(
                contract.requires_vivado_signoff_on_current_candidate
            ),
        )

    def to_recipe_engine_contract(self) -> RecipeEngineContract:
        return RecipeEngineContract(
            reads_vivado_best=self.reads_vivado_clean_best,
            reads_rapidwright_best=self.reads_rapidwright_clean_best,
            mutates_vivado=self.mutates_vivado,
            mutates_rapidwright=self.mutates_rapidwright,
            output_source=_candidate_output_source(self.candidate_source),
            requires_clean_reload_before_execution=(
                self.requires_clean_reload_before_execution
            ),
            requires_vivado_signoff_on_current_candidate=(
                self.requires_vivado_signoff_on_current_candidate
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "reads_vivado_clean_best": self.reads_vivado_clean_best,
            "reads_rapidwright_clean_best": self.reads_rapidwright_clean_best,
            "mutates_vivado": self.mutates_vivado,
            "mutates_rapidwright": self.mutates_rapidwright,
            "candidate_source": self.candidate_source,
            "requires_clean_reload_before_execution": (
                self.requires_clean_reload_before_execution
            ),
            "requires_vivado_signoff_on_current_candidate": (
                self.requires_vivado_signoff_on_current_candidate
            ),
        }


@dataclass(frozen=True)
class ToolStateSnapshot:
    generation_id: int | None
    durable_best: CheckpointIdentity | None
    engines: Mapping[DesignEngineName, Mapping[str, Any]]
    current_candidate: Mapping[str, Any] | None
    reload_counts: Mapping[DesignEngineName, int] = field(default_factory=dict)
    restore_count: int = 0
    promote_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "generation_id": self.generation_id,
            "durable_best": (
                None if self.durable_best is None else self.durable_best.to_dict()
            ),
            "engines": {key: dict(value) for key, value in self.engines.items()},
            "current_candidate": (
                None
                if self.current_candidate is None
                else dict(self.current_candidate)
            ),
            "reload_counts": dict(self.reload_counts),
            "restore_count": self.restore_count,
            "promote_count": self.promote_count,
        }


class ToolStateTracker:
    """Final runtime facade over the checkpoint/tool-state lifecycle."""

    def __init__(
        self,
        *,
        checkpoint_manager: CheckpointManager,
        lifecycle: CheckpointLifecycle | None = None,
        working_prefix: str = "working_best_",
    ) -> None:
        self._lifecycle = lifecycle or CheckpointLifecycle(
            checkpoint_manager=checkpoint_manager,
            working_prefix=working_prefix,
        )
        self._reload_counts: dict[DesignEngineName, int] = {
            DesignEngine.VIVADO.value: 0,
            DesignEngine.RAPIDWRIGHT.value: 0,
        }
        self._restore_count = 0
        self._promote_count = 0

    @classmethod
    def from_lifecycle(cls, lifecycle: CheckpointLifecycle) -> ToolStateTracker:
        return cls(
            checkpoint_manager=lifecycle.checkpoint_manager,
            lifecycle=lifecycle,
            working_prefix=lifecycle.working_prefix,
        )

    @property
    def lifecycle(self) -> CheckpointLifecycle:
        return self._lifecycle

    @property
    def generation_id(self) -> int | None:
        return self._lifecycle.generation_id

    def working_best_path(self, generation_id: int) -> Path:
        return self._lifecycle.working_best_path(generation_id)

    def load_initial_best(self, *, vivado_session, rw_worker=None):
        loaded = self._lifecycle.load_initial_working_best(
            vivado_session=vivado_session,
            rw_worker=rw_worker,
        )
        self._reload_counts[DesignEngine.VIVADO.value] += 1
        if loaded.rapidwright_checkpoint is not None:
            self._reload_counts[DesignEngine.RAPIDWRIGHT.value] += 1
        return loaded

    def assert_ready_for_action(
        self,
        contract: ActionToolContract | RecipeEngineContract,
    ) -> None:
        self._lifecycle.assert_ready_for_action(_recipe_contract(contract))

    def mark_action_started(
        self,
        *,
        contract: ActionToolContract | RecipeEngineContract,
        candidate_id: str | None = None,
        candidate_identity: Any | None = None,
        reason: str,
    ) -> None:
        resolved_candidate_id = candidate_id or _candidate_id_from(candidate_identity)
        self._lifecycle.mark_recipe_started(
            candidate_id=resolved_candidate_id,
            contract=_recipe_contract(contract),
            reason=reason,
        )

    def record_saved_candidate(
        self,
        *,
        candidate_id: str,
        candidate_path: str | Path,
        contract: ActionToolContract | RecipeEngineContract | None = None,
        source_engine: DesignEngine | EngineName | str | None = None,
        output_source: CandidateOutputSource | str | None = None,
    ) -> CandidateHandle:
        if contract is not None and (source_engine is None or output_source is None):
            recipe_contract = _recipe_contract(contract)
            output_source = (
                recipe_contract.output_source if output_source is None else output_source
            )
            if source_engine is None:
                source_engine = _source_engine_for_output(recipe_contract.output_source)
        return self._lifecycle.record_saved_candidate(
            candidate_id=candidate_id,
            candidate_path=candidate_path,
            source_engine=_engine_name(source_engine or DesignEngine.VIVADO),
            output_source=_output_source(output_source or CandidateOutputSource.VIVADO_CURRENT),
        )

    def mark_candidate_rejected(self, *, candidate_id: str) -> tuple[DesignEngine, ...]:
        return tuple(
            DesignEngine(engine.value)
            for engine in self._lifecycle.mark_candidate_rejected(
                candidate_id=candidate_id
            )
        )

    def promote_saved_candidate(self, *, candidate_id: str, rw_worker=None):
        record = self._lifecycle.promote_saved_candidate(
            candidate_id=candidate_id,
            rw_worker=rw_worker,
        )
        self._promote_count += 1
        for engine in record.reloaded_engines:
            self._reload_counts[engine.value] += 1
        return record

    def restore_after_rejection(self, *, vivado_session=None, rw_worker=None):
        record = self._lifecycle.restore_after_rejection(
            vivado_session=vivado_session,
            rw_worker=rw_worker,
        )
        self._restore_count += 1
        for engine in record.reloaded_engines:
            self._reload_counts[engine.value] += 1
        return record

    def current_state_snapshot(self) -> ToolStateSnapshot:
        snapshot = self._lifecycle.snapshot()
        return ToolStateSnapshot(
            generation_id=snapshot.generation_id,
            durable_best=snapshot.durable_best,
            engines={
                DesignEngine.VIVADO.value: _engine_state_dict(snapshot.vivado),
                DesignEngine.RAPIDWRIGHT.value: _engine_state_dict(
                    snapshot.rapidwright
                ),
            },
            current_candidate=_candidate_handle_dict(snapshot.current_candidate),
            reload_counts=dict(self._reload_counts),
            restore_count=self._restore_count,
            promote_count=self._promote_count,
        )


def _recipe_contract(
    contract: ActionToolContract | RecipeEngineContract,
) -> RecipeEngineContract:
    if isinstance(contract, RecipeEngineContract):
        return contract
    return contract.to_recipe_engine_contract()


def _candidate_source_name(source: CandidateOutputSource) -> CandidateSourceName:
    if source == CandidateOutputSource.VIVADO_CURRENT:
        return "vivado"
    if source == CandidateOutputSource.RAPIDWRIGHT_CURRENT:
        return "rapidwright"
    if source == CandidateOutputSource.EXTERNAL_DCP:
        return "none"
    return "unknown"


def _candidate_output_source(source: CandidateSourceName) -> CandidateOutputSource:
    if source == "vivado":
        return CandidateOutputSource.VIVADO_CURRENT
    if source == "rapidwright":
        return CandidateOutputSource.RAPIDWRIGHT_CURRENT
    return CandidateOutputSource.EXTERNAL_DCP


def _source_engine_for_output(output_source: CandidateOutputSource) -> EngineName:
    if output_source == CandidateOutputSource.RAPIDWRIGHT_CURRENT:
        return EngineName.RAPIDWRIGHT
    return EngineName.VIVADO


def _engine_name(engine: DesignEngine | EngineName | str) -> EngineName:
    value = engine.value if isinstance(engine, Enum) else str(engine)
    if value == EngineName.VIVADO.value:
        return EngineName.VIVADO
    if value == EngineName.RAPIDWRIGHT.value:
        return EngineName.RAPIDWRIGHT
    raise ValueError(f"Unsupported design engine: {value}")


def _output_source(source: CandidateOutputSource | str) -> CandidateOutputSource:
    if isinstance(source, CandidateOutputSource):
        return source
    return CandidateOutputSource(str(source))


def _candidate_id_from(candidate_identity: Any | None) -> str:
    if candidate_identity is None:
        raise ValueError("candidate_id or candidate_identity is required")
    value = getattr(candidate_identity, "candidate_id", None)
    return str(value if value is not None else candidate_identity)


def _engine_state_dict(state) -> dict[str, Any]:
    return {
        "state": DesignLoadState(state.role.value).value,
        "generation_id": state.generation_id,
        "checkpoint": (
            None if state.checkpoint is None else state.checkpoint.to_dict()
        ),
        "restore_checkpoint": (
            None
            if state.restore_checkpoint is None
            else state.restore_checkpoint.to_dict()
        ),
        "candidate_id": state.candidate_id,
        "reason": state.reason,
    }


def _candidate_handle_dict(candidate: CandidateHandle | None) -> dict[str, Any] | None:
    if candidate is None:
        return None
    return {
        "candidate_id": candidate.candidate_id,
        "generation_id": candidate.generation_id,
        "path": str(candidate.path),
        "identity": candidate.identity.to_dict(),
        "source_engine": candidate.source_engine.value,
        "output_source": candidate.output_source.value,
    }


__all__ = [
    "ActionToolContract",
    "CandidateSourceName",
    "DesignEngine",
    "DesignEngineName",
    "DesignLoadState",
    "ToolStateSnapshot",
    "ToolStateTracker",
]
