from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import yaml

from fpl26_agent.config import repo_root
from fpl26_agent.types import ActionId, EquivalenceMode


@dataclass(frozen=True)
class ActionPreset:
    action_id: str
    params: Mapping[str, Any]
    estimated_runtime_sec: int
    estimated_risk: str
    equivalence_mode: EquivalenceMode
    preset_ref: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "params": dict(self.params),
            "estimated_runtime_sec": self.estimated_runtime_sec,
            "estimated_risk": self.estimated_risk,
            "equivalence_mode": self.equivalence_mode.value,
            "preset_ref": self.preset_ref,
        }


def build_action_presets(
    action_presets_path: str | Path | None = None,
) -> tuple[ActionPreset, ...]:
    presets = _load_action_presets(action_presets_path)
    entries: list[ActionPreset] = []
    for action in ActionId:
        metadata = _metadata_for(action)
        preset = presets.get(action.value)
        entries.append(
            ActionPreset(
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
                equivalence_mode=metadata["equivalence_mode"],
                preset_ref=None if preset is None else action.value,
            )
        )
    return tuple(entries)


def preset_by_id(
    presets: tuple[ActionPreset, ...],
    action_id: str,
) -> ActionPreset:
    for preset in presets:
        if preset.action_id == action_id:
            return preset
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
    if action in {
        ActionId.PHYSOPT_DESIGN,
        ActionId.PHYSOPT_DIRECTIVE,
        ActionId.REROUTE_HOT_BRANCH,
        ActionId.REROUTE_SHARED_SUBPATH,
        ActionId.REPLICATE_CLUSTERED_SMALL,
        ActionId.REPLICATE_CLUSTERED_MEDIUM,
        ActionId.BLOCKREG_DSP,
        ActionId.BLOCKREG_BRAM,
        ActionId.BLOCKREG_URAM,
        ActionId.CLOCKOPT_ONCE,
    }:
        return _metadata(mode=EquivalenceMode.RECIPE_CERTIFICATE)
    if action in {
        ActionId.LOCAL_REPLACE,
        ActionId.LOAD_SPLIT,
        ActionId.HARDBLOCK_LUT_FF_CLONE,
        ActionId.HARDBLOCK_NEIGHBOUR_REPAIR,
        ActionId.DETOUR_MOVE_MENU,
        ActionId.ROUTE_REGION_REPAIR,
        ActionId.HARDBLOCK_INTERFACE_REROUTE,
    }:
        return _metadata(mode=EquivalenceMode.NOT_RUN)
    if action in {
        ActionId.MOVE_DETOUR_GUIDED,
        ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE,
        ActionId.PBLOCK_LOCAL_REPACK,
        ActionId.TIGHTEN_CLOCK_BOOTSTRAP,
    }:
        return _metadata(mode=EquivalenceMode.EXACT_LOGICAL_HASH)
    raise ValueError(f"Unhandled ActionId metadata: {action}")


def _metadata(*, mode: EquivalenceMode) -> dict[str, Any]:
    return {
        "equivalence_mode": mode,
        "estimated_runtime_sec": 10800,
        "estimated_risk": "high",
    }
