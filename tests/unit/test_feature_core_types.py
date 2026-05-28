from __future__ import annotations

import unittest
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from types import SimpleNamespace

from fpl26_agent.config import FeatureExtractionConfig
from fpl26_agent.features.core import (
    DesignEvidenceBundle,
    FeatureDesignState,
    FeatureStageKey,
    feature_config_fingerprint,
    schema_fingerprint,
    stable_fingerprint,
)
from fpl26_agent.types import CheckpointIdentity


class FeatureCoreTypesTests(unittest.TestCase):
    def test_core_package_imports(self) -> None:
        self.assertIsNotNone(DesignEvidenceBundle)
        self.assertIsNotNone(FeatureDesignState)
        self.assertIsNotNone(stable_fingerprint)

    def test_design_evidence_bundle_preserves_extraction_result_fields(self) -> None:
        result = _legacy_result()

        bundle = DesignEvidenceBundle.from_extraction_result(result)

        for field_name in _LEGACY_RESULT_FIELDS:
            self.assertIs(getattr(bundle, field_name), getattr(result, field_name))

    def test_design_state_uses_lifecycle_generation_and_feature_identity(self) -> None:
        checkpoint = _checkpoint_identity()
        lifecycle = FakeLifecycle(generation_id=7, checkpoint=checkpoint)

        state = FeatureDesignState.from_lifecycle(
            lifecycle=lifecycle,
            target_clock="clk_fpl26contest",
        )

        self.assertTrue(lifecycle.feature_identity_requested)
        self.assertEqual(state.generation_id, 7)
        self.assertIs(state.checkpoint, checkpoint)
        self.assertEqual(state.target_clock, "clk_fpl26contest")
        self.assertEqual(
            state.to_dict(),
            {
                "generation_id": 7,
                "checkpoint": checkpoint.to_dict(),
                "target_clock": "clk_fpl26contest",
            },
        )

    def test_design_state_rejects_missing_generation_id(self) -> None:
        lifecycle = FakeLifecycle(generation_id=None, checkpoint=_checkpoint_identity())

        with self.assertRaisesRegex(ValueError, "generation_id"):
            FeatureDesignState.from_lifecycle(
                lifecycle=lifecycle,
                target_clock="clk_fpl26contest",
            )

    def test_design_state_rejects_non_integer_generation_id(self) -> None:
        lifecycle = FakeLifecycle(generation_id="7", checkpoint=_checkpoint_identity())

        with self.assertRaisesRegex(ValueError, "generation_id"):
            FeatureDesignState.from_lifecycle(
                lifecycle=lifecycle,
                target_clock="clk_fpl26contest",
            )

    def test_design_state_rejects_empty_target_clock(self) -> None:
        lifecycle = FakeLifecycle(generation_id=1, checkpoint=_checkpoint_identity())

        with self.assertRaisesRegex(ValueError, "target_clock"):
            FeatureDesignState.from_lifecycle(lifecycle=lifecycle, target_clock="")

        with self.assertRaisesRegex(ValueError, "target_clock"):
            FeatureDesignState(
                generation_id=1,
                checkpoint=_checkpoint_identity(),
                target_clock="  ",
            )

    def test_design_state_propagates_lifecycle_identity_errors(self) -> None:
        lifecycle = FakeLifecycle(
            generation_id=1,
            checkpoint=_checkpoint_identity(),
            error=RuntimeError("not clean best"),
        )

        with self.assertRaisesRegex(RuntimeError, "not clean best"):
            FeatureDesignState.from_lifecycle(
                lifecycle=lifecycle,
                target_clock="clk_fpl26contest",
            )

    def test_fingerprint_is_stable_across_mapping_order(self) -> None:
        left = {"b": [3, 2, 1], "a": {"z": True, "y": None}}
        right = {"a": {"y": None, "z": True}, "b": [3, 2, 1]}

        self.assertEqual(stable_fingerprint(left), stable_fingerprint(right))

    def test_fingerprint_supports_local_object_shapes(self) -> None:
        value = {
            "dataclass": FrozenRecord(name="alpha", values=(1, 2)),
            "to_dict": DictBacked(Path("relative/input.dcp")),
            "path": Path("relative/input.dcp"),
            "enum": FingerprintEnum.VALUE,
            "tuple": ("x", 3),
            "list": ["x", 3],
            "config": FeatureExtractionConfig(
                critical_path_count=10,
                high_fanout_min=100,
            ),
        }

        digest = stable_fingerprint(value)

        self.assertEqual(len(digest), 64)
        self.assertEqual(digest, stable_fingerprint(value))

    def test_config_and_schema_fingerprints_change_with_input(self) -> None:
        baseline = FeatureExtractionConfig(
            critical_path_count=10,
            high_fanout_min=100,
        )
        changed = FeatureExtractionConfig(
            critical_path_count=11,
            high_fanout_min=100,
        )

        self.assertNotEqual(
            feature_config_fingerprint(baseline),
            feature_config_fingerprint(changed),
        )
        self.assertNotEqual(
            schema_fingerprint("schema_v1"),
            schema_fingerprint("schema_v2"),
        )

    def test_feature_stage_key_serializes_design_state(self) -> None:
        state = FeatureDesignState(
            generation_id=1,
            checkpoint=_checkpoint_identity(),
            target_clock="clk_fpl26contest",
        )
        key = FeatureStageKey(
            design_state=state,
            stage="seed_pool",
            config_fingerprint="a" * 64,
            schema_version="schema_v1",
            dependency_fingerprints=("b" * 64,),
        )

        payload = key.to_dict()

        self.assertEqual(payload["design_state"], state.to_dict())
        self.assertEqual(payload["dependency_fingerprints"], ["b" * 64])


_LEGACY_RESULT_FIELDS = (
    "feature_snapshot",
    "artifacts",
    "vivado_critical_path_export",
    "path_group_seed_pool_export",
    "path_group_branch_extraction_report",
    "path_group_anchor_resolution",
    "path_group_clustering",
    "path_group_generated_tcl",
    "path_group_tcl_resolution",
    "path_group_seed_clustering_checkpoint",
    "path_group_predicate_mapping_payload",
    "rapidwright_mapping_report",
    "rapidwright_enrichment_report",
    "vivado_blocker_report",
    "cross_group_context_diagnostics",
    "derived_evidence_flags_diagnostics",
    "operation_log",
)


def _legacy_result() -> SimpleNamespace:
    return SimpleNamespace(
        **{
            field_name: ({"field": field_name} if field_name != "operation_log" else ())
            for field_name in _LEGACY_RESULT_FIELDS
        }
    )


def _checkpoint_identity() -> CheckpointIdentity:
    return CheckpointIdentity(
        path=Path("designs/current_best.dcp"),
        byte_count=1234,
        sha256="abc123",
    )


class FakeLifecycle:
    def __init__(
        self,
        *,
        generation_id: object,
        checkpoint: CheckpointIdentity,
        error: Exception | None = None,
    ) -> None:
        self.generation_id = generation_id
        self.checkpoint = checkpoint
        self.error = error
        self.feature_identity_requested = False

    def feature_checkpoint_identity(self) -> CheckpointIdentity:
        self.feature_identity_requested = True
        if self.error is not None:
            raise self.error
        return self.checkpoint


@dataclass(frozen=True)
class FrozenRecord:
    name: str
    values: tuple[int, ...]


class DictBacked:
    def __init__(self, path: Path) -> None:
        self.path = path

    def to_dict(self) -> dict[str, object]:
        return {"path": self.path, "enabled": True}


class FingerprintEnum(Enum):
    VALUE = "value"


if __name__ == "__main__":
    unittest.main()
