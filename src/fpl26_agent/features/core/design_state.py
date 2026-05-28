from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Mapping

from fpl26_agent.types import CheckpointIdentity


@dataclass(frozen=True)
class FeatureDesignState:
    generation_id: int
    checkpoint: CheckpointIdentity
    target_clock: str

    def __post_init__(self) -> None:
        _validate_generation_id(self.generation_id)
        if not isinstance(self.checkpoint, CheckpointIdentity):
            raise TypeError("checkpoint must be a CheckpointIdentity")
        _validate_target_clock(self.target_clock)

    @classmethod
    def from_lifecycle(
        cls,
        *,
        lifecycle: Any,
        target_clock: str,
    ) -> FeatureDesignState:
        generation_id = lifecycle.generation_id
        _validate_generation_id(generation_id)
        _validate_target_clock(target_clock)
        return cls(
            generation_id=generation_id,
            checkpoint=lifecycle.feature_checkpoint_identity(),
            target_clock=target_clock,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "generation_id": self.generation_id,
            "checkpoint": self.checkpoint.to_dict(),
            "target_clock": self.target_clock,
        }


@dataclass(frozen=True)
class FeatureStageKey:
    design_state: FeatureDesignState
    stage: str
    config_fingerprint: str
    schema_version: str
    dependency_fingerprints: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.design_state, FeatureDesignState):
            raise TypeError("design_state must be a FeatureDesignState")
        for name in ("stage", "config_fingerprint", "schema_version"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value:
                raise ValueError(f"{name} must be a non-empty string")
        if not isinstance(self.dependency_fingerprints, tuple):
            raise TypeError("dependency_fingerprints must be a tuple")
        if any(
            not isinstance(fingerprint, str) or not fingerprint
            for fingerprint in self.dependency_fingerprints
        ):
            raise ValueError("dependency_fingerprints must contain non-empty strings")

    def to_dict(self) -> dict[str, Any]:
        return {
            "design_state": self.design_state.to_dict(),
            "stage": self.stage,
            "config_fingerprint": self.config_fingerprint,
            "schema_version": self.schema_version,
            "dependency_fingerprints": list(self.dependency_fingerprints),
        }


def stable_fingerprint(value: object) -> str:
    normalized = _normalize_for_fingerprint(value)
    payload = json.dumps(
        normalized,
        allow_nan=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def feature_config_fingerprint(value: object) -> str:
    return stable_fingerprint({"kind": "feature_config", "value": value})


def schema_fingerprint(value: object) -> str:
    return stable_fingerprint({"kind": "schema", "value": value})


def _validate_generation_id(value: object) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError("generation_id must be an integer")


def _validate_target_clock(value: object) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("target_clock must be a non-empty string")


def _normalize_for_fingerprint(value: object) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        return _normalize_for_fingerprint(to_dict())
    if is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: _normalize_for_fingerprint(getattr(value, field.name))
            for field in fields(value)
        }
    if isinstance(value, Mapping):
        return {
            _normalize_mapping_key(key): _normalize_for_fingerprint(item)
            for key, item in sorted(
                value.items(),
                key=lambda pair: _normalize_mapping_key(pair[0]),
            )
        }
    if isinstance(value, (list, tuple)):
        return [_normalize_for_fingerprint(item) for item in value]
    raise TypeError(f"Cannot fingerprint value of type {type(value).__name__}")


def _normalize_mapping_key(key: object) -> str:
    normalized = _normalize_for_fingerprint(key)
    if not isinstance(normalized, str):
        normalized = json.dumps(
            normalized,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        )
    return normalized
