from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fpl26_agent.diagnostics.policy import ArtifactRetentionPolicy
from fpl26_agent.validation.checkpoint_manager import discard_checkpoint_bundle

try:
    from .paths import ScenarioRunPaths
except ImportError:  # pragma: no cover - direct script loading path
    from paths import ScenarioRunPaths


@dataclass(frozen=True)
class DcpRetentionOptions:
    save_output_dcp: bool = False
    save_scratch_dcps: bool = False

    def to_json_dict(self) -> dict[str, bool]:
        return {
            "save_output_dcp": self.save_output_dcp,
            "save_scratch_dcps": self.save_scratch_dcps,
        }

    def to_artifact_retention_policy(self) -> ArtifactRetentionPolicy:
        return ArtifactRetentionPolicy(
            save_output_dcp=self.save_output_dcp,
            save_scratch_dcps=self.save_scratch_dcps,
        )

    @classmethod
    def from_artifact_retention_policy(
        cls,
        policy: ArtifactRetentionPolicy,
    ) -> "DcpRetentionOptions":
        return cls(
            save_output_dcp=policy.save_output_dcp,
            save_scratch_dcps=policy.save_scratch_dcps,
        )


@dataclass(frozen=True)
class DcpCleanupResult:
    removed_paths: tuple[Path, ...] = ()
    retained_paths: tuple[Path, ...] = ()
    errors: tuple[dict[str, str], ...] = ()

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "removed_paths": [str(path) for path in self.removed_paths],
            "retained_paths": [str(path) for path in self.retained_paths],
            "errors": list(self.errors),
        }


def apply_dcp_retention(
    paths: ScenarioRunPaths,
    retention: DcpRetentionOptions,
    timeline: TimelineLogger | None = None,
) -> DcpCleanupResult:
    removed: list[Path] = []
    retained: list[Path] = []
    errors: list[dict[str, str]] = []

    if retention.save_output_dcp:
        retained.extend(existing_checkpoint_bundle_paths(paths.official_output))
    else:
        removed.extend(
            discard_checkpoint_bundle_safely(
                paths.official_output,
                label="official_output",
                allowed_roots=(paths.output_root,),
                errors=errors,
            )
        )

    if retention.save_scratch_dcps:
        retained.extend(existing_dcp_bundle_paths(paths.scratch_root))
        retained.extend(existing_dcp_bundle_paths(paths.preserved_candidate_root))
    else:
        removed.extend(
            discard_directory_safely(
                paths.scratch_root,
                label="scratch_root",
                allowed_roots=(paths.scratch_root,),
                errors=errors,
            )
        )
        removed.extend(
            discard_directory_safely(
                paths.preserved_candidate_root,
                label="preserved_candidate_root",
                allowed_roots=(paths.output_root,),
                errors=errors,
            )
        )

    result = DcpCleanupResult(
        removed_paths=tuple(sorted(set(removed))),
        retained_paths=tuple(sorted(set(retained))),
        errors=tuple(errors),
    )
    if timeline is not None:
        timeline.event(
            "dcp.retention",
            status="failed" if errors else "succeeded",
            details={
                "retention": retention.to_json_dict(),
                "cleanup": result.to_json_dict(),
            },
        )
    return result


def existing_checkpoint_bundle_paths(checkpoint: Path) -> list[Path]:
    paths: list[Path] = []
    for path in (checkpoint, checkpoint.with_suffix(".edf")):
        if path.exists():
            paths.append(path.resolve())
    return paths


def existing_dcp_bundle_paths(root: Path | None) -> list[Path]:
    if root is None or not root.exists():
        return []
    paths: list[Path] = []
    for dcp in root.rglob("*.dcp"):
        if dcp.is_file():
            paths.extend(existing_checkpoint_bundle_paths(dcp.resolve()))
    return paths


def discard_checkpoint_bundle_safely(
    checkpoint: Path,
    *,
    label: str,
    allowed_roots: tuple[Path, ...],
    errors: list[dict[str, str]],
) -> list[Path]:
    existing = existing_checkpoint_bundle_paths(checkpoint)
    if not existing:
        return []
    unsafe = [path for path in existing if not _is_within_any(path, allowed_roots)]
    if unsafe:
        errors.append(
            {
                "label": label,
                "path": str(checkpoint),
                "error": "refusing_to_delete_path_outside_managed_benchmark_area",
                "unsafe_paths": ";".join(str(path) for path in unsafe),
            }
        )
        return []
    try:
        discard_checkpoint_bundle(checkpoint)
        return existing
    except Exception as exc:
        errors.append(
            {
                "label": label,
                "path": str(checkpoint),
                "error": exception_summary(exc),
            }
        )
        return []


def discard_directory_safely(
    root: Path | None,
    *,
    label: str,
    allowed_roots: tuple[Path, ...],
    errors: list[dict[str, str]],
) -> list[Path]:
    if root is None or not root.exists():
        return []
    existing = existing_dcp_bundle_paths(root)
    resolved_root = root.resolve()
    if not _is_within_any(resolved_root, allowed_roots):
        errors.append(
            {
                "label": label,
                "path": str(root),
                "error": "refusing_to_delete_directory_outside_managed_benchmark_area",
            }
        )
        return []
    unsafe = [path for path in existing if not _is_within_any(path, allowed_roots)]
    if unsafe:
        errors.append(
            {
                "label": label,
                "path": str(root),
                "error": "refusing_to_delete_path_outside_managed_benchmark_area",
                "unsafe_paths": ";".join(str(path) for path in unsafe),
            }
        )
        return []
    try:
        shutil.rmtree(root)
        return existing
    except Exception as exc:
        errors.append(
            {
                "label": label,
                "path": str(root),
                "error": exception_summary(exc),
            }
        )
        return []


def _is_within_any(path: Path, roots: tuple[Path, ...]) -> bool:
    resolved = path.resolve()
    for root in roots:
        allowed = root.resolve()
        if resolved == allowed:
            return True
        try:
            resolved.relative_to(allowed)
            return True
        except ValueError:
            continue
    return False


def exception_summary(exc: BaseException) -> str:
    return f"{exc.__class__.__name__}: {exc}"
