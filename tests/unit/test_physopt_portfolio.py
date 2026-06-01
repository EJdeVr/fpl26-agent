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
    INVALID_PHYSOPT_DIRECTIVE,
    PHYSOPT_TOOL_FAILED,
    PHYSOPT_ROUTING_OPT,
    PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT,
    PHYSOPT_SCOPED_ROUTING_OPT,
    UNSUPPORTED_GENERATED_PATH_GROUP_KIND,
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
            "physopt_directive": PHYSOPT_ROUTING_OPT,
            "physopt_mode": PHYSOPT_SCOPED_ROUTING_OPT,
            "target_path_group_ids": list(_target_ids()),
            "timeout_sec": 180,
        })
        self.assertEqual(explore_params.to_action_params(), {
            "physopt_directive": "placement_routing_opt",
            "physopt_mode": PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT,
            "target_path_group_ids": list(_target_ids()),
            "timeout_sec": 420,
        })

    def test_missing_physopt_directive_fails_before_vivado_mutation(self) -> None:
        with self.assertRaisesRegex(ValueError, INVALID_PHYSOPT_DIRECTIVE):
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
                "placement_routing_opt",
                PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT,
                ("-placement_opt", "-routing_opt"),
                _target_ids(),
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
                PHYSOPT_ROUTING_OPT,
                PHYSOPT_SCOPED_ROUTING_OPT,
                ("-routing_opt",),
                _target_ids(),
                _target_ids(),
                180,
            ),
            ("save", Path("scratch_1.dcp")),
        ])
        expected_group = candidate_path_group_snapshot()["candidate_path_groups"][0]
        self.assertEqual(
            result.provenance.scope_data["group_path_commands"],
            [expected_group["group_path_command"]],
        )
        self.assertEqual(
            result.provenance.scope_data["cleanup_group_path_commands"],
            [expected_group["cleanup_group_path_command"]],
        )
        self.assertNotIn(
            "path_group_tcl_resolution_statuses",
            result.provenance.scope_data,
        )
        self.assertNotIn(
            "path_group_tcl_resolution_status",
            result.provenance.scope_data["selected_group_validation"][0],
        )

    def test_recipe_runs_global_physopt_without_path_groups(self) -> None:
        entry = preset_by_id(build_action_presets(), ActionId.PHYSOPT_ROUTING_OPT.value)
        session = _FakePhysoptSession()

        result = PhysoptPortfolioRecipe().execute(
            RecipeExecutionRequest(
                candidate_id="0001_physopt-routing_opt",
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
        self.assertEqual(result.action_params["physopt_directive"], PHYSOPT_ROUTING_OPT)
        self.assertNotIn("target_path_group_ids", result.action_params)
        self.assertEqual(result.provenance.scope_data["path_group_source"], "none")
        self.assertEqual(result.provenance.scope_data["physopt_command"], "phys_opt_design -routing_opt")
        self.assertEqual(session.calls[0], (
            "physopt",
            "physopt.routing_opt",
            PHYSOPT_ROUTING_OPT,
            PHYSOPT_ROUTING_OPT,
            ("-routing_opt",),
            (),
            (),
            180,
        ))

    def test_recipe_runs_with_existing_vivado_path_groups(self) -> None:
        entry = preset_by_id(build_action_presets(), ActionId.PHYSOPT_HOLD_FIX.value)
        entry = replace(
            entry,
            params={**entry.params, "vivado_path_groups": ["pg_a", "pg_b"]},
        )
        session = _FakePhysoptSession()

        result = PhysoptPortfolioRecipe().execute(
            RecipeExecutionRequest(
                candidate_id="0001_physopt-hold_fix",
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
        self.assertEqual(result.provenance.scope_data["path_group_source"], "vivado_existing")
        self.assertEqual(result.provenance.scope_data["vivado_path_groups"], ["pg_a", "pg_b"])
        self.assertEqual(
            result.provenance.scope_data["physopt_command"],
            "phys_opt_design -hold_fix -path_groups {pg_a pg_b}",
        )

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

    def test_resolve_rejects_unsupported_generated_group_kind(self) -> None:
        feature_snapshot = evidence_feature_snapshot_dict()
        feature_snapshot["candidate_path_group_snapshot"]["candidate_path_groups"][0][
            "group_kind"
        ] = "unknown_kind"
        source = SimpleNamespace(
            feature_snapshot=feature_snapshot,
            feature_extraction_result=SimpleNamespace(),
        )

        with self.assertRaisesRegex(ValueError, UNSUPPORTED_GENERATED_PATH_GROUP_KIND):
            resolve_selected_candidate_groups(
                source,
                target_path_group_ids=_target_ids(),
            )

    def test_resolves_clustered_generated_group_without_legacy_validation(self) -> None:
        feature_snapshot = evidence_feature_snapshot_dict()
        feature_snapshot["candidate_path_group_snapshot"]["candidate_path_groups"][0][
            "generated_group_path_tcl"
        ] = "phys_opt_design -routing_opt"
        source = SimpleNamespace(
            feature_snapshot=feature_snapshot,
            feature_extraction_result=SimpleNamespace(),
        )

        selected = resolve_selected_candidate_groups(
            source,
            target_path_group_ids=_target_ids(),
        )

        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].candidate_group_id, "PG_AUTO_0")
        self.assertEqual(selected[0].generated_vivado_path_group_name, "PG_AUTO_0")
        self.assertEqual(selected[0].group_kind, "critical_path_branch_cluster")
        self.assertIn("-through ${PG_AUTO_0_THROUGH}", selected[0].group_path_command)
        self.assertIn("group_path -default", selected[0].cleanup_group_path_command)
        self.assertFalse(hasattr(selected[0], "tcl_resolution"))

    def test_resolves_exact_seed_boundary_fallback_without_through(self) -> None:
        group = candidate_path_group_snapshot()["candidate_path_groups"][0]
        group = {
            **group,
            "candidate_group_id": "PG_AUTO_1",
            "generated_vivado_path_group_name": "PG_AUTO_1",
            "group_name": "PG_AUTO_1",
            "group_kind": "exact_seed_boundary",
            "no_through_fallback": True,
            "covered_seed_count": 1,
            "emit_through": None,
            "emit_through_object_kind": None,
            "emit_through_object_name": None,
            "match_anchor": None,
            "covered_seed_path_ids": ["seed_path_0001"],
            "from_set": ["top/src_reg/C"],
            "to_set": ["top/dst_reg/D"],
            "group_width": 1,
            "generated_group_path_tcl": (
                "set PG_AUTO_1_FROM [get_pins -quiet [list {top/src_reg/C}]]\n"
                "set PG_AUTO_1_TO [get_pins -quiet [list {top/dst_reg/D}]]\n"
                "group_path -name {PG_AUTO_1} \\\n"
                "  -from ${PG_AUTO_1_FROM} \\\n"
                "  -to   ${PG_AUTO_1_TO}"
            ),
            "group_path_command": (
                "set PG_AUTO_1_FROM [get_pins -quiet [list {top/src_reg/C}]]\n"
                "set PG_AUTO_1_TO [get_pins -quiet [list {top/dst_reg/D}]]\n"
                "group_path -name {PG_AUTO_1} \\\n"
                "  -from ${PG_AUTO_1_FROM} \\\n"
                "  -to   ${PG_AUTO_1_TO}"
            ),
            "cleanup_group_path_command": (
                "group_path -default \\\n"
                "  -from ${PG_AUTO_1_FROM} \\\n"
                "  -to   ${PG_AUTO_1_TO}"
            ),
        }
        source = {
            "candidate_path_group_snapshot": candidate_path_group_snapshot(
                current_most_critical_group_id="PG_AUTO_1",
                candidate_path_groups=[group],
            )
        }

        selected = resolve_selected_candidate_groups(
            source,
            target_path_group_ids=("PG_AUTO_1",),
        )

        self.assertEqual(selected[0].group_kind, "exact_seed_boundary")
        self.assertNotIn("-through", selected[0].group_path_command)
        self.assertNotIn("-through", selected[0].cleanup_group_path_command)

    def test_missing_group_path_command_is_rejected(self) -> None:
        snapshot = candidate_path_group_snapshot()
        snapshot["candidate_path_groups"][0]["group_path_command"] = ""

        with self.assertRaisesRegex(ValueError, "missing_generated_path_group_tcl"):
            resolve_selected_candidate_groups(
                {"candidate_path_group_snapshot": snapshot},
                target_path_group_ids=_target_ids(),
            )

    def test_missing_cleanup_group_path_command_is_rejected(self) -> None:
        snapshot = candidate_path_group_snapshot()
        snapshot["candidate_path_groups"][0]["cleanup_group_path_command"] = ""

        with self.assertRaisesRegex(ValueError, "invalid_generated_path_group_tcl"):
            resolve_selected_candidate_groups(
                {"candidate_path_group_snapshot": snapshot},
                target_path_group_ids=_target_ids(),
            )

    def test_unsafe_group_path_command_is_rejected(self) -> None:
        snapshot = candidate_path_group_snapshot()
        snapshot["candidate_path_groups"][0]["group_path_command"] += (
            "\nphys_opt_design -routing_opt"
        )

        with self.assertRaisesRegex(ValueError, "invalid_generated_path_group_tcl"):
            resolve_selected_candidate_groups(
                {"candidate_path_group_snapshot": snapshot},
                target_path_group_ids=_target_ids(),
            )

    def test_generated_vivado_name_can_differ_from_candidate_id(self) -> None:
        snapshot = candidate_path_group_snapshot()
        group = snapshot["candidate_path_groups"][0]
        group["candidate_group_id"] = "pg_1234567890"
        snapshot["current_most_critical_group_id"] = "pg_1234567890"
        source = {
            "candidate_path_group_snapshot": snapshot,
        }
        entry = preset_by_id(build_action_presets(), ActionId.PHYSOPT_RUNTIME.value)
        entry = replace(
            entry,
            params={
                **entry.params,
                "target_path_group_ids": ["pg_1234567890"],
            },
        )
        session = _FakePhysoptSession()

        result = PhysoptPortfolioRecipe().execute(
            RecipeExecutionRequest(
                candidate_id="0001_physopt-runtime",
                iteration=1,
                catalog_entry=entry,
                snapshot=source,
                scratch_checkpoint_path=Path("scratch_1.dcp"),
                contest_clock="clk_fpl26contest",
                vivado_session=session,
                open_checkpoint_before_execution=False,
            )
        )

        self.assertTrue(result.mutated)
        self.assertEqual(
            session.calls[0][5:7],
            (("PG_AUTO_0",), ("pg_1234567890",)),
        )
        self.assertEqual(
            result.provenance.scope_data["path_group_names"],
            ["PG_AUTO_0"],
        )
        self.assertEqual(
            result.provenance.scope_data["target_candidate_group_ids"],
            ["pg_1234567890"],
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

    def run_physopt_design(
        self,
        *,
        preset_name,
        physopt_directive,
        physopt_mode,
        physopt_options,
        path_group_names,
        target_candidate_group_ids=(),
        group_path_commands=(),
        cleanup_group_path_commands=(),
        report_dir=None,
        timeout_sec,
    ):
        self.calls.append(
            (
                "physopt",
                preset_name,
                physopt_directive,
                physopt_mode,
                tuple(physopt_options),
                tuple(path_group_names),
                tuple(target_candidate_group_ids),
                timeout_sec,
            )
        )
        if self.fail:
            raise RuntimeError("physopt failed")
        command = "phys_opt_design " + " ".join(physopt_options)
        if path_group_names:
            command += " -path_groups {" + " ".join(path_group_names) + "}"
        return SimpleNamespace(
            target_candidate_group_ids=tuple(target_candidate_group_ids),
            path_group_names=tuple(path_group_names),
            group_path_commands=tuple(group_path_commands),
            cleanup_group_path_commands=tuple(cleanup_group_path_commands),
            physopt_command=command,
            local_timing=(),
            global_timing=(
                SimpleNamespace(
                    label="before",
                    setup_wns_ns=-0.2,
                    setup_tns_ns=-2.0,
                    report_file=Path("reports/before.rpt"),
                ),
                SimpleNamespace(
                    label="after",
                    setup_wns_ns=-0.1,
                    setup_tns_ns=-1.0,
                    report_file=Path("reports/after.rpt"),
                ),
            ),
            reports={
                "report_dir": "reports",
                "global_timing_before": "reports/before.rpt",
                "global_timing_after": "reports/after.rpt",
                "report_phys_opt": "reports/physopt.rpt",
                "local_timing": {},
            },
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
        feature_extraction_result=SimpleNamespace(),
    )


if __name__ == "__main__":
    unittest.main()
