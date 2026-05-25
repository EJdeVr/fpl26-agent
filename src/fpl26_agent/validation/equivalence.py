from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Protocol

from fpl26_agent.types import (
    CheckpointIdentity,
    EquivalenceMode,
    EquivalenceOutcome,
    EquivalenceReasonCode,
    EquivalenceResult,
)
from fpl26_agent.utils.json_io import write_json_atomic
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint
from fpl26_agent.validation.edif_semantics import (
    EdifSemanticError,
    canonicalize_edif_semantics,
)
from fpl26_agent.validation.recipe_certificates import (
    PHYSICAL_ONLY_CERTIFICATE_METHOD,
    REPLICATION_CERTIFICATE_METHOD,
    supports_physical_only_recipe_certificate,
    supports_replication_certificate,
    validate_physical_only_recipe_certificate,
    validate_replication_certificate,
)


LOGICAL_FINGERPRINT_METHOD = "vivado_write_edif_logical_semantic_v3"


class LogicalEdifExporter(Protocol):
    def write_logical_edif(
        self,
        checkpoint_path: str | Path,
        edif_path: str | Path,
    ) -> object:
        ...


class CurrentLogicalEdifExporter(LogicalEdifExporter, Protocol):
    def write_logical_edif_current(
        self,
        edif_path: str | Path,
    ) -> object:
        ...


@dataclass(frozen=True)
class EquivalencePlaceholderResult:
    required: bool
    mode: EquivalenceMode
    ok: bool | None
    outcome: EquivalenceOutcome
    artifact_path: Path | None = None
    failure_reason: str | None = None


@dataclass(frozen=True)
class LogicalFingerprint:
    checkpoint_path: Path
    fingerprint: str
    method: str
    source_edif_path: Path
    canonical_edif_path: Path
    canonical_byte_count: int
    canonical_token_count: int

    def to_dict(self) -> dict[str, object]:
        return {
            "checkpoint_path": str(self.checkpoint_path),
            "fingerprint": self.fingerprint,
            "method": self.method,
            "source_edif_path": str(self.source_edif_path),
            "canonical_edif_path": str(self.canonical_edif_path),
            "canonical_byte_count": self.canonical_byte_count,
            "canonical_token_count": self.canonical_token_count,
        }


@dataclass(frozen=True)
class LogicalFingerprintArtifactPaths:
    source_edif_path: Path
    canonical_edif_path: Path


class LogicalFingerprintError(RuntimeError):
    pass


@dataclass(frozen=True)
class OfficialLogicalFingerprintCacheLookup:
    identity: CheckpointIdentity
    fingerprint: LogicalFingerprint | None
    reused: bool
    reason: str


class OfficialLogicalFingerprintCache:
    """Caches the current official checkpoint's logical EDIF fingerprint.

    The checkpoint identity is only a stale-cache guard. Logical equivalence
    remains the EDIF-derived fingerprint comparison.
    """

    def __init__(self) -> None:
        self._identity: CheckpointIdentity | None = None
        self._fingerprint: LogicalFingerprint | None = None

    @property
    def identity(self) -> CheckpointIdentity | None:
        return self._identity

    @property
    def fingerprint(self) -> LogicalFingerprint | None:
        return self._fingerprint

    def lookup(
        self,
        checkpoint_path: str | Path,
    ) -> OfficialLogicalFingerprintCacheLookup:
        identity = fingerprint_checkpoint(checkpoint_path)
        if self._identity is None or self._fingerprint is None:
            return OfficialLogicalFingerprintCacheLookup(
                identity=identity,
                fingerprint=None,
                reused=False,
                reason="cache_missing",
            )
        if self._identity != identity:
            self.invalidate()
            return OfficialLogicalFingerprintCacheLookup(
                identity=identity,
                fingerprint=None,
                reused=False,
                reason="cache_stale_identity",
            )
        if not logical_fingerprint_evidence_exists(self._fingerprint):
            self.invalidate()
            return OfficialLogicalFingerprintCacheLookup(
                identity=identity,
                fingerprint=None,
                reused=False,
                reason="cache_evidence_missing",
            )
        return OfficialLogicalFingerprintCacheLookup(
            identity=identity,
            fingerprint=self._fingerprint,
            reused=True,
            reason="cache_hit",
        )

    def store(
        self,
        *,
        identity: CheckpointIdentity,
        fingerprint: LogicalFingerprint,
    ) -> None:
        if not logical_fingerprint_evidence_exists(fingerprint):
            raise LogicalFingerprintError(
                "Cannot cache official logical fingerprint without raw and canonical evidence"
            )
        self._identity = identity
        self._fingerprint = _fingerprint_for_checkpoint(fingerprint, identity.path)

    def update_from_promoted_equivalence(
        self,
        *,
        result: EquivalenceResult,
        official_checkpoint: str | Path,
    ) -> bool:
        if (
            result.mode != EquivalenceMode.EXACT_LOGICAL_HASH
            or result.ok is not True
            or result.artifact_path is None
            or result.after_logical_fingerprint is None
        ):
            self.invalidate()
            return False
        try:
            payload = json.loads(Path(result.artifact_path).read_text(encoding="utf-8"))
            after = _logical_fingerprint_from_mapping(payload.get("after"))
            if after.fingerprint != result.after_logical_fingerprint:
                raise LogicalFingerprintError(
                    "Promoted equivalence artifact after-fingerprint mismatch"
                )
            identity = fingerprint_checkpoint(official_checkpoint)
            self.store(identity=identity, fingerprint=after)
        except Exception:
            self.invalidate()
            return False
        return True

    def invalidate(self) -> None:
        self._identity = None
        self._fingerprint = None


def not_run() -> EquivalencePlaceholderResult:
    return EquivalencePlaceholderResult(
        required=False,
        mode=EquivalenceMode.NOT_RUN,
        ok=None,
        outcome=EquivalenceOutcome.NOT_RUN,
    )


def physical_only_required() -> EquivalencePlaceholderResult:
    return EquivalencePlaceholderResult(
        required=True,
        mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        ok=None,
        outcome=EquivalenceOutcome.PHYSICAL_ONLY_REQUIRED,
    )


def certificate_required() -> EquivalencePlaceholderResult:
    return EquivalencePlaceholderResult(
        required=True,
        mode=EquivalenceMode.RECIPE_CERTIFICATE,
        ok=None,
        outcome=EquivalenceOutcome.CERTIFICATE_REQUIRED,
    )


def evaluate_equivalence(
    *,
    mode: EquivalenceMode,
    candidate_id: str,
    iteration: int,
    action_id: str,
    artifact_dir: str | Path,
    before_checkpoint: str | Path | None = None,
    after_checkpoint: str | Path | None = None,
    vivado_session: LogicalEdifExporter | None = None,
    certificate_path: str | Path | None = None,
    official_fingerprint_cache: OfficialLogicalFingerprintCache | None = None,
    after_checkpoint_is_current_design: bool = False,
) -> EquivalenceResult:
    if mode == EquivalenceMode.NOT_RUN:
        return EquivalenceResult.not_required(
            candidate_id=candidate_id,
            iteration=iteration,
            action_id=action_id,
        )
    if mode == EquivalenceMode.EXACT_LOGICAL_HASH:
        if (
            before_checkpoint is None
            or after_checkpoint is None
            or vivado_session is None
        ):
            return _fingerprint_failed_result(
                candidate_id=candidate_id,
                iteration=iteration,
                action_id=action_id,
                artifact_path=_write_failure_artifact(
                    artifact_dir,
                    candidate_id=candidate_id,
                    iteration=iteration,
                    action_id=action_id,
                    mode=mode,
                    reason=EquivalenceReasonCode.LOGICAL_FINGERPRINT_FAILED,
                    detail="before_checkpoint, after_checkpoint, and vivado_session are required",
                ),
            )
        return compare_exact_logical_hash(
            vivado_session=vivado_session,
            before_checkpoint=before_checkpoint,
            after_checkpoint=after_checkpoint,
            artifact_dir=artifact_dir,
            candidate_id=candidate_id,
            iteration=iteration,
            action_id=action_id,
            official_fingerprint_cache=official_fingerprint_cache,
            after_checkpoint_is_current_design=after_checkpoint_is_current_design,
        )
    if mode == EquivalenceMode.RECIPE_CERTIFICATE:
        return validate_recipe_certificate_fail_closed(
            candidate_id=candidate_id,
            iteration=iteration,
            action_id=action_id,
            artifact_dir=artifact_dir,
            certificate_path=certificate_path,
            before_checkpoint=before_checkpoint,
            after_checkpoint=after_checkpoint,
        )
    return _unsupported_mode_result(
        candidate_id=candidate_id,
        iteration=iteration,
        action_id=action_id,
        artifact_path=_write_failure_artifact(
            artifact_dir,
            candidate_id=candidate_id,
            iteration=iteration,
            action_id=action_id,
            mode=mode,
            reason=EquivalenceReasonCode.UNSUPPORTED_EQUIVALENCE_MODE,
            detail=f"Unsupported equivalence mode: {mode}",
        ),
    )


def compare_exact_logical_hash(
    *,
    vivado_session: LogicalEdifExporter,
    before_checkpoint: str | Path,
    after_checkpoint: str | Path,
    artifact_dir: str | Path,
    candidate_id: str,
    iteration: int,
    action_id: str,
    official_fingerprint_cache: OfficialLogicalFingerprintCache | None = None,
    after_checkpoint_is_current_design: bool = False,
) -> EquivalenceResult:
    evidence_dir = Path(artifact_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    before_label = f"{iteration:04d}_{_safe_label(candidate_id)}_before"
    after_label = f"{iteration:04d}_{_safe_label(candidate_id)}_after"
    artifact_path = _comparison_artifact_path(
        evidence_dir,
        candidate_id=candidate_id,
        iteration=iteration,
    )
    cache_metadata: dict[str, object] | None = None
    try:
        after_paths = _fingerprint_artifact_paths(evidence_dir, after_label)
        if after_checkpoint_is_current_design:
            if official_fingerprint_cache is None:
                raise LogicalFingerprintError(
                    "Current-design after export requires a prebuilt official "
                    "logical fingerprint cache"
                )
            lookup = official_fingerprint_cache.lookup(before_checkpoint)
            cache_metadata = {
                "official_fingerprint_cache": {
                    "enabled": True,
                    "reused": lookup.reused,
                    "reason": lookup.reason,
                    "identity": lookup.identity.to_dict(),
                }
            }
            if lookup.fingerprint is None:
                raise LogicalFingerprintError(
                    "Current-design after export requires an existing current-best "
                    f"logical fingerprint cache hit; got {lookup.reason}"
                )
            _remove_existing_fingerprint_artifact_sets(after_paths)
            before = lookup.fingerprint
            after = build_current_design_logical_fingerprint(
                vivado_session=vivado_session,
                checkpoint_path=after_checkpoint,
                artifact_dir=evidence_dir,
                label=after_label,
            )
            return _exact_logical_hash_result(
                before=before,
                after=after,
                artifact_path=artifact_path,
                candidate_id=candidate_id,
                iteration=iteration,
                action_id=action_id,
                cache_metadata=cache_metadata,
            )
        if official_fingerprint_cache is None:
            _remove_existing_fingerprint_artifact_sets(
                _fingerprint_artifact_paths(evidence_dir, before_label),
                after_paths,
            )
            before = build_logical_fingerprint(
                vivado_session=vivado_session,
                checkpoint_path=before_checkpoint,
                artifact_dir=evidence_dir,
                label=before_label,
            )
            cache_metadata = {
                "official_fingerprint_cache": {
                    "enabled": False,
                    "reused": False,
                    "reason": "cache_not_configured",
                }
            }
        else:
            lookup = official_fingerprint_cache.lookup(before_checkpoint)
            cache_metadata = {
                "official_fingerprint_cache": {
                    "enabled": True,
                    "reused": lookup.reused,
                    "reason": lookup.reason,
                    "identity": lookup.identity.to_dict(),
                }
            }
            if lookup.fingerprint is not None:
                _remove_existing_fingerprint_artifact_sets(after_paths)
                before = lookup.fingerprint
            else:
                _remove_existing_fingerprint_artifact_sets(
                    _fingerprint_artifact_paths(evidence_dir, before_label),
                    after_paths,
                )
                before = build_logical_fingerprint(
                    vivado_session=vivado_session,
                    checkpoint_path=before_checkpoint,
                    artifact_dir=evidence_dir,
                    label=before_label,
                )
                official_fingerprint_cache.store(
                    identity=lookup.identity,
                    fingerprint=before,
                )
        after = build_logical_fingerprint(
            vivado_session=vivado_session,
            checkpoint_path=after_checkpoint,
            artifact_dir=evidence_dir,
            label=after_label,
        )
    except Exception as exc:
        write_json_atomic(
            artifact_path,
            _artifact_payload(
                candidate_id=candidate_id,
                iteration=iteration,
                action_id=action_id,
                mode=EquivalenceMode.EXACT_LOGICAL_HASH,
                ok=False,
                outcome=EquivalenceOutcome.FAIL,
                reason=EquivalenceReasonCode.LOGICAL_FINGERPRINT_FAILED,
                before=None,
                after=None,
                error=str(exc),
                cache_metadata=cache_metadata,
            ),
        )
        return _fingerprint_failed_result(
            candidate_id=candidate_id,
            iteration=iteration,
            action_id=action_id,
            artifact_path=artifact_path,
        )

    return _exact_logical_hash_result(
        before=before,
        after=after,
        artifact_path=artifact_path,
        candidate_id=candidate_id,
        iteration=iteration,
        action_id=action_id,
        cache_metadata=cache_metadata,
    )


def _exact_logical_hash_result(
    *,
    before: LogicalFingerprint,
    after: LogicalFingerprint,
    artifact_path: Path,
    candidate_id: str,
    iteration: int,
    action_id: str,
    cache_metadata: Mapping[str, object] | None,
) -> EquivalenceResult:
    ok = before.fingerprint == after.fingerprint
    reason = (
        EquivalenceReasonCode.LOGICAL_HASH_MATCH
        if ok
        else EquivalenceReasonCode.LOGICAL_HASH_MISMATCH
    )
    write_json_atomic(
        artifact_path,
        _artifact_payload(
            candidate_id=candidate_id,
            iteration=iteration,
            action_id=action_id,
            mode=EquivalenceMode.EXACT_LOGICAL_HASH,
            ok=ok,
            outcome=EquivalenceOutcome.PASS if ok else EquivalenceOutcome.FAIL,
            reason=reason,
            before=before,
            after=after,
            error=None,
            cache_metadata=cache_metadata,
        ),
    )
    return EquivalenceResult(
        candidate_id=candidate_id,
        iteration=iteration,
        action_id=action_id,
        required=True,
        mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        ok=ok,
        outcome=EquivalenceOutcome.PASS if ok else EquivalenceOutcome.FAIL,
        artifact_path=artifact_path,
        failure_reason_code=reason,
        before_logical_fingerprint=before.fingerprint,
        after_logical_fingerprint=after.fingerprint,
    )


def build_logical_fingerprint(
    *,
    vivado_session: LogicalEdifExporter,
    checkpoint_path: str | Path,
    artifact_dir: str | Path,
    label: str,
) -> LogicalFingerprint:
    evidence_dir = Path(artifact_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    paths = _fingerprint_artifact_paths(evidence_dir, label)
    _remove_existing_fingerprint_artifacts(paths)
    try:
        vivado_session.write_logical_edif(checkpoint_path, paths.source_edif_path)
    except Exception as exc:
        raise LogicalFingerprintError(
            f"Vivado logical EDIF export failed for {checkpoint_path}"
        ) from exc
    if not paths.source_edif_path.is_file():
        raise LogicalFingerprintError(
            f"Vivado did not create logical EDIF artifact {paths.source_edif_path}"
        )
    canonical = canonicalize_edif_text(
        paths.source_edif_path.read_text(encoding="utf-8")
    )
    if not canonical:
        raise LogicalFingerprintError(
            f"Logical EDIF artifact {paths.source_edif_path} is empty"
        )
    paths.canonical_edif_path.write_text(canonical, encoding="utf-8", newline="\n")
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return LogicalFingerprint(
        checkpoint_path=Path(checkpoint_path),
        fingerprint=f"logical-edif-sha256:{digest}",
        method=LOGICAL_FINGERPRINT_METHOD,
        source_edif_path=paths.source_edif_path,
        canonical_edif_path=paths.canonical_edif_path,
        canonical_byte_count=len(canonical.encode("utf-8")),
        canonical_token_count=len(canonical.splitlines()),
    )


def build_current_design_logical_fingerprint(
    *,
    vivado_session: CurrentLogicalEdifExporter,
    checkpoint_path: str | Path,
    artifact_dir: str | Path,
    label: str,
) -> LogicalFingerprint:
    evidence_dir = Path(artifact_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    paths = _fingerprint_artifact_paths(evidence_dir, label)
    _remove_existing_fingerprint_artifacts(paths)
    try:
        vivado_session.write_logical_edif_current(paths.source_edif_path)
    except Exception as exc:
        raise LogicalFingerprintError(
            "Vivado current-design logical EDIF export failed"
        ) from exc
    if not paths.source_edif_path.is_file():
        raise LogicalFingerprintError(
            f"Vivado did not create logical EDIF artifact {paths.source_edif_path}"
        )
    canonical = canonicalize_edif_text(
        paths.source_edif_path.read_text(encoding="utf-8")
    )
    if not canonical:
        raise LogicalFingerprintError(
            f"Logical EDIF artifact {paths.source_edif_path} is empty"
        )
    paths.canonical_edif_path.write_text(canonical, encoding="utf-8", newline="\n")
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return LogicalFingerprint(
        checkpoint_path=Path(checkpoint_path),
        fingerprint=f"logical-edif-sha256:{digest}",
        method=LOGICAL_FINGERPRINT_METHOD,
        source_edif_path=paths.source_edif_path,
        canonical_edif_path=paths.canonical_edif_path,
        canonical_byte_count=len(canonical.encode("utf-8")),
        canonical_token_count=len(canonical.splitlines()),
    )


def logical_fingerprint_evidence_exists(fingerprint: LogicalFingerprint) -> bool:
    return (
        fingerprint.source_edif_path.is_file()
        and fingerprint.canonical_edif_path.is_file()
        and fingerprint.source_edif_path.stat().st_size > 0
        and fingerprint.canonical_edif_path.stat().st_size > 0
    )


def _fingerprint_artifact_paths(
    artifact_dir: Path,
    label: str,
) -> LogicalFingerprintArtifactPaths:
    safe_label = _safe_label(label)
    return LogicalFingerprintArtifactPaths(
        source_edif_path=artifact_dir / f"{safe_label}.logical.edn",
        canonical_edif_path=artifact_dir / f"{safe_label}.logical.canonical.edn",
    )


def _remove_existing_fingerprint_artifacts(
    paths: LogicalFingerprintArtifactPaths,
) -> None:
    _remove_existing_fingerprint_artifact_sets(paths)


def _remove_existing_fingerprint_artifact_sets(
    *path_sets: LogicalFingerprintArtifactPaths,
) -> None:
    errors: list[tuple[Path, OSError]] = []
    for paths in path_sets:
        for path in (paths.source_edif_path, paths.canonical_edif_path):
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                errors.append((path, exc))
    if errors:
        failed_paths = ", ".join(str(path) for path, _exc in errors)
        raise LogicalFingerprintError(
            f"Could not remove stale logical fingerprint artifact(s): {failed_paths}"
        ) from errors[0][1]


def canonicalize_edif_text(text: str) -> str:
    try:
        return canonicalize_edif_semantics(text)
    except EdifSemanticError as exc:
        raise LogicalFingerprintError(str(exc)) from exc


def validate_recipe_certificate_fail_closed(
    *,
    candidate_id: str,
    iteration: int,
    action_id: str,
    artifact_dir: str | Path,
    certificate_path: str | Path | None,
    before_checkpoint: str | Path | None = None,
    after_checkpoint: str | Path | None = None,
) -> EquivalenceResult:
    path = None if certificate_path is None else Path(certificate_path)
    if path is None or not path.exists():
        reason = EquivalenceReasonCode.MISSING_CERTIFICATE
        status = "missing"
        detail = "Recipe-certificate mode requires a certificate artifact"
    else:
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            reason = EquivalenceReasonCode.MALFORMED_CERTIFICATE
            status = "malformed"
            detail = "Recipe-certificate JSON could not be parsed"
        else:
            if supports_physical_only_recipe_certificate(action_id):
                validation = validate_physical_only_recipe_certificate(
                    certificate_path=path,
                    candidate_id=candidate_id,
                    iteration=iteration,
                    action_id=action_id,
                    before_checkpoint=before_checkpoint,
                    after_checkpoint=after_checkpoint,
                )
                artifact_path = _write_certificate_artifact(
                    artifact_dir,
                    candidate_id=candidate_id,
                    iteration=iteration,
                    action_id=action_id,
                    ok=validation.ok,
                    reason=validation.reason,
                    detail=validation.detail,
                    certificate_path=path,
                    certificate_validation_status=validation.status,
                    method=PHYSICAL_ONLY_CERTIFICATE_METHOD,
                )
                return EquivalenceResult(
                    candidate_id=candidate_id,
                    iteration=iteration,
                    action_id=action_id,
                    required=True,
                    mode=EquivalenceMode.RECIPE_CERTIFICATE,
                    ok=validation.ok,
                    outcome=EquivalenceOutcome.PASS if validation.ok else EquivalenceOutcome.FAIL,
                    artifact_path=artifact_path,
                    failure_reason_code=validation.reason,
                    certificate_path=path,
                    certificate_validation_status=validation.status,
                )
            if supports_replication_certificate(action_id):
                validation = validate_replication_certificate(
                    certificate_path=path,
                    candidate_id=candidate_id,
                    iteration=iteration,
                    action_id=action_id,
                    before_checkpoint=before_checkpoint,
                    after_checkpoint=after_checkpoint,
                )
                artifact_path = _write_certificate_artifact(
                    artifact_dir,
                    candidate_id=candidate_id,
                    iteration=iteration,
                    action_id=action_id,
                    ok=validation.ok,
                    reason=validation.reason,
                    detail=validation.detail,
                    certificate_path=path,
                    certificate_validation_status=validation.status,
                    method=REPLICATION_CERTIFICATE_METHOD,
                )
                return EquivalenceResult(
                    candidate_id=candidate_id,
                    iteration=iteration,
                    action_id=action_id,
                    required=True,
                    mode=EquivalenceMode.RECIPE_CERTIFICATE,
                    ok=validation.ok,
                    outcome=EquivalenceOutcome.PASS if validation.ok else EquivalenceOutcome.FAIL,
                    artifact_path=artifact_path,
                    failure_reason_code=validation.reason,
                    certificate_path=path,
                    certificate_validation_status=validation.status,
                )
            reason = EquivalenceReasonCode.UNSUPPORTED_CERTIFICATE_MODE
            status = "unsupported_certificate_mode"
            detail = (
                "Recipe-certificate equivalence is implemented only for "
                "physical-only actions and clustered-replication actions"
            )

    artifact_path = _write_failure_artifact(
        artifact_dir,
        candidate_id=candidate_id,
        iteration=iteration,
        action_id=action_id,
        mode=EquivalenceMode.RECIPE_CERTIFICATE,
        reason=reason,
        detail=detail,
        certificate_path=path,
        certificate_validation_status=status,
    )
    return EquivalenceResult(
        candidate_id=candidate_id,
        iteration=iteration,
        action_id=action_id,
        required=True,
        mode=EquivalenceMode.RECIPE_CERTIFICATE,
        ok=False,
        outcome=EquivalenceOutcome.FAIL,
        artifact_path=artifact_path,
        failure_reason_code=reason,
        certificate_path=path,
        certificate_validation_status=status,
    )

def _comparison_artifact_path(
    artifact_dir: Path,
    *,
    candidate_id: str,
    iteration: int,
) -> Path:
    return artifact_dir / f"{iteration:04d}_{_safe_label(candidate_id)}.equivalence.json"


def _artifact_payload(
    *,
    candidate_id: str,
    iteration: int,
    action_id: str,
    mode: EquivalenceMode,
    ok: bool,
    outcome: EquivalenceOutcome,
    reason: EquivalenceReasonCode,
    before: LogicalFingerprint | None,
    after: LogicalFingerprint | None,
    error: str | None,
    cache_metadata: Mapping[str, object] | None = None,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "schema_version": 1,
        "candidate_id": candidate_id,
        "iteration": iteration,
        "action_id": action_id,
        "mode": mode.value,
        "ok": ok,
        "outcome": outcome.value,
        "failure_reason_code": reason.value,
        "method": LOGICAL_FINGERPRINT_METHOD,
        "before": None if before is None else before.to_dict(),
        "after": None if after is None else after.to_dict(),
        "error": error,
    }
    if cache_metadata is not None:
        payload["cache"] = dict(cache_metadata)
    return payload


def _fingerprint_for_checkpoint(
    fingerprint: LogicalFingerprint,
    checkpoint_path: str | Path,
) -> LogicalFingerprint:
    return LogicalFingerprint(
        checkpoint_path=Path(checkpoint_path).resolve(),
        fingerprint=fingerprint.fingerprint,
        method=fingerprint.method,
        source_edif_path=fingerprint.source_edif_path,
        canonical_edif_path=fingerprint.canonical_edif_path,
        canonical_byte_count=fingerprint.canonical_byte_count,
        canonical_token_count=fingerprint.canonical_token_count,
    )


def _logical_fingerprint_from_mapping(value: object) -> LogicalFingerprint:
    if not isinstance(value, Mapping):
        raise LogicalFingerprintError("Logical fingerprint artifact entry is missing")
    required_strings = (
        "checkpoint_path",
        "fingerprint",
        "method",
        "source_edif_path",
        "canonical_edif_path",
    )
    for key in required_strings:
        if not isinstance(value.get(key), str) or not value.get(key):
            raise LogicalFingerprintError(f"Logical fingerprint artifact missing {key}")
    canonical_byte_count = value.get("canonical_byte_count")
    canonical_token_count = value.get("canonical_token_count")
    if not isinstance(canonical_byte_count, int):
        raise LogicalFingerprintError(
            "Logical fingerprint artifact missing canonical_byte_count"
        )
    if not isinstance(canonical_token_count, int):
        raise LogicalFingerprintError(
            "Logical fingerprint artifact missing canonical_token_count"
        )
    fingerprint = LogicalFingerprint(
        checkpoint_path=Path(value["checkpoint_path"]),
        fingerprint=value["fingerprint"],
        method=value["method"],
        source_edif_path=Path(value["source_edif_path"]),
        canonical_edif_path=Path(value["canonical_edif_path"]),
        canonical_byte_count=canonical_byte_count,
        canonical_token_count=canonical_token_count,
    )
    if not logical_fingerprint_evidence_exists(fingerprint):
        raise LogicalFingerprintError(
            "Logical fingerprint artifact evidence paths are missing"
        )
    return fingerprint


def _write_failure_artifact(
    artifact_dir: str | Path,
    *,
    candidate_id: str,
    iteration: int,
    action_id: str,
    mode: EquivalenceMode,
    reason: EquivalenceReasonCode,
    detail: str,
    certificate_path: Path | None = None,
    certificate_validation_status: str | None = None,
) -> Path:
    path = _comparison_artifact_path(
        Path(artifact_dir),
        candidate_id=candidate_id,
        iteration=iteration,
    )
    write_json_atomic(
        path,
        {
            "schema_version": 1,
            "candidate_id": candidate_id,
            "iteration": iteration,
            "action_id": action_id,
            "mode": mode.value,
            "ok": False,
            "outcome": EquivalenceOutcome.FAIL.value,
            "failure_reason_code": reason.value,
            "detail": detail,
            "method": LOGICAL_FINGERPRINT_METHOD,
            "certificate_path": None if certificate_path is None else str(certificate_path),
            "certificate_validation_status": certificate_validation_status,
        },
    )
    return path


def _write_certificate_artifact(
    artifact_dir: str | Path,
    *,
    candidate_id: str,
    iteration: int,
    action_id: str,
    ok: bool,
    reason: EquivalenceReasonCode,
    detail: str,
    certificate_path: Path,
    certificate_validation_status: str,
    method: str,
) -> Path:
    path = _comparison_artifact_path(
        Path(artifact_dir),
        candidate_id=candidate_id,
        iteration=iteration,
    )
    write_json_atomic(
        path,
        {
            "schema_version": 1,
            "candidate_id": candidate_id,
            "iteration": iteration,
            "action_id": action_id,
            "mode": EquivalenceMode.RECIPE_CERTIFICATE.value,
            "ok": ok,
            "outcome": (
                EquivalenceOutcome.PASS.value
                if ok
                else EquivalenceOutcome.FAIL.value
            ),
            "failure_reason_code": reason.value,
            "detail": detail,
            "method": method,
            "certificate_path": str(certificate_path),
            "certificate_validation_status": certificate_validation_status,
        },
    )
    return path


def _fingerprint_failed_result(
    *,
    candidate_id: str,
    iteration: int,
    action_id: str,
    artifact_path: Path,
) -> EquivalenceResult:
    return EquivalenceResult(
        candidate_id=candidate_id,
        iteration=iteration,
        action_id=action_id,
        required=True,
        mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        ok=False,
        outcome=EquivalenceOutcome.FAIL,
        artifact_path=artifact_path,
        failure_reason_code=EquivalenceReasonCode.LOGICAL_FINGERPRINT_FAILED,
    )


def _unsupported_mode_result(
    *,
    candidate_id: str,
    iteration: int,
    action_id: str,
    artifact_path: Path,
) -> EquivalenceResult:
    return EquivalenceResult(
        candidate_id=candidate_id,
        iteration=iteration,
        action_id=action_id,
        required=True,
        mode=EquivalenceMode.NOT_RUN,
        ok=False,
        outcome=EquivalenceOutcome.FAIL,
        artifact_path=artifact_path,
        failure_reason_code=EquivalenceReasonCode.UNSUPPORTED_EQUIVALENCE_MODE,
    )


def _safe_label(value: str) -> str:
    safe = "".join(char if char.isalnum() or char in "._-" else "_" for char in value)
    if not safe:
        raise ValueError("Logical fingerprint artifact label must not be empty")
    return safe
