from __future__ import annotations

from pathlib import Path

import pytest

from fpl26_agent.features.core import (
    FeatureDesignState,
    FeatureStageKey,
    FeatureStageCache,
    feature_config_fingerprint,
    schema_fingerprint,
)
from fpl26_agent.features.core.cache import FeatureCacheAccess, FeatureCacheRecord
from fpl26_agent.types import CheckpointIdentity


def test_feature_stage_cache_imports_from_core_package() -> None:
    assert FeatureStageCache is not None
    assert FeatureCacheAccess is not None
    assert FeatureCacheRecord is not None


def test_cache_stores_and_retrieves_by_equivalent_key() -> None:
    cache = FeatureStageCache()
    key = _key()
    value = {"payload": "same identity"}

    record = cache.put(key, value)

    assert record.key == key
    assert record.value is value
    assert cache.get(_key()) is record


@pytest.mark.parametrize(
    "mutation",
    [
        {"generation_id": 2},
        {"checkpoint": "other.dcp"},
        {"target_clock": "clk_other"},
        {"stage": "group_index"},
        {"config": {"limit": 2}},
        {"schema": "schema_v2"},
        {"dependencies": ("dependency_v2",)},
    ],
)
def test_cache_misses_when_key_identity_changes(mutation: dict[str, object]) -> None:
    cache = FeatureStageCache()
    cache.put(_key(), "cached")

    if "checkpoint" in mutation:
        mutation = dict(mutation)
        mutation["checkpoint"] = _checkpoint(str(mutation["checkpoint"]))
    changed_key = _key(**mutation)

    assert cache.get(changed_key) is None


def test_get_or_compute_computes_once_for_equivalent_keys() -> None:
    cache = FeatureStageCache()
    calls = 0

    def compute() -> object:
        nonlocal calls
        calls += 1
        return {"calls": calls}

    first, first_access = cache.get_or_compute(_key(), compute)
    second, second_access = cache.get_or_compute(_key(), compute)

    assert first is second
    assert calls == 1
    assert first_access.hit is False
    assert second_access.hit is True


def test_compute_exceptions_are_not_cached() -> None:
    cache = FeatureStageCache()
    calls = 0

    def fail_once() -> object:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("boom")
        return "ok"

    with pytest.raises(RuntimeError, match="boom"):
        cache.get_or_compute(_key(), fail_once)

    value, access = cache.get_or_compute(_key(), fail_once)

    assert value == "ok"
    assert access.hit is False
    assert calls == 2


def test_invalid_keys_fail_clearly() -> None:
    cache = FeatureStageCache()
    with pytest.raises(TypeError, match="FeatureStageKey"):
        cache.get("not-a-key")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="FeatureStageKey"):
        cache.put("not-a-key", object())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="stage"):
        _key(stage="")
    with pytest.raises(ValueError, match="schema_version"):
        FeatureStageKey(
            design_state=_design_state(),
            stage="stage",
            config_fingerprint=feature_config_fingerprint({}),
            schema_version="",
        )
    with pytest.raises(ValueError, match="config_fingerprint"):
        FeatureStageKey(
            design_state=_design_state(),
            stage="stage",
            config_fingerprint="",
            schema_version="schema_v1",
        )


def test_cache_instances_do_not_share_records() -> None:
    first = FeatureStageCache()
    second = FeatureStageCache()

    first.put(_key(), "cached")

    assert second.get(_key()) is None
    assert len(first) == 1
    assert len(second) == 0


def _key(
    *,
    generation_id: int = 1,
    checkpoint: CheckpointIdentity | None = None,
    target_clock: str = "clk_fpl26contest",
    stage: str = "full_production_result",
    config: object = None,
    schema: str = "schema_v1",
    dependencies: tuple[object, ...] = ("dependency_v1",),
) -> FeatureStageKey:
    return FeatureStageKey(
        design_state=_design_state(
            generation_id=generation_id,
            checkpoint=checkpoint,
            target_clock=target_clock,
        ),
        stage=stage,
        config_fingerprint=feature_config_fingerprint({"limit": 1} if config is None else config),
        schema_version=schema_fingerprint(schema),
        dependency_fingerprints=tuple(
            feature_config_fingerprint(dependency) for dependency in dependencies
        ),
    )


def _design_state(
    *,
    generation_id: int = 1,
    checkpoint: CheckpointIdentity | None = None,
    target_clock: str = "clk_fpl26contest",
) -> FeatureDesignState:
    return FeatureDesignState(
        generation_id=generation_id,
        checkpoint=checkpoint or _checkpoint("design.dcp"),
        target_clock=target_clock,
    )


def _checkpoint(name: str) -> CheckpointIdentity:
    return CheckpointIdentity(
        path=Path(name),
        byte_count=1234,
        sha256=f"sha-{name}",
    )
