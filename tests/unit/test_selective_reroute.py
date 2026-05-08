from __future__ import annotations

import unittest
import shutil
import uuid
from contextlib import contextmanager
from pathlib import Path

from fpl26_agent.metrics.contest_clock import ContestCriticalPath
from fpl26_agent.policy.action_catalog import ActionCatalogEntry, ImplementationStatus
from fpl26_agent.recipes.base import (
    RecipeExecutionRequest,
    RecipeMutationStatus,
    RecipeScopeKind,
    validate_recipe_provenance,
)
from fpl26_agent.recipes.selective_reroute import (
    AMBIGUOUS_REROUTE_SCOPE,
    CLOCK_OR_STATIC_REROUTE_SCOPE,
    DAMAGE_MODE_BRANCH_SUBTREE,
    EMPTY_REROUTE_SCOPE,
    FIXED_ROUTE_REROUTE_SCOPE,
    HOLD_RISK_REROUTE_SCOPE,
    REPAIR_MODE_AUTO,
    REPAIR_MODE_TARGETED_NETS,
    VIVADO_REPAIR_MODE_TARGETED_NETS_AUTO_DELAY,
    CANDIDATE_CHECKPOINT_IDENTITY_MISMATCH,
    CONTROL_FANOUT_REROUTE_SCOPE,
    RAPIDWRIGHT_CHECKPOINT_IDENTITY_MISMATCH,
    RW_ROUTE_LOCALIZATION_FAILED,
    SITE_LOCAL_REROUTE_SCOPE,
    UNRESOLVED_REROUTE_SCOPE,
    VIVADO_REPAIR_FAILED,
    SelectiveRerouteRecipe,
    normalize_selective_reroute_params,
    plan_selective_reroute_scope,
)
from fpl26_agent.types import ActionId, EquivalenceMode
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint


class SelectiveReroutePlanningTests(unittest.TestCase):
    def test_hot_branch_plan_is_timing_evidence_not_vivado_scope(self) -> None:
        plan = plan_selective_reroute_scope(
            action_id=ActionId.REROUTE_HOT_BRANCH.value,
            params={
                "max_branches": 2,
                "damage_mode": DAMAGE_MODE_BRANCH_SUBTREE,
                "repair_mode": REPAIR_MODE_AUTO,
            },
            estimated_runtime_sec=240,
            preset_ref=ActionId.REROUTE_HOT_BRANCH.value,
            critical_paths=(
                _path(index=2, slack=-0.2, nets=("later",)),
                _path(index=1, slack=-0.4, nets=("worst_a", "worst_b")),
            ),
        )

        scope = plan.scope_data()
        self.assertEqual(plan.source_path_indexes, (2, 1))
        self.assertEqual(scope["timing_evidence_net_names"], ["later", "worst_a"])
        self.assertEqual(scope["timing_evidence_sink_pins"], ["dst_later/D", "dst_worst_a/D"])
        self.assertNotIn("net_names", scope)
        self.assertNotIn("pin_names", scope)
        self.assertEqual(scope["rw_localization"], None)
        self.assertIn("ranked_branch_selection", plan.reason_tags)

    def test_shared_subpath_plan_uses_repeated_physical_branch_evidence(self) -> None:
        plan = plan_selective_reroute_scope(
            action_id=ActionId.REROUTE_SHARED_SUBPATH.value,
            params={
                "max_branches": 4,
                "max_subpaths": 3,
                "damage_mode": DAMAGE_MODE_BRANCH_SUBTREE,
                "repair_mode": REPAIR_MODE_AUTO,
            },
            estimated_runtime_sec=300,
            preset_ref=ActionId.REROUTE_SHARED_SUBPATH.value,
            critical_paths=(
                _path(index=1, slack=-0.4, nets=("shared", "unique_1")),
                _path(index=2, slack=-0.3, nets=("shared", "unique_2")),
                _path(index=3, slack=-0.2, nets=("also_shared",)),
            ),
        )

        self.assertEqual(plan.source_path_indexes, (1,))
        self.assertEqual([e.net_name for e in plan.branch_evidence], ["shared"])
        self.assertIn("shared_physical_branch", plan.reason_tags)
        self.assertIn("ranked_branch_selection", plan.reason_tags)

    def test_stable_scope_digest_for_same_evidence(self) -> None:
        kwargs = dict(
            action_id=ActionId.REROUTE_HOT_BRANCH.value,
            params={"max_branches": 1, "damage_mode": DAMAGE_MODE_BRANCH_SUBTREE},
            estimated_runtime_sec=240,
            preset_ref=ActionId.REROUTE_HOT_BRANCH.value,
            critical_paths=(_path(index=1, slack=-0.5, nets=("n1",)),),
        )

        self.assertEqual(
            plan_selective_reroute_scope(**kwargs).scope_digest(),
            plan_selective_reroute_scope(**kwargs).scope_digest(),
        )

    def test_planning_rejects_empty_unresolved_static_and_site_local(self) -> None:
        base = {
            "action_id": ActionId.REROUTE_HOT_BRANCH.value,
            "params": {"max_branches": 1, "damage_mode": DAMAGE_MODE_BRANCH_SUBTREE},
            "estimated_runtime_sec": 240,
            "preset_ref": None,
        }
        with self.assertRaisesRegex(ValueError, EMPTY_REROUTE_SCOPE):
            plan_selective_reroute_scope(**base, critical_paths=())
        with self.assertRaisesRegex(ValueError, UNRESOLVED_REROUTE_SCOPE):
            plan_selective_reroute_scope(
                **base,
                critical_paths=(_path(index=1, slack=-0.1, nets=("-",)),),
            )
        with self.assertRaisesRegex(ValueError, CLOCK_OR_STATIC_REROUTE_SCOPE):
            plan_selective_reroute_scope(
                **base,
                critical_paths=(_path(index=1, slack=-0.1, nets=("gnd",)),),
            )
        with self.assertRaisesRegex(ValueError, SITE_LOCAL_REROUTE_SCOPE):
            plan_selective_reroute_scope(
                **base,
                critical_paths=(
                    _custom_path(
                        index=1,
                        slack=-0.1,
                        nets=("n1",),
                        source_pins=("u/O",),
                        sink_pins=("u/I",),
                    ),
                ),
            )

    def test_hold_risk_fails_before_rw_request(self) -> None:
        with self.assertRaisesRegex(ValueError, HOLD_RISK_REROUTE_SCOPE):
            plan_selective_reroute_scope(
                action_id=ActionId.REROUTE_HOT_BRANCH.value,
                params={"max_branches": 1, "damage_mode": DAMAGE_MODE_BRANCH_SUBTREE},
                estimated_runtime_sec=240,
                preset_ref=None,
                critical_paths=(_path(index=1, slack=-0.5, nets=("n1",)),),
                snapshot=type("Snapshot", (), {"hold_margin_min_ns": 0.01})(),
                policy_thresholds=type("Thresholds", (), {"strong_hold_margin_ns_min": 0.15})(),
            )

    def test_normalized_action_params_are_clean_hybrid_terms(self) -> None:
        params = normalize_selective_reroute_params(
            action_id=ActionId.REROUTE_HOT_BRANCH.value,
            params={"max_branches": 2, "damage_mode": DAMAGE_MODE_BRANCH_SUBTREE},
            estimated_runtime_sec=240,
        ).to_action_params()

        self.assertEqual(params["max_branches"], 2)
        self.assertEqual(params["repair_mode"], REPAIR_MODE_AUTO)
        self.assertNotIn("route_mode", params)

    def test_recipe_executes_rw_damage_then_vivado_candidate_repair(self) -> None:
        vivado = _RecipeFakeVivado()
        rw = _RecipeFakeRw()
        recipe = SelectiveRerouteRecipe()

        with _workspace_tempdir() as tmp:
            scratch = Path(tmp) / "scratch_1.dcp"
            result = recipe.execute(
                RecipeExecutionRequest(
                    candidate_id="0001_reroute-hot-branch",
                    iteration=1,
                    catalog_entry=_entry(
                        ActionId.REROUTE_HOT_BRANCH.value,
                        {"max_branches": 1, "damage_mode": DAMAGE_MODE_BRANCH_SUBTREE},
                        240,
                    ),
                    snapshot=object(),
                    scratch_checkpoint_path=scratch,
                    contest_clock="clk",
                    vivado_session=vivado,
                    rw_worker=rw,
                    critical_paths=(_path(index=1, slack=-0.5, nets=("n1",)),),
                    open_checkpoint_before_execution=False,
                    source_checkpoint_identity=_identity("working_best.dcp"),
                )
            )

        self.assertTrue(result.mutated)
        self.assertEqual(rw.requests[0]["branch_evidence"][0]["net_name"], "n1")
        self.assertEqual(rw.requests[0]["source_checkpoint_identity"]["byte_count"], 12)
        self.assertEqual(
            vivado.calls,
            [
                ("open", scratch),
                ("repair", REPAIR_MODE_TARGETED_NETS, ("n1",), (), 240),
                ("save", scratch),
            ],
        )
        scope = result.provenance.scope_data
        self.assertEqual(scope["rw_localization"]["disturbed_route"]["pip_count"], 3)
        self.assertEqual(scope["rw_localization"]["repair_scope"]["net_names"], ["n1"])
        validate_recipe_provenance(result.provenance)

    def test_recipe_sends_candidate_pool_and_records_rw_selected_subset(self) -> None:
        vivado = _RecipeFakeVivado()
        rw = _RecipeFakeRw(selected_branch_index=1)

        with _workspace_tempdir() as tmp:
            scratch = Path(tmp) / "scratch_1.dcp"
            result = SelectiveRerouteRecipe().execute(
                RecipeExecutionRequest(
                    candidate_id="0001_reroute-hot-branch",
                    iteration=1,
                    catalog_entry=_entry(
                        ActionId.REROUTE_HOT_BRANCH.value,
                        {"max_branches": 1, "damage_mode": DAMAGE_MODE_BRANCH_SUBTREE},
                        240,
                    ),
                    snapshot=object(),
                    scratch_checkpoint_path=scratch,
                    contest_clock="clk",
                    vivado_session=vivado,
                    rw_worker=rw,
                    critical_paths=(
                        _path(index=1, slack=-0.5, nets=("first_choice",)),
                        _path(index=2, slack=-0.49, nets=("rw_valid_choice",)),
                    ),
                    open_checkpoint_before_execution=False,
                    source_checkpoint_identity=_identity("working_best.dcp"),
                )
            )

        self.assertTrue(result.mutated)
        self.assertEqual(rw.requests[0]["max_branches"], 1)
        self.assertEqual(
            [item["net_name"] for item in rw.requests[0]["branch_evidence"]],
            ["first_choice", "rw_valid_choice"],
        )
        self.assertEqual(
            vivado.calls[1],
            ("repair", REPAIR_MODE_TARGETED_NETS, ("rw_valid_choice",), (), 240),
        )
        scope = result.provenance.scope_data
        self.assertEqual(scope["timing_evidence_net_names"], ["rw_valid_choice"])
        self.assertEqual(
            scope["rw_localization"]["candidate_scope"]["candidate_count"],
            2,
        )
        self.assertEqual(
            scope["rw_localization"]["candidate_scope"]["selected_branch_count"],
            1,
        )

    def test_recipe_rejects_unverified_worker_candidate_before_vivado_open(self) -> None:
        vivado = _RecipeFakeVivado()
        with _workspace_tempdir() as tmp:
            scratch = Path(tmp) / "scratch_1.dcp"
            result = SelectiveRerouteRecipe().execute(
                RecipeExecutionRequest(
                    candidate_id="0002_reroute-hot-branch",
                    iteration=2,
                    catalog_entry=_entry(
                        ActionId.REROUTE_HOT_BRANCH.value,
                        {"max_branches": 1, "damage_mode": DAMAGE_MODE_BRANCH_SUBTREE},
                        240,
                    ),
                    snapshot=object(),
                    scratch_checkpoint_path=scratch,
                    contest_clock="clk",
                    vivado_session=vivado,
                    rw_worker=_RecipeFakeRw(candidate_path_override=Path(tmp) / "other.dcp"),
                    critical_paths=(_path(index=1, slack=-0.5, nets=("n1",)),),
                    open_checkpoint_before_execution=False,
                    source_checkpoint_identity=_identity("working_best.dcp"),
                )
            )

        self.assertFalse(result.mutated)
        self.assertEqual(
            result.failure_reason_code,
            CANDIDATE_CHECKPOINT_IDENTITY_MISMATCH,
        )
        self.assertEqual(vivado.calls, [])

    def test_auto_repair_uses_net_scope_for_unfriendly_vivado_pin_names(self) -> None:
        vivado = _RecipeFakeVivado()
        weird_sink = (
            "isp_int/demosaic_inst/linebuffer_inst/"
            "linebuffer_sdpram[3].sdpram/pipe_0_tuser[0]_i_1__2/I1"
        )
        with _workspace_tempdir() as tmp:
            scratch = Path(tmp) / "scratch_1.dcp"
            result = SelectiveRerouteRecipe().execute(
                RecipeExecutionRequest(
                    candidate_id="0002_reroute-hot-branch",
                    iteration=2,
                    catalog_entry=_entry(
                        ActionId.REROUTE_HOT_BRANCH.value,
                        {
                            "max_branches": 1,
                            "damage_mode": DAMAGE_MODE_BRANCH_SUBTREE,
                            "repair_mode": REPAIR_MODE_AUTO,
                        },
                        240,
                    ),
                    snapshot=object(),
                    scratch_checkpoint_path=scratch,
                    contest_clock="clk",
                    vivado_session=vivado,
                    rw_worker=_RecipeFakeRw(),
                    critical_paths=(
                        _custom_path(
                            index=1,
                            slack=-0.5,
                            nets=("n1",),
                            source_pins=("src/Q",),
                            sink_pins=(weird_sink,),
                        ),
                    ),
                    open_checkpoint_before_execution=False,
                    source_checkpoint_identity=_identity("working_best.dcp"),
                )
            )

        self.assertTrue(result.mutated)
        self.assertEqual(
            vivado.calls[1],
            ("repair", REPAIR_MODE_TARGETED_NETS, ("n1",), (), 240),
        )

    def test_explicit_auto_delay_repair_mode_is_vivado_only(self) -> None:
        vivado = _RecipeFakeVivado()
        rw = _RecipeFakeRw()

        with _workspace_tempdir() as tmp:
            scratch = Path(tmp) / "scratch_1.dcp"
            result = SelectiveRerouteRecipe().execute(
                RecipeExecutionRequest(
                    candidate_id="0002_reroute-hot-branch",
                    iteration=2,
                    catalog_entry=_entry(
                        ActionId.REROUTE_HOT_BRANCH.value,
                        {
                            "max_branches": 1,
                            "damage_mode": DAMAGE_MODE_BRANCH_SUBTREE,
                            "repair_mode": VIVADO_REPAIR_MODE_TARGETED_NETS_AUTO_DELAY,
                        },
                        240,
                    ),
                    snapshot=object(),
                    scratch_checkpoint_path=scratch,
                    contest_clock="clk",
                    vivado_session=vivado,
                    rw_worker=rw,
                    critical_paths=(_path(index=1, slack=-0.5, nets=("n1",)),),
                    open_checkpoint_before_execution=False,
                    source_checkpoint_identity=_identity("working_best.dcp"),
                )
            )

        self.assertTrue(result.mutated)
        self.assertEqual(rw.requests[0]["repair_mode"], REPAIR_MODE_TARGETED_NETS)
        self.assertEqual(
            vivado.calls[1],
            ("repair", VIVADO_REPAIR_MODE_TARGETED_NETS_AUTO_DELAY, ("n1",), (), 240),
        )

    def test_hot_branch_penalizes_control_like_nets(self) -> None:
        plan = plan_selective_reroute_scope(
            action_id=ActionId.REROUTE_HOT_BRANCH.value,
            params={
                "max_branches": 1,
                "damage_mode": DAMAGE_MODE_BRANCH_SUBTREE,
                "repair_mode": REPAIR_MODE_AUTO,
            },
            estimated_runtime_sec=240,
            preset_ref=ActionId.REROUTE_HOT_BRANCH.value,
            critical_paths=(
                _custom_path(
                    index=1,
                    slack=-0.5,
                    nets=("axis_tvalid",),
                    source_pins=("src_ctrl/Q",),
                    sink_pins=("dst_ctrl/D",),
                ),
                _custom_path(
                    index=2,
                    slack=-0.49,
                    nets=("data_path",),
                    source_pins=("src_data/Q",),
                    sink_pins=("dst_data/D",),
                ),
            ),
        )

        self.assertEqual([e.net_name for e in plan.branch_evidence], ["data_path"])

    def test_rw_no_scope_reason_is_not_tool_failure(self) -> None:
        recipe = SelectiveRerouteRecipe()
        result = recipe.execute(
            RecipeExecutionRequest(
                candidate_id="0002_reroute-hot-branch",
                iteration=2,
                catalog_entry=_entry(
                    ActionId.REROUTE_HOT_BRANCH.value,
                    {"max_branches": 1, "damage_mode": DAMAGE_MODE_BRANCH_SUBTREE},
                    240,
                ),
                snapshot=object(),
                scratch_checkpoint_path=Path("scratch_2.dcp"),
                contest_clock="clk",
                vivado_session=_RecipeFakeVivado(),
                rw_worker=_RecipeFakeRw(error_reason=AMBIGUOUS_REROUTE_SCOPE),
                critical_paths=(_path(index=1, slack=-0.5, nets=("n1",)),),
                open_checkpoint_before_execution=False,
                source_checkpoint_identity=_identity("working_best.dcp"),
            )
        )

        self.assertFalse(result.mutated)
        self.assertEqual(result.failure_reason_code, AMBIGUOUS_REROUTE_SCOPE)
        self.assertNotEqual(result.failure_reason_code, "reroute_tool_failed")
        validate_recipe_provenance(result.provenance)

    def test_rw_exception_and_vivado_repair_failure_have_stable_reasons(self) -> None:
        for rw_worker, vivado, reason in (
            (_ExplodingRw(), _RecipeFakeVivado(), "rw_unroute_failed"),
            (_RecipeFakeRw(), _RecipeFakeVivado(fail_repair=True), VIVADO_REPAIR_FAILED),
            (_RecipeFakeRw(error_reason=RW_ROUTE_LOCALIZATION_FAILED), _RecipeFakeVivado(), RW_ROUTE_LOCALIZATION_FAILED),
            (_RecipeFakeRw(error_reason=FIXED_ROUTE_REROUTE_SCOPE), _RecipeFakeVivado(), FIXED_ROUTE_REROUTE_SCOPE),
            (
                _RecipeFakeRw(error_reason=RAPIDWRIGHT_CHECKPOINT_IDENTITY_MISMATCH),
                _RecipeFakeVivado(),
                RAPIDWRIGHT_CHECKPOINT_IDENTITY_MISMATCH,
            ),
            (
                _RecipeFakeRw(error_reason=CONTROL_FANOUT_REROUTE_SCOPE),
                _RecipeFakeVivado(),
                CONTROL_FANOUT_REROUTE_SCOPE,
            ),
        ):
            with self.subTest(reason=reason):
                with _workspace_tempdir() as tmp:
                    scratch = Path(tmp) / "scratch_3.dcp"
                    result = SelectiveRerouteRecipe().execute(
                        RecipeExecutionRequest(
                            candidate_id="0003_reroute-hot-branch",
                            iteration=3,
                            catalog_entry=_entry(
                                ActionId.REROUTE_HOT_BRANCH.value,
                                {"max_branches": 1, "damage_mode": DAMAGE_MODE_BRANCH_SUBTREE},
                                240,
                            ),
                            snapshot=object(),
                            scratch_checkpoint_path=scratch,
                            contest_clock="clk",
                            vivado_session=vivado,
                            rw_worker=rw_worker,
                            critical_paths=(_path(index=1, slack=-0.5, nets=("n1",)),),
                            open_checkpoint_before_execution=False,
                            source_checkpoint_identity=_identity("working_best.dcp"),
                        )
                    )
                self.assertFalse(result.mutated)
                self.assertEqual(result.failure_reason_code, reason)


def _path(
    *,
    index: int,
    slack: float,
    nets: tuple[str, ...],
    sink_suffix: str = "",
) -> ContestCriticalPath:
    source_pins = tuple(f"src_{net}/Q" for net in nets)
    sink_pins = tuple(f"dst_{net}{sink_suffix}/D" for net in nets)
    return _custom_path(
        index=index,
        slack=slack,
        nets=nets,
        source_pins=source_pins,
        sink_pins=sink_pins,
    )


def _custom_path(
    *,
    index: int,
    slack: float,
    nets: tuple[str, ...],
    source_pins: tuple[str, ...],
    sink_pins: tuple[str, ...],
) -> ContestCriticalPath:
    return ContestCriticalPath(
        path_index=index,
        slack_ns=slack,
        requirement_ns=4.0,
        datapath_delay_ns=4.0 - slack,
        net_delay_ns=2.5,
        logic_delay_ns=1.5,
        logic_levels=3,
        group="clk",
        startpoint_pin="start/Q",
        endpoint_pin="end/D",
        pins=("start/Q", "end/D"),
        cells=("start", "end"),
        nets=nets,
        net_source_pins=source_pins,
        net_sink_pins=sink_pins,
    )


def _entry(action_id: str, params: dict, estimated_runtime_sec: int) -> ActionCatalogEntry:
    return ActionCatalogEntry(
        action_id=action_id,
        params=params,
        estimated_runtime_sec=estimated_runtime_sec,
        estimated_risk="medium",
        required_equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        implementation_phase=5,
        implementation_status=ImplementationStatus.IMPLEMENTED,
        preset_ref=action_id,
    )


def _identity(path: str) -> dict:
    return {"path": path, "byte_count": 12, "sha256": "a" * 64}


@contextmanager
def _workspace_tempdir():
    root = Path(__file__).resolve().parent / "_tmp_selective_reroute"
    root.mkdir(parents=True, exist_ok=True)
    path = root / uuid.uuid4().hex
    path.mkdir()
    try:
        yield str(path)
    finally:
        shutil.rmtree(path, ignore_errors=True)


class _RecipeFakeVivado:
    def __init__(self, *, fail_repair: bool = False) -> None:
        self.fail_repair = fail_repair
        self.calls = []

    def open_checkpoint(self, dcp_path):
        self.calls.append(("open", Path(dcp_path)))

    def run_route_repair(self, *, repair_mode, net_names=(), pin_names=(), timeout_sec):
        self.calls.append(("repair", repair_mode, tuple(net_names), tuple(pin_names), timeout_sec))
        if self.fail_repair:
            raise RuntimeError("repair failed")

    def save_checkpoint(self, dcp_path):
        self.calls.append(("save", Path(dcp_path)))


class _RecipeFakeRw:
    def __init__(
        self,
        *,
        error_reason: str | None = None,
        candidate_path_override: Path | None = None,
        selected_branch_index: int | None = None,
    ) -> None:
        self.error_reason = error_reason
        self.candidate_path_override = candidate_path_override
        self.selected_branch_index = selected_branch_index
        self.requests = []

    def localize_and_unroute_selective_reroute(self, **kwargs):
        self.requests.append(kwargs)
        if self.error_reason:
            return type("Response", (), {"result": {"status": "error", "rejection_reason": self.error_reason}})()
        candidate = Path(self.candidate_path_override or kwargs["candidate_dcp_path"])
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.write_text("rw candidate", encoding="utf-8")
        identity = fingerprint_checkpoint(candidate)
        evidence = list(kwargs["branch_evidence"])
        if self.selected_branch_index is None:
            selected = evidence[: int(kwargs.get("max_branches", len(evidence)))]
        else:
            selected = [evidence[self.selected_branch_index]]
        selected_net_names = [item["net_name"] for item in selected]
        return type(
            "Response",
            (),
            {
                "result": {
                    "status": "ok",
                    "candidate_dcp_path": str(candidate),
                    "resolved_scope": {
                        "net_names": selected_net_names,
                        "branch_count": len(selected),
                    },
                    "disturbed_route": {"pip_count": 3},
                    "repair_scope": {
                        "mode": REPAIR_MODE_TARGETED_NETS,
                        "net_names": selected_net_names,
                        "pin_names": [],
                    },
                    "selected_branch_evidence": selected,
                    "candidate_scope": {
                        "candidate_count": len(evidence),
                        "selected_branch_count": len(selected),
                        "rejected_counts_by_reason": {},
                    },
                    "source_checkpoint_identity": kwargs.get("source_checkpoint_identity") or {},
                    "candidate_checkpoint_identity": identity.to_dict(),
                }
            },
        )()


class _ExplodingRw:
    def localize_and_unroute_selective_reroute(self, **kwargs):
        raise RuntimeError("worker died")


if __name__ == "__main__":
    unittest.main()
