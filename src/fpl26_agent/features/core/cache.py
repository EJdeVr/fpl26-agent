from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

from fpl26_agent.features.core.design_state import FeatureStageKey


T = TypeVar("T")


@dataclass(frozen=True)
class FeatureCacheAccess:
    key: FeatureStageKey
    hit: bool


@dataclass(frozen=True)
class FeatureCacheRecord:
    key: FeatureStageKey
    value: object


class FeatureStageCache:
    """Small in-memory cache for feature provider stage outputs."""

    def __init__(self) -> None:
        self._records: dict[FeatureStageKey, FeatureCacheRecord] = {}

    def get(self, key: FeatureStageKey) -> FeatureCacheRecord | None:
        _validate_key(key)
        return self._records.get(key)

    def put(self, key: FeatureStageKey, value: object) -> FeatureCacheRecord:
        _validate_key(key)
        record = FeatureCacheRecord(key=key, value=value)
        self._records[key] = record
        return record

    def get_or_compute(
        self,
        key: FeatureStageKey,
        compute: Callable[[], T],
    ) -> tuple[T, FeatureCacheAccess]:
        _validate_key(key)
        record = self._records.get(key)
        if record is not None:
            return record.value, FeatureCacheAccess(key=key, hit=True)  # type: ignore[return-value]
        value = compute()
        self._records[key] = FeatureCacheRecord(key=key, value=value)
        return value, FeatureCacheAccess(key=key, hit=False)

    def clear(self) -> None:
        self._records.clear()

    def __len__(self) -> int:
        return len(self._records)


def _validate_key(key: FeatureStageKey) -> None:
    if not isinstance(key, FeatureStageKey):
        raise TypeError("key must be a FeatureStageKey")
