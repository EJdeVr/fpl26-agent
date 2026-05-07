from __future__ import annotations

import shutil
import stat
import hashlib
from dataclasses import dataclass
from pathlib import Path

from fpl26_agent.types import CheckpointIdentity


@dataclass(frozen=True)
class CheckpointProvenance:
    official_output: Path
    source: Path
    action: str
    identity: CheckpointIdentity | None = None


@dataclass(frozen=True)
class EngineReloadProvenance:
    action: str
    checkpoint: CheckpointIdentity
    vivado_checkpoint: CheckpointIdentity
    rw_checkpoint: CheckpointIdentity


@dataclass(frozen=True)
class ScratchCheckpoint:
    path: Path
    iteration: int
    source: Path


class PromotionReloadError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        promotion_error: Exception,
        restore_error: Exception | None = None,
    ) -> None:
        super().__init__(message)
        self.promotion_error = promotion_error
        self.restore_error = restore_error


class CheckpointManager:
    def __init__(
        self,
        *,
        input_dcp: str | Path,
        official_output: str | Path,
        scratch_root: str | Path,
        scratch_prefix: str = "scratch_",
    ) -> None:
        self.input_dcp = Path(input_dcp).resolve()
        self.official_output = Path(official_output).resolve()
        self.scratch_root = Path(scratch_root).resolve()
        self.scratch_prefix = scratch_prefix

    def initialize_official(self) -> CheckpointProvenance:
        if not self.input_dcp.is_file():
            raise FileNotFoundError(f"Input DCP not found: {self.input_dcp}")
        if self.input_dcp == self.official_output:
            raise ValueError("Input DCP and official output path must be different")
        # The public input is only a source. All mutable tool state begins from
        # this separate official output checkpoint.
        copy_checkpoint(self.input_dcp, self.official_output)
        return CheckpointProvenance(
            official_output=self.official_output,
            source=self.input_dcp,
            action="initialize",
            identity=fingerprint_checkpoint(self.official_output),
        )

    def scratch_path(self, iteration: int) -> Path:
        if iteration < 0:
            raise ValueError("iteration must be non-negative")
        return self.scratch_root / f"{self.scratch_prefix}{iteration}.dcp"

    def create_scratch(self, iteration: int) -> ScratchCheckpoint:
        if not self.official_output.is_file():
            raise FileNotFoundError(f"Official output not found: {self.official_output}")
        path = self.scratch_path(iteration).resolve()
        copy_checkpoint(self.official_output, path)
        return ScratchCheckpoint(path=path, iteration=iteration, source=self.official_output)

    def promote(self, candidate_dcp: str | Path, vivado_session, rw_worker=None) -> CheckpointProvenance:
        candidate = Path(candidate_dcp).resolve()
        if not candidate.is_file():
            raise FileNotFoundError(f"Candidate DCP not found: {candidate}")
        if not self.official_output.is_file():
            raise FileNotFoundError(f"Official output not found: {self.official_output}")
        backup = self.official_output.with_name(f".{self.official_output.name}.pre_promote")
        copy_checkpoint(self.official_output, backup)
        # Promotion is not complete until Vivado's in-memory design matches the
        # newly authoritative checkpoint on disk.
        try:
            copy_checkpoint(candidate, self.official_output)
            reload_provenance = self.reload_engines(vivado_session, rw_worker, action="promote")
        except Exception as exc:
            copy_checkpoint(backup, self.official_output)
            restore_error = None
            try:
                self.reload_engines(vivado_session, rw_worker, action="promote_restore")
            except Exception as restore_exc:
                restore_error = restore_exc
            message = (
                "Promotion reload failed; official_output.dcp was restored "
                "to the previous checkpoint"
            )
            if restore_error is not None:
                message += ", but restore reload also failed"
            raise PromotionReloadError(
                message,
                promotion_error=exc,
                restore_error=restore_error,
            ) from (restore_error or exc)
        finally:
            discard_checkpoint_bundle(backup)
        return CheckpointProvenance(
            official_output=self.official_output,
            source=candidate,
            action="promote",
            identity=reload_provenance.checkpoint,
        )

    def rollback(self, vivado_session, rw_worker=None) -> CheckpointProvenance:
        if not self.official_output.is_file():
            raise FileNotFoundError(f"Official output not found: {self.official_output}")
        reload_provenance = self.reload_engines(vivado_session, rw_worker, action="rollback")
        return CheckpointProvenance(
            official_output=self.official_output,
            source=self.official_output,
            action="rollback",
            identity=reload_provenance.checkpoint,
        )

    def discard_scratch(self, scratch_dcp: str | Path) -> Path:
        return discard_checkpoint_bundle(scratch_dcp)

    def reload_engines(self, vivado_session, rw_worker=None, *, action: str) -> EngineReloadProvenance:
        identity = fingerprint_checkpoint(self.official_output)
        vivado_session.open_checkpoint(self.official_output)
        vivado_identity = identity
        if rw_worker is None:
            rw_identity = identity
        else:
            response = rw_worker.reload_from(self.official_output)
            rw_identity = identity_from_rw_response(response.result)
            if rw_identity != identity:
                raise RuntimeError(
                    "RapidWright checkpoint identity mismatch after reload: "
                    f"expected {identity.to_dict()}, got {rw_identity.to_dict()}"
                )
        return EngineReloadProvenance(
            action=action,
            checkpoint=identity,
            vivado_checkpoint=vivado_identity,
            rw_checkpoint=rw_identity,
        )


def copy_checkpoint(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        destination.chmod(destination.stat().st_mode | stat.S_IWRITE)
    shutil.copyfile(source, destination)
    # Benchmark inputs can be read-only; copied outputs must remain writable so
    # repeated runs and future promotions can replace them deterministically.
    destination.chmod(destination.stat().st_mode | stat.S_IWRITE)
    _copy_checkpoint_edif_sidecar(source, destination)


def discard_checkpoint_bundle(checkpoint: str | Path) -> Path:
    path = Path(checkpoint).resolve()
    _unlink_path(path)
    _unlink_path(checkpoint_edif_path(path))
    return path


def checkpoint_edif_path(checkpoint: str | Path) -> Path:
    return Path(checkpoint).with_suffix(".edf")


def _copy_checkpoint_edif_sidecar(source: Path, destination: Path) -> None:
    source_edif = checkpoint_edif_path(source)
    destination_edif = checkpoint_edif_path(destination)
    if not source_edif.is_file():
        _unlink_path(destination_edif)
        return
    destination_edif.parent.mkdir(parents=True, exist_ok=True)
    if destination_edif.exists():
        _unlink_path(destination_edif)
    shutil.copyfile(source_edif, destination_edif)
    destination_edif.chmod(destination_edif.stat().st_mode | stat.S_IWRITE)


def _unlink_path(path: Path) -> None:
    if not path.exists():
        return
    _make_writable(path)
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def _make_writable(path: Path) -> None:
    try:
        path.chmod(path.stat().st_mode | stat.S_IWRITE)
    except FileNotFoundError:
        return


def fingerprint_checkpoint(path: str | Path) -> CheckpointIdentity:
    checkpoint = Path(path).resolve()
    digest = hashlib.sha256()
    with checkpoint.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return CheckpointIdentity(
        path=checkpoint,
        byte_count=checkpoint.stat().st_size,
        sha256=digest.hexdigest(),
    )


def identity_from_rw_response(result: dict) -> CheckpointIdentity:
    path_value = result.get("current_path") or result.get("path")
    byte_count = result.get("byte_count")
    sha256 = result.get("sha256")
    if not isinstance(path_value, str) or not path_value:
        raise RuntimeError(f"RapidWright response missing current_path/path: {result}")
    if not isinstance(byte_count, int):
        raise RuntimeError(f"RapidWright response missing integer byte_count: {result}")
    if not isinstance(sha256, str) or not sha256:
        raise RuntimeError(f"RapidWright response missing sha256: {result}")
    return CheckpointIdentity(
        path=Path(path_value).resolve(),
        byte_count=byte_count,
        sha256=sha256,
    )
