from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping

from fpl26_agent.recipes.base import RecipeProvenance, validate_recipe_provenance
from fpl26_agent.recipes.detour_local_move import (
    movement_proof_digest,
    movement_proof_to_dict,
    validate_movement_proof_schema,
)
from fpl26_agent.types import CandidateResult, EquivalenceResult
from fpl26_agent.utils.json_io import write_json_atomic
from fpl26_agent.validation.recipe_certificates import (
    replication_certificate_digest,
    replication_certificate_to_dict,
    validate_replication_certificate_schema,
)


SAFE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")


def run_artifact_dir(
    artifact_root: str | Path,
    *,
    benchmark_id: str,
    run_id: str,
) -> Path:
    return Path(artifact_root) / "runs" / _safe_artifact_id(benchmark_id) / _safe_artifact_id(run_id)


def equivalence_artifact_dir(
    artifact_root: str | Path,
    *,
    benchmark_id: str,
    run_id: str,
) -> Path:
    return (
        Path(artifact_root)
        / "equivalence"
        / _safe_artifact_id(benchmark_id)
        / _safe_artifact_id(run_id)
    )


class CandidateStore:
    """Append-only JSON writer for candidate, equivalence, and recipe artifacts."""

    def __init__(
        self,
        artifact_root: str | Path,
        *,
        benchmark_id: str,
        run_id: str,
    ) -> None:
        self.equivalence_dir = equivalence_artifact_dir(
            artifact_root,
            benchmark_id=benchmark_id,
            run_id=run_id,
        )
        self.run_dir = run_artifact_dir(
            artifact_root,
            benchmark_id=benchmark_id,
            run_id=run_id,
        )

    def write_candidate(self, result: CandidateResult) -> Path:
        filename = (
            f"{result.iteration:04d}_"
            f"{_safe_artifact_id(result.candidate_id)}.candidate.json"
        )
        path = _append_only_path(self.run_dir / filename)
        return write_json_atomic(path, result.to_dict())

    def write_equivalence_result(self, result: EquivalenceResult) -> Path:
        filename = (
            f"{result.iteration:04d}_"
            f"{_safe_artifact_id(result.candidate_id)}.equivalence.json"
        )
        path = _append_only_path(self.equivalence_dir / filename)
        return write_json_atomic(path, result.to_dict())

    def write_recipe_provenance(self, provenance: RecipeProvenance) -> Path:
        validate_recipe_provenance(provenance)
        filename = (
            f"{provenance.iteration:04d}_"
            f"{_safe_artifact_id(provenance.candidate_id)}.recipe_provenance.json"
        )
        path = _append_only_path(self.run_dir / filename)
        return write_json_atomic(path, provenance.to_dict())

    def write_replication_certificate(self, certificate: Mapping[str, Any]) -> Path:
        validate_replication_certificate_schema(certificate)
        payload = replication_certificate_to_dict(certificate)
        if payload.get("certificate_digest") != replication_certificate_digest(payload):
            raise ValueError("Replication certificate digest mismatch")
        candidate_id = str(payload["candidate_id"])
        iteration = int(payload["iteration"])
        filename = (
            f"{iteration:04d}_"
            f"{_safe_artifact_id(candidate_id)}.replication_certificate.json"
        )
        path = _append_only_path(self.run_dir / filename)
        return write_json_atomic(path, payload)

    def write_movement_proof(self, proof: Mapping[str, Any]) -> Path:
        validate_movement_proof_schema(proof)
        payload = movement_proof_to_dict(proof)
        if payload.get("proof_digest") != movement_proof_digest(payload):
            raise ValueError("Movement proof digest mismatch")
        candidate_id = str(payload["candidate_id"])
        iteration = int(payload["iteration"])
        filename = (
            f"{iteration:04d}_"
            f"{_safe_artifact_id(candidate_id)}.movement_proof.json"
        )
        path = _append_only_path(self.run_dir / filename)
        return write_json_atomic(path, payload)


def _append_only_path(path: Path) -> Path:
    if not path.exists():
        return path
    for index in range(1, 10000):
        candidate = path.with_name(f"{path.stem}_{index:04d}{path.suffix}")
        if not candidate.exists():
            return candidate
    raise FileExistsError(f"Could not allocate append-only artifact path for {path}")


def _safe_artifact_id(value: str) -> str:
    if not value or not SAFE_ID_PATTERN.fullmatch(value):
        raise ValueError(
            "Artifact identifiers must be non-empty and contain only letters, "
            "digits, '.', '_', or '-'"
        )
    return value
