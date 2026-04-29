from __future__ import annotations

import shutil
import stat
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CheckpointProvenance:
    official_output: Path
    source: Path
    action: str


@dataclass(frozen=True)
class ScratchCheckpoint:
    path: Path
    iteration: int
    source: Path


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
        copy_checkpoint(self.input_dcp, self.official_output)
        return CheckpointProvenance(
            official_output=self.official_output,
            source=self.input_dcp,
            action="initialize",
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

    def promote(self, candidate_dcp: str | Path, vivado_session) -> CheckpointProvenance:
        candidate = Path(candidate_dcp).resolve()
        if not candidate.is_file():
            raise FileNotFoundError(f"Candidate DCP not found: {candidate}")
        copy_checkpoint(candidate, self.official_output)
        vivado_session.open_checkpoint(self.official_output)
        return CheckpointProvenance(
            official_output=self.official_output,
            source=candidate,
            action="promote",
        )

    def rollback(self, vivado_session) -> CheckpointProvenance:
        if not self.official_output.is_file():
            raise FileNotFoundError(f"Official output not found: {self.official_output}")
        vivado_session.open_checkpoint(self.official_output)
        return CheckpointProvenance(
            official_output=self.official_output,
            source=self.official_output,
            action="rollback",
        )


def copy_checkpoint(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        destination.chmod(destination.stat().st_mode | stat.S_IWRITE)
    shutil.copyfile(source, destination)
    destination.chmod(destination.stat().st_mode | stat.S_IWRITE)
