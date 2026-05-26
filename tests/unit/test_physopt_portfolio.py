from __future__ import annotations

import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from fpl26_agent.actions.presets import ActionPreset
from fpl26_agent.actions.presets import build_action_presets, preset_by_id
from fpl26_agent.recipes.base import RecipeExecutionRequest, RecipeMutationStatus
from fpl26_agent.recipes.physopt_portfolio import (
    INVALID_PHYSOPT_GROUP_SELECTION,
    INVALID_PHYSOPT_MODE,
    PHYSOPT_TOOL_FAILED,
    PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT,
    PHYSOPT_SCOPED_ROUTING_OPT,
    PhysoptPortfolioRecipe,
    normalize_physopt_params,
    physopt_attempt_action_params,
    physopt_attempt_scope_digest,
    physopt_scope_digest,
    resolve_selected_candidate_groups,
)
from fpl26_agent.types import ActionId
from tests.evidence_fixtures import (
    candidate_path_group_snapshot,
    evidence_feature_snapshot_dict,
    evidence_feature_snapshot_object,
    path_group_validation_export,
)


class PhysoptPortfolioTests(unittest.TestCase):
    def test_normalizes_runtime_and_explore_timeouts_from_action_presets(self) -> None:
        runtime = preset_by_id(build_action_presets(), ActionId.PHYSOPT_RUNTIME.value)
        explore = preset_by_id(build_action_presets(), ActionId.PHYSOPT_EXPLORE.value)

        runtime_params = normalize_physopt_params(
            action_id=runtime.action_id,
            params={**runtime.params, "target_path_group_ids": _target_ids()},
            estimated_runtime_sec=runtime.estimated_runtime_sec,
        )
        explore_params = normalize_physopt_params(
            action_id=explore.action_id,
            params={**explore.params, "target_path_group_ids": _target_ids()},
            estimated_runtime_sec=explore.estimated_runtime_sec,
        )

        self.assertEqual(runtime_params.to_action_params(), {
            "physopt_mode": PHYSOPT_SCOPED_ROUTING_OPT,
            "target_path_group_ids": list(_target_ids()),
            "timeout_sec": 180,
        })
        self.assertEqual(explore_params.to_action_params(), {
            "physopt_mode": PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT,
            "target_path_group_ids": list(_target_ids()),
            "timeout_sec": 420,
        })

    def test_missing_physopt_mode_fails_before_vivado_mutation(self) -> None:
        with self.assertRaisesRegex(ValueError, INVALID_PHYSOPT_MODE):
            normalize_physopt_params(
                action_id=ActionId.PHYSOPT_RUNTIME.value,
                params={"target_path_group_ids": _target_ids()},
                estimated_runtime_sec=180,
            )

    def test_scope_digest_is_stable_for_same_normalized_params(self) -> None:
        first = physopt_scope_digest(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            params={
                "physopt_mode": PHYSOPT_SCOPED_ROUTING_OPT,
                "target_path_group_ids": _target_ids(),
            },
            estimated_runtime_sec=180,
            preset_ref=ActionId.PHYSOPT_RUNTIME.value,
        )
        second = physopt_scope_digest(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            params={
                "physopt_mode": PHYSOPT_SCOPED_ROUTING_OPT,
                "target_path_group_ids": _target_ids(),
            },
            estimated_runtime_sec=180,
            preset_ref=ActionId.PHYSOPT_RUNTIME.value,
        )

        self.assertEqual(first, second)

    def test_attempt_helpers_fall_back_for_invalid_presets(self) -> None:
        digest = physopt_attempt_scope_digest(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            params={
                "physopt_mode": PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT,
                "target_path_group_ids": list(_target_ids()),
            },
            estimated_runtime_sec=180,
            preset_ref=ActionId.PHYSOPT_RUNTIME.value,
        )
        params = physopt_attempt_action_params(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            params={
                "physopt_mode": PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT,
                "target_path_group_ids": list(_target_ids()),
            },
            estimated_runtime_sec=180,
        )

        self.assertTrue(digest.startswith("recipe-scope-sha256:"))
        self.assertEqual(
            params,
            {
                "physopt_mode": PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT,
                "target_path_group_ids": list(_target_ids()),
            },
        )

    def test_recipe_executes_open_physopt_save_with_explicit_timeout(self) -> None:
        entry = _entry_with_target_ids(ActionId.PHYSOPT_EXPLORE.value)
        session = _FakePhysoptSession()

        result = PhysoptPortfolioRecipe().execute(
            RecipeExecutionRequest(
                candidate_id="0001_physopt-explore",
                iteration=1,
                catalog_entry=entry,
                snapshot=_measurement_snapshot(),
                scratch_checkpoint_path=Path("scratch_1.dcp"),
                contest_clock="clk_fpl26contest",
                vivado_session=session,
            )
        )

        self.assertTrue(result.mutated)
        self.assertEqual(result.action_params["timeout_sec"], 420)
        self.assertEqual(session.calls, [
            ("open", Path("scratch_1.dcp")),
            (
                "physopt",
                "physopt.explore",
                PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT,
                _target_ids(),
                420,
            ),
            ("save", Path("scratch_1.dcp")),
        ])
        self.assertEqual(
            result.provenance.mutation_status,
            RecipeMutationStatus.MUTATED_SCRATCH,
        )

    def test_recipe_can_run_on_current_loaded_design_without_opening_scratch(self) -> None:
        entry = _entry_with_target_ids(ActionId.PHYSOPT_RUNTIME.value)
        session = _FakePhysoptSession()

        result = PhysoptPortfolioRecipe().execute(
            RecipeExecutionRequest(
                candidate_id="0001_physopt-runtime",
                iteration=1,
                catalog_entry=entry,
                snapshot=_measurement_snapshot(),
                scratch_checkpoint_path=Path("scratch_1.dcp"),
                contest_clock="clk_fpl26contest",
                vivado_session=session,
                open_checkpoint_before_execution=False,
            )
        )

        self.assertTrue(result.mutated)
        self.assertEqual(session.calls, [
            (
                "physopt",
                "physopt.runtime",
                PHYSOPT_SCOPED_ROUTING_OPT,
                _target_ids(),
                180,
            ),
            ("save", Path("scratch_1.dcp")),
        ])

    def test_recipe_returns_failed_result_on_tool_error(self) -> None:
        entry = _entry_with_target_ids(ActionId.PHYSOPT_RUNTIME.value)
        session = _FakePhysoptSession(fail=True)

        result = PhysoptPortfolioRecipe().execute(
            RecipeExecutionRequest(
                candidate_id="0001_physopt-runtime",
                iteration=1,
                catalog_entry=entry,
                snapshot=_measurement_snapshot(),
                scratch_checkpoint_path=Path("scratch_1.dcp"),
                contest_clock="clk_fpl26contest",
                vivado_session=session,
            )
        )

        self.assertFalse(result.mutated)
        self.assertEqual(result.failure_reason_code, PHYSOPT_TOOL_FAILED)
        self.assertEqual(result.provenance.failure_reason_code, PHYSOPT_TOOL_FAILED)

    def test_resolve_rejects_non_exact_selector_kind(self) -> None:
        feature_snapshot = evidence_feature_snapshot_dict()
        feature_snapshot["candidate_path_group_snapshot"]["candidate_path_groups"][0][
            "selector"
        ]["group_kind"] = "unknown_kind"
        source = SimpleNamespace(
            feature_snapshot=feature_snapshot,
            feature_extraction_result=SimpleNamespace(
                path_group_validation_export=path_group_validation_export()
            ),
        )

        with self.assertRaisesRegex(ValueError, INVALID_PHYSOPT_GROUP_SELECTION):
            resolve_selected_candidate_groups(
                source,
                target_path_group_ids=_target_ids(),
            )


class _FakePhysoptSession:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.calls = []

    def open_checkpoint(self, path):
        self.calls.append(("open", Path(path)))

    def run_candidate_group_physopt(
        self,
        *,
        preset_name,
        physopt_mode=None,
        target_candidate_group_ids=(),
        group_path_commands=(),
        cleanup_group_path_commands=(),
        report_dir=None,
        timeout_sec,
    ):
        self.calls.append(
            ("physopt", preset_name, physopt_mode, tuple(target_candidate_group_ids), timeout_sec)
        )
        if self.fail:
            raise RuntimeError("physopt failed")
        return SimpleNamespace(
            target_candidate_group_ids=tuple(target_candidate_group_ids),
            group_path_commands=tuple(group_path_commands),
            cleanup_group_path_commands=tuple(cleanup_group_path_commands),
            physopt_command="phys_opt_design",
            local_timing=(),
            global_timing=(),
            reports={},
            cleanup_succeeded=True,
        )

    def save_checkpoint(self, path):
        self.calls.append(("save", Path(path)))


def _target_ids() -> tuple[str, ...]:
    snapshot = candidate_path_group_snapshot()
    return (snapshot["current_most_critical_group_id"],)


def _entry_with_target_ids(action_id: str) -> ActionPreset:
    entry = preset_by_id(build_action_presets(), action_id)
    return replace(
        entry,
        params={**entry.params, "target_path_group_ids": list(_target_ids())},
    )


def _measurement_snapshot():
    return SimpleNamespace(
        feature_snapshot=evidence_feature_snapshot_object(),
        feature_extraction_result=SimpleNamespace(
            path_group_validation_export=path_group_validation_export()
        ),
    )


if __name__ == "__main__":
    unittest.main()
