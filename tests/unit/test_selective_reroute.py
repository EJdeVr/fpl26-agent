from __future__ import annotations

import unittest
from pathlib import Path

from fpl26_agent.metrics.contest_clock import ContestCriticalPath
from fpl26_agent.policy.action_catalog import ActionCatalogEntry, ImplementationStatus
from fpl26_agent.recipes.base import (
    RecipeExecutionRequest,
    RecipeMutationStatus,
    RecipeScopeKind,
    stable_scope_digest,
    validate_recipe_provenance,
)
from fpl26_agent.recipes.selective_reroute import (
    DEFAULT_ROUTE_DIRECTIVE,
    DUPLICATE_REROUTE_SCOPE,
    EMPTY_REROUTE_SCOPE,
    HOLD_RISK_REROUTE_SCOPE,
    INVALID_ROUTE_MODE,
    MULTISINK_NET_REQUIRES_PIN_SCOPE,
    NO_SHARED_PHYSICAL_REROUTE_SCOPE,
    NO_SHARED_REROUTE_SCOPE,
    P6_REPLICATION_CANDIDATE,
    REROUTE_SCOPE_OVER_LIMIT,
    ROUTE_MODE_NET_DELAY_INDIVIDUAL,
    ROUTE_MODE_PIN_AUTO_DELAY,
    ROUTE_MODE_PRESERVE_RUNTIME_REPAIR,
    SITE_LOCAL_REROUTE_SCOPE,
    UNRESOLVED_REROUTE_SCOPE,
    RerouteBranchEvidence,
    SelectiveRerouteNormalizedParams,
    SelectiveReroutePlan,
    SelectiveRerouteRecipe,
    normalize_selective_reroute_params,
    plan_selective_reroute_scope,
)
from fpl26_agent.types import ActionId, CheckpointIdentity, EquivalenceMode


class SelectiveReroutePlanningTests(unittest.TestCase):
    def test_hot_branch_scope_is_branch_pin_first(self) -> None:
        plan = plan_selective_reroute_scope(
            action_id=ActionId.REROUTE_HOT_BRANCH.value,
            params={"max_nets": 2, "max_pins": 2, "route_mode": ROUTE_MODE_PIN_AUTO_DELAY},
            estimated_runtime_sec=240,
            preset_ref=ActionId.REROUTE_HOT_BRANCH.value,
            critical_paths=(
                _path(index=2, slack=-0.2, nets=("later_a", "later_b")),
                _path(index=1, slack=-0.4, nets=("worst_a", "worst_b", "worst_c")),
            ),
        )

        self.assertEqual(plan.net_names, ())
        self.assertEqual(plan.pin_names, ("dst_worst_a/I", "dst_worst_b/I"))
        self.assertEqual(plan.source_path_indexes, (1,))
        self.assertEqual(plan.source_path_branch_indexes, {1: (0, 1)})
        self.assertEqual(plan.normalized_params.timeout_sec, 240)
        self.assertIn("branch_pin_scope", plan.reason_tags)
        self.assertEqual(plan.branch_evidence[0].net_name, "worst_a")
        self.assertEqual(plan.branch_evidence[0].source_pin, "src_worst_a/O")
        self.assertEqual(plan.branch_evidence[0].sink_pin, "dst_worst_a/I")
        self.assertEqual(plan.branch_evidence[0].path_slack_ns, -0.4)

    def test_single_sink_net_delay_individual_scope_uses_whole_net(self) -> None:
        plan = plan_selective_reroute_scope(
            action_id=ActionId.REROUTE_HOT_BRANCH.value,
            params={
                "max_nets": 2,
                "max_pins": 2,
                "route_mode": ROUTE_MODE_NET_DELAY_INDIVIDUAL,
            },
            estimated_runtime_sec=240,
            preset_ref=ActionId.REROUTE_HOT_BRANCH.value,
            critical_paths=(_path(index=1, slack=-0.4, nets=("single_a", "single_b")),),
        )

        self.assertEqual(plan.net_names, ("single_a", "single_b"))
        self.assertEqual(plan.pin_names, ())
        self.assertIn("net_delay_individual", plan.reason_tags)
        self.assertEqual(plan.scope_data()["route_steps"], ["unroute_each_net", "route_each_net_delay"])

    def test_net_delay_rejects_multisink_evidence_before_mutation(self) -> None:
        with self.assertRaisesRegex(ValueError, MULTISINK_NET_REQUIRES_PIN_SCOPE):
            plan_selective_reroute_scope(
                action_id=ActionId.REROUTE_HOT_BRANCH.value,
                params={
                    "max_nets": 2,
                    "max_pins": 2,
                    "route_mode": ROUTE_MODE_NET_DELAY_INDIVIDUAL,
                },
                estimated_runtime_sec=240,
                preset_ref=ActionId.REROUTE_HOT_BRANCH.value,
                critical_paths=(
                    _path(index=1, slack=-0.4, nets=("fanout",), sink_suffix="_a"),
                    _path(index=2, slack=-0.3, nets=("fanout",), sink_suffix="_b"),
                ),
            )

    def test_shared_subpath_scope_uses_repeated_selected_sink_pins(self) -> None:
        plan = plan_selective_reroute_scope(
            action_id=ActionId.REROUTE_SHARED_SUBPATH.value,
            params={"max_nets": 2, "max_pins": 2, "max_subpaths": 3, "route_mode": ROUTE_MODE_PIN_AUTO_DELAY},
            estimated_runtime_sec=300,
            preset_ref=ActionId.REROUTE_SHARED_SUBPATH.value,
            critical_paths=(
                _path(index=1, slack=-0.4, nets=("shared", "unique_1", "also_shared")),
                _path(index=2, slack=-0.3, nets=("shared", "unique_2")),
                _path(index=3, slack=-0.2, nets=("also_shared", "unique_3")),
                _path(index=4, slack=-0.1, nets=("ignored_by_subpath_limit",)),
            ),
        )

        self.assertEqual(plan.net_names, ())
        self.assertEqual(plan.pin_names, ("dst_shared/I", "dst_also_shared/I"))
        self.assertEqual(plan.source_path_indexes, (1, 2, 3))
        self.assertEqual(plan.source_path_branch_indexes[1], (0, 2))
        self.assertIn("shared_physical_branch", plan.reason_tags)
        self.assertGreaterEqual(len(plan.branch_evidence), 4)

    def test_shared_net_name_only_is_not_a_physical_shared_subpath(self) -> None:
        with self.assertRaisesRegex(ValueError, NO_SHARED_PHYSICAL_REROUTE_SCOPE):
            plan_selective_reroute_scope(
                action_id=ActionId.REROUTE_SHARED_SUBPATH.value,
                params={"max_nets": 2, "max_pins": 2, "max_subpaths": 3, "route_mode": ROUTE_MODE_PIN_AUTO_DELAY},
                estimated_runtime_sec=300,
                preset_ref=ActionId.REROUTE_SHARED_SUBPATH.value,
                critical_paths=(
                    _path(index=1, slack=-0.4, nets=("shared",), sink_suffix="_a"),
                    _path(index=2, slack=-0.3, nets=("shared",), sink_suffix="_b"),
                ),
            )

    def test_high_fanout_distinct_sink_cluster_records_p6_candidate(self) -> None:
        with self.assertRaisesRegex(ValueError, P6_REPLICATION_CANDIDATE):
            plan_selective_reroute_scope(
                action_id=ActionId.REROUTE_SHARED_SUBPATH.value,
                params={"max_nets": 2, "max_pins": 2, "max_subpaths": 3, "route_mode": ROUTE_MODE_PIN_AUTO_DELAY},
                estimated_runtime_sec=300,
                preset_ref=ActionId.REROUTE_SHARED_SUBPATH.value,
                critical_paths=(
                    _path(index=1, slack=-0.4, nets=("shared",), sink_suffix="_a"),
                    _path(index=2, slack=-0.3, nets=("shared",), sink_suffix="_b"),
                ),
                snapshot=type("Snapshot", (), {"fanout_cluster_score_max": 0.9})(),
                policy_thresholds=type("Thresholds", (), {"fanout_cluster_score_min": 0.4})(),
            )

    def test_plan_scope_data_is_provenance_ready_and_digest_is_stable(self) -> None:
        identity = CheckpointIdentity(Path("best.dcp"), 10, "a" * 64)
        plan = plan_selective_reroute_scope(
            action_id=ActionId.REROUTE_HOT_BRANCH.value,
            params={"max_nets": 4, "route_mode": ROUTE_MODE_PIN_AUTO_DELAY},
            estimated_runtime_sec=240,
            preset_ref=ActionId.REROUTE_HOT_BRANCH.value,
            critical_paths=(_path(index=1, slack=-0.5, nets=("n2", "n1")),),
            source_checkpoint_identity=identity,
        )

        scope_data = plan.scope_data()
        self.assertEqual(scope_data["action_id"], ActionId.REROUTE_HOT_BRANCH.value)
        self.assertEqual(scope_data["route_mode"], ROUTE_MODE_PIN_AUTO_DELAY)
        self.assertEqual(scope_data["route_directive"], DEFAULT_ROUTE_DIRECTIVE)
        self.assertEqual(scope_data["route_options"], ["-pins", "-auto_delay"])
        self.assertEqual(scope_data["max_pins"], 4)
        self.assertEqual(scope_data["net_names"], [])
        self.assertEqual(scope_data["pin_names"], ["dst_n2/I", "dst_n1/I"])
        self.assertEqual(scope_data["branch_indexes"], {"1": [0, 1]})
        self.assertEqual(scope_data["source_checkpoint_identity"]["sha256"], "a" * 64)
        self.assertEqual(scope_data["route_steps"], ["unroute_selected_pins", "route_selected_pins_auto_delay"])
        self.assertEqual(scope_data["branch_evidence"][0]["route_signature"], "n2|src_n2/O|dst_n2/I")
        self.assertEqual(
            plan.scope_digest(),
            stable_scope_digest(
                scope_kind=RecipeScopeKind.SELECTIVE_REROUTE,
                scope_data=scope_data,
            ),
        )

    def test_max_pins_defaults_to_max_nets_when_omitted(self) -> None:
        normalized = normalize_selective_reroute_params(
            action_id=ActionId.REROUTE_HOT_BRANCH.value,
            params={"max_nets": 3, "route_mode": ROUTE_MODE_PIN_AUTO_DELAY},
            estimated_runtime_sec=240,
        )

        self.assertEqual(normalized.max_pins, 3)
        self.assertEqual(normalized.to_action_params()["max_pins"], 3)

    def test_explicit_max_pins_is_accepted_and_enforced(self) -> None:
        normalized = normalize_selective_reroute_params(
            action_id=ActionId.REROUTE_HOT_BRANCH.value,
            params={"max_nets": 4, "max_pins": 1, "route_mode": ROUTE_MODE_PIN_AUTO_DELAY},
            estimated_runtime_sec=240,
        )

        self.assertEqual(normalized.max_pins, 1)
        with self.assertRaisesRegex(ValueError, REROUTE_SCOPE_OVER_LIMIT):
            SelectiveReroutePlan(
                action_id=ActionId.REROUTE_HOT_BRANCH.value,
                preset_ref=None,
                normalized_params=normalized,
                net_names=(),
                pin_names=("u_a/O", "u_b/I"),
                source_path_indexes=(1,),
                reason_tags=("test",),
                source_path_branch_indexes={1: (0,)},
                branch_evidence=(_evidence(),),
            )

    def test_normalization_rejects_unsupported_route_mode(self) -> None:
        with self.assertRaisesRegex(ValueError, INVALID_ROUTE_MODE):
            normalize_selective_reroute_params(
                action_id=ActionId.REROUTE_HOT_BRANCH.value,
                params={"max_nets": 2, "route_mode": "targeted"},
                estimated_runtime_sec=240,
            )

    def test_preserve_runtime_repair_mode_is_normalized_for_bounded_repair(self) -> None:
        normalized = normalize_selective_reroute_params(
            action_id=ActionId.REROUTE_HOT_BRANCH.value,
            params={"max_nets": 2, "route_mode": ROUTE_MODE_PRESERVE_RUNTIME_REPAIR},
            estimated_runtime_sec=240,
        )

        self.assertEqual(normalized.route_mode, ROUTE_MODE_PRESERVE_RUNTIME_REPAIR)

    def test_empty_critical_paths_fail_before_mutation(self) -> None:
        with self.assertRaisesRegex(ValueError, EMPTY_REROUTE_SCOPE):
            plan_selective_reroute_scope(
                action_id=ActionId.REROUTE_HOT_BRANCH.value,
                params={"max_nets": 2, "route_mode": ROUTE_MODE_PIN_AUTO_DELAY},
                estimated_runtime_sec=240,
                preset_ref=None,
                critical_paths=(),
            )

    def test_unresolved_scope_fails_before_mutation(self) -> None:
        with self.assertRaisesRegex(ValueError, UNRESOLVED_REROUTE_SCOPE):
            plan_selective_reroute_scope(
                action_id=ActionId.REROUTE_HOT_BRANCH.value,
                params={"max_nets": 2, "route_mode": ROUTE_MODE_PIN_AUTO_DELAY},
                estimated_runtime_sec=240,
                preset_ref=None,
                critical_paths=(_path(index=1, slack=-0.5, nets=("-",)),),
            )

    def test_site_local_branch_fails_before_mutation(self) -> None:
        with self.assertRaisesRegex(ValueError, SITE_LOCAL_REROUTE_SCOPE):
            plan_selective_reroute_scope(
                action_id=ActionId.REROUTE_HOT_BRANCH.value,
                params={"max_nets": 2, "route_mode": ROUTE_MODE_PIN_AUTO_DELAY},
                estimated_runtime_sec=240,
                preset_ref=None,
                critical_paths=(
                    _custom_path(
                        index=1,
                        slack=-0.5,
                        nets=("site_only",),
                        source_pins=("same_cell/O",),
                        sink_pins=("same_cell/I",),
                    ),
                ),
            )

    def test_hold_risk_fails_before_mutation_when_hold_margin_is_not_strong(self) -> None:
        with self.assertRaisesRegex(ValueError, HOLD_RISK_REROUTE_SCOPE):
            plan_selective_reroute_scope(
                action_id=ActionId.REROUTE_HOT_BRANCH.value,
                params={"max_nets": 2, "route_mode": ROUTE_MODE_PIN_AUTO_DELAY},
                estimated_runtime_sec=240,
                preset_ref=None,
                critical_paths=(_path(index=1, slack=-0.5, nets=("n1",)),),
                snapshot=type("Snapshot", (), {"hold_margin_min_ns": 0.01})(),
                policy_thresholds=type("Thresholds", (), {"strong_hold_margin_ns_min": 0.15})(),
            )

    def test_shared_subpath_requires_repeated_physical_scope(self) -> None:
        with self.assertRaisesRegex(ValueError, NO_SHARED_REROUTE_SCOPE):
            plan_selective_reroute_scope(
                action_id=ActionId.REROUTE_SHARED_SUBPATH.value,
                params={"max_nets": 2, "max_subpaths": 3, "route_mode": ROUTE_MODE_PIN_AUTO_DELAY},
                estimated_runtime_sec=300,
                preset_ref=None,
                critical_paths=(
                    _path(index=1, slack=-0.5, nets=("n1",)),
                    _path(index=2, slack=-0.4, nets=("n2",)),
                ),
            )

    def test_duplicate_and_over_limit_scopes_fail_before_mutation(self) -> None:
        normalized = SelectiveRerouteNormalizedParams(
            max_nets=1,
            max_pins=1,
            route_mode=ROUTE_MODE_PIN_AUTO_DELAY,
            timeout_sec=100,
        )
        with self.assertRaisesRegex(ValueError, DUPLICATE_REROUTE_SCOPE):
            SelectiveReroutePlan(
                action_id=ActionId.REROUTE_HOT_BRANCH.value,
                preset_ref=None,
                normalized_params=normalized,
                net_names=("n1", "n1"),
                pin_names=(),
                source_path_indexes=(1,),
                reason_tags=("test",),
                source_path_branch_indexes={1: (0, 1)},
                branch_evidence=(_evidence(),),
            )
        with self.assertRaisesRegex(ValueError, REROUTE_SCOPE_OVER_LIMIT):
            SelectiveReroutePlan(
                action_id=ActionId.REROUTE_HOT_BRANCH.value,
                preset_ref=None,
                normalized_params=normalized,
                net_names=("n1", "n2"),
                pin_names=(),
                source_path_indexes=(1,),
                reason_tags=("test",),
                source_path_branch_indexes={1: (0, 1)},
                branch_evidence=(_evidence(),),
            )

    def test_recipe_executes_pin_route_and_saves_candidate_with_scope_provenance(self) -> None:
        session = _RecipeFakeSession()
        recipe = SelectiveRerouteRecipe()

        result = recipe.execute(
            RecipeExecutionRequest(
                candidate_id="0001_reroute-hot-branch",
                iteration=1,
                catalog_entry=_entry(
                    ActionId.REROUTE_HOT_BRANCH.value,
                    {"max_nets": 2, "route_mode": ROUTE_MODE_PIN_AUTO_DELAY},
                    240,
                ),
                snapshot=object(),
                scratch_checkpoint_path=Path("scratch_1.dcp"),
                contest_clock="clk",
                vivado_session=session,
                critical_paths=(_path(index=1, slack=-0.5, nets=("n1", "n2")),),
                open_checkpoint_before_execution=False,
            )
        )

        self.assertTrue(result.mutated)
        self.assertEqual(
            session.calls,
            [
                (
                    "route",
                    "reroute.hot_branch",
                    ROUTE_MODE_PIN_AUTO_DELAY,
                    (),
                    ("dst_n1/I", "dst_n2/I"),
                    "Default",
                    240,
                ),
                ("save", Path("scratch_1.dcp")),
            ],
        )
        self.assertEqual(result.action_params["timeout_sec"], 240)
        self.assertEqual(result.provenance.mutation_status, RecipeMutationStatus.MUTATED_SCRATCH)
        self.assertEqual(result.provenance.scope_kind, RecipeScopeKind.SELECTIVE_REROUTE)
        self.assertEqual(result.provenance.scope_data["pin_names"], ["dst_n1/I", "dst_n2/I"])
        self.assertEqual(result.provenance.scope_data["branch_evidence"][0]["net_name"], "n1")
        self.assertNotIn("certificate", str(result.provenance.scope_data).lower())
        validate_recipe_provenance(result.provenance)

    def test_recipe_executes_individual_net_delay_route(self) -> None:
        session = _RecipeFakeSession()
        recipe = SelectiveRerouteRecipe()

        result = recipe.execute(
            RecipeExecutionRequest(
                candidate_id="0001_reroute-hot-branch",
                iteration=1,
                catalog_entry=_entry(
                    ActionId.REROUTE_HOT_BRANCH.value,
                    {"max_nets": 1, "route_mode": ROUTE_MODE_NET_DELAY_INDIVIDUAL},
                    240,
                ),
                snapshot=object(),
                scratch_checkpoint_path=Path("scratch_1.dcp"),
                contest_clock="clk",
                vivado_session=session,
                critical_paths=(_path(index=1, slack=-0.5, nets=("n1", "n2")),),
                open_checkpoint_before_execution=False,
            )
        )

        self.assertTrue(result.mutated)
        self.assertEqual(
            session.calls[0],
            (
                "route",
                "reroute.hot_branch",
                ROUTE_MODE_NET_DELAY_INDIVIDUAL,
                ("n1",),
                (),
                "Default",
                240,
            ),
        )

    def test_recipe_failed_planning_writes_schema_valid_failed_provenance(self) -> None:
        recipe = SelectiveRerouteRecipe()

        result = recipe.execute(
            RecipeExecutionRequest(
                candidate_id="0002_reroute-hot-branch",
                iteration=2,
                catalog_entry=_entry(
                    ActionId.REROUTE_HOT_BRANCH.value,
                    {"max_nets": 2, "route_mode": ROUTE_MODE_PIN_AUTO_DELAY},
                    240,
                ),
                snapshot=object(),
                scratch_checkpoint_path=Path("scratch_2.dcp"),
                contest_clock="clk",
                vivado_session=_RecipeFakeSession(),
                critical_paths=(),
                open_checkpoint_before_execution=False,
            )
        )

        self.assertFalse(result.mutated)
        self.assertEqual(result.failure_reason_code, EMPTY_REROUTE_SCOPE)
        self.assertEqual(result.provenance.mutation_status, RecipeMutationStatus.FAILED)
        self.assertEqual(result.provenance.scope_data["net_names"], [])
        self.assertEqual(result.provenance.scope_data["pin_names"], [])
        self.assertEqual(result.provenance.scope_data["source_path_indexes"], [])
        self.assertEqual(result.provenance.scope_data["branch_indexes"], {})
        self.assertEqual(result.provenance.scope_data["branch_evidence"], [])
        self.assertEqual(result.provenance.scope_data["reason_tags"], [EMPTY_REROUTE_SCOPE])
        self.assertEqual(result.provenance.failure_reason_code, EMPTY_REROUTE_SCOPE)
        validate_recipe_provenance(result.provenance)

    def test_recipe_route_timeout_fails_closed_after_planning(self) -> None:
        session = _RecipeFakeSession(fail_route=TimeoutError("timed out"))
        recipe = SelectiveRerouteRecipe()

        result = recipe.execute(
            RecipeExecutionRequest(
                candidate_id="0003_reroute-hot-branch",
                iteration=3,
                catalog_entry=_entry(
                    ActionId.REROUTE_HOT_BRANCH.value,
                    {"max_nets": 1, "route_mode": ROUTE_MODE_PIN_AUTO_DELAY},
                    240,
                ),
                snapshot=object(),
                scratch_checkpoint_path=Path("scratch_3.dcp"),
                contest_clock="clk",
                vivado_session=session,
                critical_paths=(_path(index=1, slack=-0.5, nets=("n1",)),),
                open_checkpoint_before_execution=False,
            )
        )

        self.assertFalse(result.mutated)
        self.assertEqual(result.failure_reason_code, "reroute_tool_failed")
        self.assertEqual(session.calls[0][0], "route")
        self.assertEqual(result.provenance.scope_data["pin_names"], ["dst_n1/I"])
        self.assertEqual(result.provenance.scope_data["source_path_indexes"], [1])
        self.assertEqual(result.provenance.scope_data["branch_indexes"], {"1": [0]})
        validate_recipe_provenance(result.provenance)


def _path(
    *,
    index: int,
    slack: float,
    nets: tuple[str, ...],
    sink_suffix: str = "",
) -> ContestCriticalPath:
    source_pins = tuple(f"src_{net}/O" for net in nets)
    sink_pins = tuple(f"dst_{net}{sink_suffix}/I" for net in nets)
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


def _evidence() -> RerouteBranchEvidence:
    return RerouteBranchEvidence(
        path_index=1,
        branch_index=0,
        net_name="n1",
        source_pin="src_n1/O",
        sink_pin="dst_n1/I",
        path_slack_ns=-0.1,
        path_datapath_delay_ns=4.1,
        path_net_delay_ns=2.5,
        path_logic_delay_ns=1.6,
        path_group="clk",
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


class _RecipeFakeSession:
    def __init__(self, *, fail_route: Exception | bool = False) -> None:
        self.fail_route = fail_route
        self.calls = []

    def open_checkpoint(self, dcp_path):
        self.calls.append(("open", Path(dcp_path)))

    def run_route_preset(
        self,
        *,
        preset_name,
        route_mode,
        net_names,
        pin_names=(),
        route_directive="Default",
        timeout_sec,
    ):
        self.calls.append(
            (
                "route",
                preset_name,
                route_mode,
                tuple(net_names),
                tuple(pin_names),
                route_directive,
                timeout_sec,
            )
        )
        if isinstance(self.fail_route, Exception):
            raise self.fail_route
        if self.fail_route:
            raise RuntimeError("route failed")

    def save_checkpoint(self, dcp_path):
        self.calls.append(("save", Path(dcp_path)))


if __name__ == "__main__":
    unittest.main()
