from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Mapping

import yaml

from fpl26_agent.config import repo_root
from fpl26_agent.types import ActionId, EquivalenceMode


P4_VALIDATION_NOOP = "p4.validation_noop"


class ImplementationStatus(str, Enum):
    P4_SCAFFOLD = "P4_SCAFFOLD"
    IMPLEMENTED = "IMPLEMENTED"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"


@dataclass(frozen=True)
class ActionCatalogEntry:
    action_id: str
    params: Mapping[str, Any]
    estimated_runtime_sec: int
    estimated_risk: str
    required_equivalence_mode: EquivalenceMode
    implementation_phase: int
    implementation_status: ImplementationStatus
    preset_ref: str | None = None
    scaffold_only: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "params": dict(self.params),
            "estimated_runtime_sec": self.estimated_runtime_sec,
            "estimated_risk": self.estimated_risk,
            "required_equivalence_mode": self.required_equivalence_mode.value,
            "implementation_phase": self.implementation_phase,
            "implementation_status": self.implementation_status.value,
            "preset_ref": self.preset_ref,
            "scaffold_only": self.scaffold_only,
        }


def build_action_catalog(
    action_presets_path: str | Path | None = None,
) -> tuple[ActionCatalogEntry, ...]:
    presets = _load_action_presets(action_presets_path)
    entries: list[ActionCatalogEntry] = [p4_validation_noop_entry()]
    for action in ActionId:
        metadata = _metadata_for(action)
        preset = presets.get(action.value)
        entries.append(
            ActionCatalogEntry(
                action_id=action.value,
                params={} if preset is None else dict(preset["params"]),
                estimated_runtime_sec=(
                    metadata["estimated_runtime_sec"]
                    if preset is None
                    else int(preset["estimated_runtime_sec"])
                ),
                estimated_risk=(
                    metadata["estimated_risk"]
                    if preset is None
                    else str(preset["estimated_risk"])
                ),
                required_equivalence_mode=metadata["required_equivalence_mode"],
                implementation_phase=metadata["implementation_phase"],
                implementation_status=metadata["implementation_status"],
                preset_ref=None if preset is None else action.value,
                scaffold_only=False,
            )
        )
    return tuple(entries)


def p4_validation_noop_entry() -> ActionCatalogEntry:
    return ActionCatalogEntry(
        action_id=P4_VALIDATION_NOOP,
        params={"kind": "validation_only_noop"},
        estimated_runtime_sec=1,
        estimated_risk="low",
        required_equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        implementation_phase=4,
        implementation_status=ImplementationStatus.P4_SCAFFOLD,
        preset_ref=None,
        scaffold_only=True,
    )


def entry_by_id(
    catalog: tuple[ActionCatalogEntry, ...],
    action_id: str,
) -> ActionCatalogEntry:
    for entry in catalog:
        if entry.action_id == action_id:
            return entry
    raise KeyError(f"Unknown action_id: {action_id}")


def _load_action_presets(
    action_presets_path: str | Path | None,
) -> dict[str, Mapping[str, Any]]:
    path = (
        Path(action_presets_path)
        if action_presets_path is not None
        else repo_root() / "configs" / "action_presets.yaml"
    )
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, Mapping):
        raise ValueError(f"Action preset root must be a mapping: {path}")
    if data.get("schema_version") != 1:
        raise ValueError(f"Unsupported action preset schema_version: {data.get('schema_version')}")
    presets = data.get("presets")
    if not isinstance(presets, list):
        raise ValueError("Action presets must contain a 'presets' list")
    allowed_ids = {action.value for action in ActionId}
    loaded: dict[str, Mapping[str, Any]] = {}
    for preset in presets:
        if not isinstance(preset, Mapping):
            raise ValueError("Each action preset must be a mapping")
        if set(preset) != {
            "action_id",
            "params",
            "estimated_runtime_sec",
            "estimated_risk",
        }:
            raise ValueError(f"Unexpected action preset fields: {sorted(preset)}")
        action_id = preset["action_id"]
        if action_id not in allowed_ids:
            raise ValueError(f"Unknown action preset action_id: {action_id}")
        if action_id in loaded:
            raise ValueError(f"Duplicate action preset action_id: {action_id}")
        if not isinstance(preset["params"], Mapping):
            raise ValueError(f"Action preset params must be a mapping: {action_id}")
        if not isinstance(preset["estimated_runtime_sec"], int) or isinstance(
            preset["estimated_runtime_sec"],
            bool,
        ):
            raise ValueError(f"Action preset estimated_runtime_sec must be an int: {action_id}")
        if preset["estimated_runtime_sec"] <= 0:
            raise ValueError(f"Action preset estimated_runtime_sec must be positive: {action_id}")
        if preset["estimated_risk"] not in {"low", "medium", "high"}:
            raise ValueError(f"Action preset estimated_risk is invalid: {action_id}")
        loaded[str(action_id)] = preset
    return loaded


def _metadata_for(action: ActionId) -> dict[str, Any]:
    if action in {ActionId.PHYSOPT_RUNTIME, ActionId.PHYSOPT_EXPLORE}:
        return _metadata(
            phase=5,
            mode=EquivalenceMode.RECIPE_CERTIFICATE,
            status=ImplementationStatus.IMPLEMENTED,
        )
    if action in {ActionId.REROUTE_HOT_BRANCH, ActionId.REROUTE_SHARED_SUBPATH}:
        return _metadata(
            phase=5,
            mode=EquivalenceMode.RECIPE_CERTIFICATE,
            status=ImplementationStatus.IMPLEMENTED,
        )
    if action in {
        ActionId.REPLICATE_CLUSTERED_SMALL,
        ActionId.REPLICATE_CLUSTERED_MEDIUM,
    }:
        return _metadata(
            phase=6,
            mode=EquivalenceMode.RECIPE_CERTIFICATE,
            status=ImplementationStatus.IMPLEMENTED,
        )
    if action in {
        ActionId.BLOCKREG_DSP,
        ActionId.BLOCKREG_BRAM,
        ActionId.BLOCKREG_URAM,
    }:
        return _metadata(phase=10, mode=EquivalenceMode.RECIPE_CERTIFICATE)
    if action in {
        ActionId.MOVE_DETOUR_GUIDED,
        ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE,
    }:
        return _metadata(
            phase=7,
            mode=EquivalenceMode.EXACT_LOGICAL_HASH,
            status=ImplementationStatus.IMPLEMENTED,
        )
    if action in {
        ActionId.PBLOCK_LOCAL_REPACK,
        ActionId.CLOCKOPT_ONCE,
        ActionId.TIGHTEN_CLOCK_BOOTSTRAP,
    }:
        return _metadata(phase=10, mode=EquivalenceMode.EXACT_LOGICAL_HASH)
    raise ValueError(f"Unhandled ActionId metadata: {action}")


def _metadata(
    *,
    phase: int,
    mode: EquivalenceMode,
    status: ImplementationStatus = ImplementationStatus.NOT_IMPLEMENTED,
) -> dict[str, Any]:
    return {
        "implementation_phase": phase,
        "required_equivalence_mode": mode,
        "implementation_status": status,
        "estimated_runtime_sec": 600,
        "estimated_risk": "high",
    }
