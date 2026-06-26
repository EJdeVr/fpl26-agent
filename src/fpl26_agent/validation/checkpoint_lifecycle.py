from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path

from fpl26_agent.types import CheckpointIdentity
from fpl26_agent.validation.checkpoint_manager import (
    CheckpointManager,
    checkpoint_edif_path,
    copy_checkpoint,
    discard_checkpoint_bundle,
    fingerprint_checkpoint,
    identity_from_rw_response,
)


class CheckpointLifecycleError(RuntimeError):
    pass


class EngineName(str, Enum):
    VIVADO = "vivado"
    RAPIDWRIGHT = "rapidwright"


class EngineRole(str, Enum):
    CLEAN_BEST = "clean_best"
    DIRTY_CANDIDATE = "dirty_candidate"
    SAVED_CANDIDATE = "saved_candidate"
    STALE = "stale"
    UNKNOWN = "unknown"


class CandidateOutputSource(str, Enum):
    VIVADO_CURRENT = "vivado_current"
    RAPIDWRIGHT_CURRENT = "rapidwright_current"
    EXTERNAL_DCP = "external_dcp"


@dataclass(frozen=True)
class RecipeEngineContract:
    reads_vivado_best: bool = False
    reads_rapidwright_best: bool = False
    mutates_vivado: bool = False
    mutates_rapidwright: bool = False
    output_source: CandidateOutputSource = CandidateOutputSource.EXTERNAL_DCP
    requires_clean_reload_before_execution: bool = False
    requires_vivado_signoff_on_current_candidate: bool = True

    @classmethod
    def vivado_current_candidate(cls) -> RecipeEngineContract:
        return cls(
            reads_vivado_best=True,
            mutates_vivado=True,
            output_source=CandidateOutputSource.VIVADO_CURRENT,
            requires_vivado_signoff_on_current_candidate=True,
        )

    @classmethod
    def rapidwright_damage_vivado_repair_candidate(cls) -> RecipeEngineContract:
        return cls(
            reads_vivado_best=True,
            reads_rapidwright_best=True,
            mutates_vivado=True,
            mutates_rapidwright=True,
            output_source=CandidateOutputSource.VIVADO_CURRENT,
            requires_vivado_signoff_on_current_candidate=True,
        )

    @classmethod
    def rapidwright_current_candidate(cls) -> RecipeEngineContract:
        raise CheckpointLifecycleError(
            "contracts with RapidWright current-candidate output are not "
            "supported by this tool-state implementation"
        )

    def unsupported_contract_reason(self) -> str | None:
        if self.requires_clean_reload_before_execution:
            return (
                "requires_clean_reload_before_execution is not supported by "
                "this tool-state implementation"
            )
        if not self.requires_vivado_signoff_on_current_candidate:
            return (
                "contracts that skip Vivado current-candidate signoff are "
                "not supported by this tool-state implementation"
            )
        if self.output_source == CandidateOutputSource.RAPIDWRIGHT_CURRENT:
            return (
                "contracts with RapidWright current-candidate output are not "
                "supported by this tool-state implementation"
            )
        return None

    @property
    def read_engines(self) -> tuple[EngineName, ...]:
        engines: list[EngineName] = []
        if self.reads_vivado_best:
            engines.append(EngineName.VIVADO)
        if self.reads_rapidwright_best:
            engines.append(EngineName.RAPIDWRIGHT)
        return tuple(engines)

    @property
    def mutated_engines(self) -> tuple[EngineName, ...]:
        engines: list[EngineName] = []
        if self.mutates_vivado:
            engines.append(EngineName.VIVADO)
        if self.mutates_rapidwright:
            engines.append(EngineName.RAPIDWRIGHT)
        return tuple(engines)


@dataclass(frozen=True)
class EngineState:
    role: EngineRole
    generation_id: int | None = None
    checkpoint: CheckpointIdentity | None = None
    restore_checkpoint: CheckpointIdentity | None = None
    candidate_id: str | None = None
    reason: str | None = None

    @classmethod
    def unknown(cls, *, reason: str = "uninitialized") -> EngineState:
        return cls(role=EngineRole.UNKNOWN, reason=reason)

    @classmethod
    def clean_best(
        cls,
        *,
        generation_id: int,
        checkpoint: CheckpointIdentity,
    ) -> EngineState:
        return cls(
            role=EngineRole.CLEAN_BEST,
            generation_id=generation_id,
            checkpoint=checkpoint,
        )

    def require_clean_best(self, *, engine: EngineName, generation_id: int) -> None:
        if self.role != EngineRole.CLEAN_BEST:
            raise CheckpointLifecycleError(
                f"{engine.value} must be on clean best, got {self.role.value}"
            )
        if self.generation_id != generation_id:
            raise CheckpointLifecycleError(
                f"{engine.value} generation mismatch: "
                f"expected {generation_id}, got {self.generation_id}"
            )
        if self.checkpoint is None:
            raise CheckpointLifecycleError(
                f"{engine.value} clean-best state is missing a checkpoint identity"
            )

    def require_candidate(self, *, engine: EngineName, candidate_id: str) -> None:
        if self.role not in {EngineRole.DIRTY_CANDIDATE, EngineRole.SAVED_CANDIDATE}:
            raise CheckpointLifecycleError(
                f"{engine.value} is not on a candidate state: {self.role.value}"
            )
        if self.candidate_id != candidate_id:
            raise CheckpointLifecycleError(
                f"{engine.value} candidate mismatch: "
                f"expected {candidate_id!r}, got {self.candidate_id!r}"
            )


@dataclass(frozen=True)
class CandidateHandle:
    candidate_id: str
    generation_id: int
    path: Path
    identity: CheckpointIdentity
    source_engine: EngineName
    output_source: CandidateOutputSource


@dataclass(frozen=True)
class LifecycleSnapshot:
    generation_id: int | None
    durable_best: CheckpointIdentity | None
    vivado: EngineState
    rapidwright: EngineState
    current_candidate: CandidateHandle | None

    def ready_for_action(self, contract: RecipeEngineContract) -> bool:
        if self.generation_id is None:
            return False
        if contract.unsupported_contract_reason() is not None:
            return False
        for engine in contract.read_engines:
            state = self.vivado if engine == EngineName.VIVADO else self.rapidwright
            if state.role != EngineRole.CLEAN_BEST:
                return False
            if state.generation_id != self.generation_id:
                return False
            if state.checkpoint is None:
                return False
        return True


@dataclass(frozen=True)
class InitialBestLoad:
    generation_id: int
    durable_best: CheckpointIdentity
    vivado_checkpoint: CheckpointIdentity
    rapidwright_checkpoint: CheckpointIdentity | None


@dataclass(frozen=True)
class RejectionRestore:
    generation_id: int
    reloaded_engines: tuple[EngineName, ...]
    vivado_checkpoint: CheckpointIdentity | None
    rapidwright_checkpoint: CheckpointIdentity | None


@dataclass(frozen=True)
class PromotionRecord:
    previous_generation_id: int
    generation_id: int
    candidate: CandidateHandle
    durable_best: CheckpointIdentity
    reloaded_engines: tuple[EngineName, ...]


@dataclass(frozen=True)
class PathBasedReloadRecord:
    generation_id: int
    durable_best: CheckpointIdentity
    reloaded_engines: tuple[EngineName, ...]
    rapidwright_loaded: bool


@dataclass(frozen=True)
class PathBasedPromotionRecord:
    previous_generation_id: int | None
    generation_id: int
    durable_best: CheckpointIdentity
    reloaded_engines: tuple[EngineName, ...]
    rapidwright_loaded: bool


class CheckpointLifecycle:
    """High-level checkpoint state above literal Vivado/RapidWright methods."""

    def __init__(
        self,
        *,
        checkpoint_manager: CheckpointManager,
        working_prefix: str = "working_best_",
    ) -> None:
        self.checkpoint_manager = checkpoint_manager
        self.working_prefix = working_prefix
        self._generation_id: int | None = None
        self._durable_best: CheckpointIdentity | None = None
        self._vivado = EngineState.unknown()
        self._rapidwright = EngineState.unknown()
        self._current_candidate: CandidateHandle | None = None

    @property
    def generation_id(self) -> int | None:
        return self._generation_id

    @property
    def durable_best(self) -> CheckpointIdentity | None:
        return self._durable_best

    @property
    def vivado(self) -> EngineState:
        return self._vivado

    @property
    def rapidwright(self) -> EngineState:
        return self._rapidwright

    @property
    def current_candidate(self) -> CandidateHandle | None:
        return self._current_candidate

    def snapshot(self) -> LifecycleSnapshot:
        return LifecycleSnapshot(
            generation_id=self._generation_id,
            durable_best=self._durable_best,
            vivado=self._vivado,
            rapidwright=self._rapidwright,
            current_candidate=self._current_candidate,
        )

    def load_initial_working_best(
        self,
        *,
        vivado_session,
        rw_worker=None,
    ) -> InitialBestLoad:
        official = self.checkpoint_manager.official_output
        if not official.is_file():
            raise FileNotFoundError(f"Official output not found: {official}")
        generation_id = 0
        durable_identity = fingerprint_checkpoint(official)
        working_path = self.working_best_path(generation_id)
        copy_checkpoint(official, working_path)
        working_identity = fingerprint_checkpoint(working_path)
        _require_same_checkpoint_bytes(
            durable_identity,
            working_identity,
            context="initial working best copy",
        )

        vivado_session.open_checkpoint(working_path)
        rw_identity: CheckpointIdentity | None = None
        if rw_worker is not None:
            if not checkpoint_edif_path(working_path).is_file():
                vivado_session.ensure_checkpoint_edif_sidecar(working_path)
            response = rw_worker.reload_from(working_path)
            rw_identity = identity_from_rw_response(response.result)
            if rw_identity != working_identity:
                raise CheckpointLifecycleError(
                    "RapidWright initial working-best identity mismatch: "
                    f"expected {working_identity.to_dict()}, got {rw_identity.to_dict()}"
                )

        self._generation_id = generation_id
        self._durable_best = durable_identity
        self._vivado = EngineState.clean_best(
            generation_id=generation_id,
            checkpoint=working_identity,
        )
        self._rapidwright = (
            EngineState.unknown(reason="rw_worker_not_loaded")
            if rw_identity is None
            else EngineState.clean_best(
                generation_id=generation_id,
                checkpoint=rw_identity,
            )
        )
        self._current_candidate = None
        return InitialBestLoad(
            generation_id=generation_id,
            durable_best=durable_identity,
            vivado_checkpoint=working_identity,
            rapidwright_checkpoint=rw_identity,
        )

    def working_best_path(self, generation_id: int) -> Path:
        if generation_id < 0:
            raise ValueError("generation_id must be non-negative")
        return (
            self.checkpoint_manager.scratch_root
            / f"{self.working_prefix}{generation_id}.dcp"
        ).resolve()

    def assert_ready_for_action(self, contract: RecipeEngineContract) -> None:
        unsupported_reason = contract.unsupported_contract_reason()
        if unsupported_reason is not None:
            raise CheckpointLifecycleError(unsupported_reason)
        if not self.snapshot().ready_for_action(contract):
            raise CheckpointLifecycleError(
                "Required engine state is not clean best for the current generation"
            )

    def mark_recipe_started(
        self,
        *,
        candidate_id: str,
        contract: RecipeEngineContract,
        reason: str,
    ) -> None:
        self.assert_ready_for_action(contract)
        generation_id = self._require_generation()
        for engine in contract.mutated_engines:
            if engine == EngineName.VIVADO:
                self._vivado = EngineState(
                    role=EngineRole.DIRTY_CANDIDATE,
                    generation_id=generation_id,
                    checkpoint=self._vivado.checkpoint,
                    restore_checkpoint=self._vivado.checkpoint,
                    candidate_id=candidate_id,
                    reason=reason,
                )
            else:
                self._rapidwright = EngineState(
                    role=EngineRole.DIRTY_CANDIDATE,
                    generation_id=generation_id,
                    checkpoint=self._rapidwright.checkpoint,
                    restore_checkpoint=self._rapidwright.checkpoint,
                    candidate_id=candidate_id,
                    reason=reason,
                )

    def mark_vivado_dirty(self, *, candidate_id: str, reason: str) -> EngineState:
        contract = RecipeEngineContract(
            reads_vivado_best=True,
            mutates_vivado=True,
            output_source=CandidateOutputSource.VIVADO_CURRENT,
        )
        self.mark_recipe_started(
            candidate_id=candidate_id,
            contract=contract,
            reason=reason,
        )
        return self._vivado

    def mark_rapidwright_dirty(self, *, candidate_id: str, reason: str) -> EngineState:
        raise CheckpointLifecycleError(
            "RapidWright dirty/current-candidate lifecycle support is not "
            "supported by this tool-state implementation"
        )

    def record_saved_candidate(
        self,
        *,
        candidate_id: str,
        candidate_path: str | Path,
        source_engine: EngineName,
        output_source: CandidateOutputSource,
    ) -> CandidateHandle:
        if (
            source_engine == EngineName.RAPIDWRIGHT
            or output_source == CandidateOutputSource.RAPIDWRIGHT_CURRENT
        ):
            raise CheckpointLifecycleError(
                "RapidWright-current saved candidates are not supported by "
                "this tool-state implementation"
            )
        if source_engine != EngineName.VIVADO or output_source != CandidateOutputSource.VIVADO_CURRENT:
            raise CheckpointLifecycleError(
                "saved candidates must be sourced from the current Vivado design"
            )
        generation_id = self._require_generation()
        state = self._state_for(source_engine)
        state.require_candidate(engine=source_engine, candidate_id=candidate_id)
        candidate = CandidateHandle(
            candidate_id=candidate_id,
            generation_id=generation_id,
            path=Path(candidate_path).resolve(),
            identity=fingerprint_checkpoint(candidate_path),
            source_engine=source_engine,
            output_source=output_source,
        )
        saved_state = replace(
            state,
            role=EngineRole.SAVED_CANDIDATE,
            checkpoint=candidate.identity,
            restore_checkpoint=state.restore_checkpoint or state.checkpoint,
        )
        self._set_state_for(source_engine, saved_state)
        self._current_candidate = candidate
        return candidate

    def mark_candidate_rejected(self, *, candidate_id: str) -> tuple[EngineName, ...]:
        if self._current_candidate is not None:
            self._require_candidate(candidate_id)
        elif not any(
            state.role in {EngineRole.DIRTY_CANDIDATE, EngineRole.SAVED_CANDIDATE}
            and state.candidate_id == candidate_id
            for state in (self._vivado, self._rapidwright)
        ):
            raise CheckpointLifecycleError("No current candidate is recorded")
        stale_engines: list[EngineName] = []
        for engine, state in (
            (EngineName.VIVADO, self._vivado),
            (EngineName.RAPIDWRIGHT, self._rapidwright),
        ):
            if state.role in {EngineRole.DIRTY_CANDIDATE, EngineRole.SAVED_CANDIDATE}:
                if state.candidate_id != candidate_id:
                    raise CheckpointLifecycleError(
                        f"{engine.value} is on a different candidate: "
                        f"{state.candidate_id!r}"
                    )
                self._set_state_for(
                    engine,
                    EngineState(
                        role=EngineRole.STALE,
                        generation_id=state.generation_id,
                        checkpoint=state.checkpoint,
                        restore_checkpoint=state.restore_checkpoint,
                        reason="candidate_rejected",
                    ),
                )
                stale_engines.append(engine)
        self._current_candidate = None
        return tuple(stale_engines)

    def restore_after_rejection(
        self,
        *,
        vivado_session=None,
        rw_worker=None,
    ) -> RejectionRestore:
        generation_id = self._require_generation()
        reloaded: list[EngineName] = []
        vivado_identity = self._vivado.checkpoint
        rw_identity = self._rapidwright.checkpoint

        if self._vivado.role != EngineRole.CLEAN_BEST:
            if vivado_session is None:
                raise CheckpointLifecycleError("Vivado reload is required after rejection")
            restore_identity = self._restore_identity_for(EngineName.VIVADO)
            vivado_session.open_checkpoint(restore_identity.path)
            self._vivado = EngineState.clean_best(
                generation_id=generation_id,
                checkpoint=restore_identity,
            )
            vivado_identity = restore_identity
            reloaded.append(EngineName.VIVADO)

        if self._rapidwright.role != EngineRole.CLEAN_BEST:
            if rw_worker is None:
                raise CheckpointLifecycleError(
                    "RapidWright reload is required after rejection"
                )
            restore_identity = self._restore_identity_for(EngineName.RAPIDWRIGHT)
            response = rw_worker.reload_from(restore_identity.path)
            rw_identity = identity_from_rw_response(response.result)
            if rw_identity != restore_identity:
                raise CheckpointLifecycleError(
                    "RapidWright rejection-restore identity mismatch: "
                    f"expected {restore_identity.to_dict()}, got {rw_identity.to_dict()}"
                )
            self._rapidwright = EngineState.clean_best(
                generation_id=generation_id,
                checkpoint=rw_identity,
            )
            reloaded.append(EngineName.RAPIDWRIGHT)

        for engine, state in (
            (EngineName.VIVADO, self._vivado),
            (EngineName.RAPIDWRIGHT, self._rapidwright),
        ):
            if state.role in {
                EngineRole.DIRTY_CANDIDATE,
                EngineRole.SAVED_CANDIDATE,
                EngineRole.STALE,
            }:
                raise CheckpointLifecycleError(
                    f"{engine.value} remains {state.role.value} after rejection restore"
                )
            if state.role == EngineRole.CLEAN_BEST:
                state.require_clean_best(engine=engine, generation_id=generation_id)
        return RejectionRestore(
            generation_id=generation_id,
            reloaded_engines=tuple(reloaded),
            vivado_checkpoint=vivado_identity,
            rapidwright_checkpoint=rw_identity,
        )

    def promote_saved_candidate(
        self,
        *,
        candidate_id: str,
        rw_worker=None,
    ) -> PromotionRecord:
        candidate = self._require_candidate(candidate_id)
        previous_generation = self._require_generation()
        source_state = self._state_for(candidate.source_engine)
        if source_state.role != EngineRole.SAVED_CANDIDATE:
            raise CheckpointLifecycleError(
                f"{candidate.source_engine.value} is not on a saved candidate"
            )
        official = self.checkpoint_manager.official_output
        if not official.is_file():
            raise FileNotFoundError(f"Official output not found: {official}")
        backup = official.with_name(f".{official.name}.pre_promote_lifecycle")
        previous_durable = self._durable_best
        previous_vivado = self._vivado
        previous_rapidwright = self._rapidwright
        previous_candidate = self._current_candidate
        rw_reload_attempted = False
        copy_checkpoint(official, backup)
        try:
            copy_checkpoint(candidate.path, official)
            durable_identity = fingerprint_checkpoint(official)
            _require_same_checkpoint_bytes(
                candidate.identity,
                durable_identity,
                context="candidate promotion copy",
            )

            new_generation = previous_generation + 1
            self._generation_id = new_generation
            self._durable_best = durable_identity
            self._current_candidate = None
            reloaded: list[EngineName] = []

            self._set_state_for(
                candidate.source_engine,
                EngineState.clean_best(
                    generation_id=new_generation,
                    checkpoint=candidate.identity,
                ),
            )
            other_engine = (
                EngineName.RAPIDWRIGHT
                if candidate.source_engine == EngineName.VIVADO
                else EngineName.VIVADO
            )
            other_state = self._state_for(other_engine)
            if other_state.role == EngineRole.CLEAN_BEST:
                self._set_state_for(
                    other_engine,
                    EngineState(
                        role=EngineRole.STALE,
                        generation_id=previous_generation,
                        checkpoint=other_state.checkpoint,
                        reason="missed_promoted_candidate",
                    ),
                )

            if candidate.source_engine == EngineName.VIVADO and rw_worker is not None:
                rw_reload_attempted = True
                response = rw_worker.reload_from(official)
                rw_identity = identity_from_rw_response(response.result)
                if rw_identity != durable_identity:
                    raise CheckpointLifecycleError(
                        "RapidWright post-promotion identity mismatch: "
                        f"expected {durable_identity.to_dict()}, got {rw_identity.to_dict()}"
                    )
                self._rapidwright = EngineState.clean_best(
                    generation_id=new_generation,
                    checkpoint=rw_identity,
                )
                reloaded.append(EngineName.RAPIDWRIGHT)

            return PromotionRecord(
                previous_generation_id=previous_generation,
                generation_id=new_generation,
                candidate=candidate,
                durable_best=durable_identity,
                reloaded_engines=tuple(reloaded),
            )
        except Exception as exc:
            restore_error: Exception | None = None
            try:
                copy_checkpoint(backup, official)
            except Exception as restore_exc:
                restore_error = restore_exc
            if restore_error is None:
                self._generation_id = previous_generation
                self._durable_best = previous_durable
                self._vivado = previous_vivado
                self._rapidwright = (
                    EngineState(
                        role=EngineRole.STALE,
                        generation_id=previous_rapidwright.generation_id,
                        checkpoint=previous_rapidwright.checkpoint,
                        restore_checkpoint=(
                            previous_rapidwright.restore_checkpoint
                            or previous_rapidwright.checkpoint
                        ),
                        reason="promotion_rw_reload_failed",
                    )
                    if rw_reload_attempted
                    else previous_rapidwright
                )
                self._current_candidate = previous_candidate
            else:
                self._generation_id = previous_generation
                self._durable_best = None
                self._vivado = EngineState.unknown(reason="promotion_restore_failed")
                self._rapidwright = EngineState.unknown(reason="promotion_restore_failed")
                self._current_candidate = None
                exc.add_note(
                    f"Official output restore failed after lifecycle promotion error: {restore_error}"
                )
            raise CheckpointLifecycleError(
                "Lifecycle promotion failed; official_output.dcp was restored "
                "to the previous checkpoint"
                if restore_error is None
                else "Lifecycle promotion failed and official_output.dcp restore failed"
            ) from exc
        finally:
            discard_checkpoint_bundle(backup)

    def record_path_based_official_reload(
        self,
        *,
        rw_worker_loaded: bool,
        reason: str = "path_based_official_reload",
    ) -> PathBasedReloadRecord:
        """Reconcile lifecycle after a path-based rollback/reload clobbered tools."""

        generation_id = self._generation_id if self._generation_id is not None else 0
        official_identity = fingerprint_checkpoint(self.checkpoint_manager.official_output)
        self._generation_id = generation_id
        self._durable_best = official_identity
        self._vivado = EngineState.clean_best(
            generation_id=generation_id,
            checkpoint=official_identity,
        )
        self._rapidwright = (
            EngineState.clean_best(
                generation_id=generation_id,
                checkpoint=official_identity,
            )
            if rw_worker_loaded
            else EngineState.unknown(reason=f"{reason}_rw_not_loaded")
        )
        self._current_candidate = None
        reloaded = [EngineName.VIVADO]
        if rw_worker_loaded:
            reloaded.append(EngineName.RAPIDWRIGHT)
        return PathBasedReloadRecord(
            generation_id=generation_id,
            durable_best=official_identity,
            reloaded_engines=tuple(reloaded),
            rapidwright_loaded=rw_worker_loaded,
        )

    def record_path_based_promotion(
        self,
        *,
        rw_worker_loaded: bool,
        reason: str = "path_based_promotion",
    ) -> PathBasedPromotionRecord:
        """Reconcile lifecycle after CheckpointManager path-based promotion."""

        previous_generation = self._generation_id
        generation_id = 0 if previous_generation is None else previous_generation + 1
        official_identity = fingerprint_checkpoint(self.checkpoint_manager.official_output)
        self._generation_id = generation_id
        self._durable_best = official_identity
        self._vivado = EngineState.clean_best(
            generation_id=generation_id,
            checkpoint=official_identity,
        )
        self._rapidwright = (
            EngineState.clean_best(
                generation_id=generation_id,
                checkpoint=official_identity,
            )
            if rw_worker_loaded
            else EngineState.unknown(reason=f"{reason}_rw_not_loaded")
        )
        self._current_candidate = None
        reloaded = [EngineName.VIVADO]
        if rw_worker_loaded:
            reloaded.append(EngineName.RAPIDWRIGHT)
        return PathBasedPromotionRecord(
            previous_generation_id=previous_generation,
            generation_id=generation_id,
            durable_best=official_identity,
            reloaded_engines=tuple(reloaded),
            rapidwright_loaded=rw_worker_loaded,
        )

    def mark_path_based_state_unknown(self, *, reason: str) -> None:
        self._vivado = EngineState.unknown(reason=reason)
        self._rapidwright = EngineState.unknown(reason=reason)
        self._current_candidate = None

    def mark_engine_unknown(self, engine: EngineName, *, reason: str) -> None:
        self._set_state_for(engine, EngineState.unknown(reason=reason))

    def feature_checkpoint_identity(self) -> CheckpointIdentity:
        generation_id = self._require_generation()
        self._rapidwright.require_clean_best(
            engine=EngineName.RAPIDWRIGHT,
            generation_id=generation_id,
        )
        assert self._rapidwright.checkpoint is not None
        return self._rapidwright.checkpoint

    def current_vivado_candidate_valid(self, *, candidate_id: str) -> bool:
        if self._current_candidate is None:
            return False
        if self._current_candidate.candidate_id != candidate_id:
            return False
        return (
            self._current_candidate.source_engine == EngineName.VIVADO
            and self._current_candidate.output_source
            == CandidateOutputSource.VIVADO_CURRENT
            and self._vivado.role == EngineRole.SAVED_CANDIDATE
            and self._vivado.candidate_id == candidate_id
            and self._vivado.checkpoint == self._current_candidate.identity
        )

    def current_vivado_clean_best_valid(self) -> bool:
        if self._generation_id is None:
            return False
        return (
            self._vivado.role == EngineRole.CLEAN_BEST
            and self._vivado.generation_id == self._generation_id
            and self._vivado.checkpoint is not None
            and self._durable_best is not None
            and same_checkpoint_bytes(self._vivado.checkpoint, self._durable_best)
        )

    def _restore_identity_for(self, engine: EngineName) -> CheckpointIdentity:
        state = self._state_for(engine)
        if state.checkpoint is not None and state.generation_id == self._generation_id:
            restore_checkpoint = state.restore_checkpoint or state.checkpoint
            clean_path = self.working_best_path(state.generation_id)
            if restore_checkpoint.path == clean_path and clean_path.is_file():
                return restore_checkpoint
        if self._durable_best is None:
            raise CheckpointLifecycleError("No durable best identity is recorded")
        return self._durable_best

    def _require_candidate(self, candidate_id: str) -> CandidateHandle:
        if self._current_candidate is None:
            raise CheckpointLifecycleError("No current candidate is recorded")
        if self._current_candidate.candidate_id != candidate_id:
            raise CheckpointLifecycleError(
                f"Current candidate mismatch: expected {candidate_id!r}, "
                f"got {self._current_candidate.candidate_id!r}"
            )
        return self._current_candidate

    def _require_generation(self) -> int:
        if self._generation_id is None:
            raise CheckpointLifecycleError("No best generation is loaded")
        return self._generation_id

    def _state_for(self, engine: EngineName) -> EngineState:
        if engine == EngineName.VIVADO:
            return self._vivado
        if engine == EngineName.RAPIDWRIGHT:
            return self._rapidwright
        raise ValueError(f"Unsupported engine: {engine}")

    def _set_state_for(self, engine: EngineName, state: EngineState) -> None:
        if engine == EngineName.VIVADO:
            self._vivado = state
        elif engine == EngineName.RAPIDWRIGHT:
            self._rapidwright = state
        else:
            raise ValueError(f"Unsupported engine: {engine}")


def same_checkpoint_bytes(left: CheckpointIdentity, right: CheckpointIdentity) -> bool:
    return left.byte_count == right.byte_count and left.sha256 == right.sha256


def _require_same_checkpoint_bytes(
    left: CheckpointIdentity,
    right: CheckpointIdentity,
    *,
    context: str,
) -> None:
    if not same_checkpoint_bytes(left, right):
        raise CheckpointLifecycleError(
            f"Checkpoint byte identity mismatch during {context}: "
            f"left={left.to_dict()}, right={right.to_dict()}"
        )
