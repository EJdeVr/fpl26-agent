from __future__ import annotations

import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from fpl26_agent.config import repo_root
from fpl26_agent.recipes.base import (
    RecipeMutationStatus,
    RecipeProvenance,
    RecipeScopeKind,
)
from fpl26_agent.utils.json_io import read_json


class RecipeProvenanceSchemaTests(unittest.TestCase):
    def test_physopt_provenance_validates_against_schema(self) -> None:
        validator = _validator()

        validator.validate(_physopt_provenance().to_dict())

    def test_reroute_hot_branch_provenance_validates_against_schema(self) -> None:
        validator = _validator()

        validator.validate(_reroute_provenance("reroute.hot_branch").to_dict())

    def test_reroute_shared_subpath_provenance_validates_against_schema(self) -> None:
        validator = _validator()

        validator.validate(_reroute_provenance("reroute.shared_subpath").to_dict())

    def test_failed_reroute_provenance_allows_empty_source_evidence(self) -> None:
        validator = _validator()

        validator.validate(_failed_reroute_provenance().to_dict())

    def test_failed_provenance_requires_failure_reason(self) -> None:
        validator = _validator()
        invalid = _physopt_provenance().to_dict()
        invalid["mutation_status"] = "FAILED"
        invalid["failure_reason_code"] = None

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_non_physical_equivalence_mode_is_rejected(self) -> None:
        validator = _validator()
        invalid = _physopt_provenance().to_dict()
        invalid["equivalence_mode"] = "EXACT_LOGICAL_HASH"

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_reroute_provenance_rejects_empty_scope_data(self) -> None:
        validator = _validator()
        invalid = _reroute_provenance("reroute.hot_branch").to_dict()
        invalid["scope_data"] = {}

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_reroute_provenance_rejects_empty_net_and_pin_scope(self) -> None:
        validator = _validator()
        invalid = _reroute_provenance("reroute.hot_branch").to_dict()
        invalid["scope_data"]["rw_localization"] = None

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_reroute_provenance_requires_source_path_indexes(self) -> None:
        validator = _validator()
        invalid = _reroute_provenance("reroute.hot_branch").to_dict()
        del invalid["scope_data"]["source_path_indexes"]

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_mutated_reroute_provenance_rejects_empty_source_path_indexes(self) -> None:
        validator = _validator()
        invalid = _reroute_provenance("reroute.hot_branch").to_dict()
        invalid["scope_data"]["source_path_indexes"] = []

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_reroute_provenance_requires_reason_tags(self) -> None:
        validator = _validator()
        invalid = _reroute_provenance("reroute.hot_branch").to_dict()
        del invalid["scope_data"]["reason_tags"]

        self.assertTrue(list(validator.iter_errors(invalid)))


def _validator() -> Draft202012Validator:
    return Draft202012Validator(
        read_json(repo_root() / "schemas" / "recipe_provenance.schema.json")
    )


def _physopt_provenance() -> RecipeProvenance:
    return RecipeProvenance(
        candidate_id="0001_physopt-runtime",
        iteration=1,
        action_id="physopt.runtime",
        preset_ref="physopt.runtime",
        action_params={
            "physopt_directive": "routing_opt",
            "physopt_mode": "scoped_routing_opt",
            "target_path_group_ids": ["pg_1234567890"],
            "timeout_sec": 180,
        },
        scratch_checkpoint_path=Path("scratch_1.dcp"),
        mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
        recipe_name="physopt_portfolio",
        recipe_version="physopt-portfolio-v2",
        scope_kind=RecipeScopeKind.PHYSOPT_DESIGN,
        scope_data={
            "preset_ref": "physopt.runtime",
            "physopt_mode": "scoped_routing_opt",
            "physopt_directive": "routing_opt",
            "path_group_source": "generated_candidate",
            "path_group_names": ["pg_1234567890"],
            "target_candidate_group_ids": ["pg_1234567890"],
            "vivado_path_groups": [],
            "options": ["-routing_opt", "-path_groups", "pg_1234567890"],
            "physopt_command": "phys_opt_design -routing_opt -path_groups {pg_1234567890}",
            "timeout_sec": 180,
            "source_checkpoint_identity": {
                "path": "best.dcp",
                "byte_count": 10,
                "sha256": "a" * 64,
            },
            "selected_group_validation": [],
            "group_path_commands": [
                "set pg_1234567890_FROM [get_pins -quiet [list {top/src_reg/C}]]\n"
                "set pg_1234567890_TO [get_pins -quiet [list {top/dst_reg/D}]]\n"
                "group_path -name pg_1234567890 \\\n"
                "  -from ${pg_1234567890_FROM} \\\n"
                "  -to   ${pg_1234567890_TO}",
            ],
            "cleanup_group_path_commands": [
                "group_path -default \\\n"
                "  -from ${pg_1234567890_FROM} \\\n"
                "  -to   ${pg_1234567890_TO}",
            ],
            "reports": {},
            "local_timing": [
                {
                    "candidate_group_id": "pg_1234567890",
                    "worst_slack_before_ns": -0.2,
                    "worst_slack_after_ns": -0.1,
                    "path_count_before": 1,
                    "path_count_after": 1,
                    "report_file_before": "reports/pg_1234567890_before.rpt",
                    "report_file_after": "reports/pg_1234567890_after.rpt",
                }
            ],
            "global_timing": {
                "after": {
                    "setup_wns_ns": -0.1,
                    "setup_tns_ns": -1.0,
                    "report_file": "reports/timing_summary_after.rpt",
                }
            },
            "cleanup_succeeded": True,
            "evidence_used": [],
            "expected_risks": [],
            "post_run_checks": [],
        },
    )


def _reroute_provenance(action_id: str) -> RecipeProvenance:
    return RecipeProvenance(
        candidate_id=f"0002_{action_id.replace('.', '-')}",
        iteration=2,
        action_id=action_id,
        preset_ref=action_id,
        action_params={
            "max_branches": 2,
            "damage_mode": "branch_subtree",
            "repair_mode": "auto",
            "timeout_sec": 240,
        },
        scratch_checkpoint_path=Path("scratch_2.dcp"),
        mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
        recipe_name="selective_reroute",
        recipe_version="p5-seam3",
        scope_kind=RecipeScopeKind.SELECTIVE_REROUTE,
        scope_data={
            "recipe": "selective_reroute",
            "recipe_version": "p5-seam3",
            "action_id": action_id,
            "preset_ref": action_id,
            "damage_mode": "branch_subtree",
            "repair_mode": "auto",
            "timeout_sec": 240,
            "max_branches": 2,
            "max_subpaths": 4 if action_id == "reroute.shared_subpath" else None,
            "source_path_indexes": [1, 2],
            "branch_indexes": {"1": [0], "2": [1]},
            "selected_branch_evidence": [
                {
                    "path_index": 1,
                    "branch_index": 0,
                    "net_name": "top/net_a",
                    "source_pin": "top/src_a/Q",
                    "sink_pin": "top/sink_a/D",
                    "path_slack_ns": -0.2,
                    "path_datapath_delay_ns": 4.2,
                    "path_net_delay_ns": 2.7,
                    "path_logic_delay_ns": 1.5,
                    "path_group": "clk_fpl26contest",
                    "route_signature": "top/net_a|top/src_a/Q|top/sink_a/D",
                },
                {
                    "path_index": 2,
                    "branch_index": 1,
                    "net_name": "top/net_b",
                    "source_pin": "top/src_b/Q",
                    "sink_pin": "top/sink_b/D",
                    "path_slack_ns": -0.1,
                    "path_datapath_delay_ns": 4.1,
                    "path_net_delay_ns": 2.6,
                    "path_logic_delay_ns": 1.5,
                    "path_group": "clk_fpl26contest",
                    "route_signature": "top/net_b|top/src_b/Q|top/sink_b/D",
                },
            ],
            "route_signatures": [
                "top/net_a|top/src_a/Q|top/sink_a/D",
                "top/net_b|top/src_b/Q|top/sink_b/D",
            ],
            "timing_evidence_net_names": ["top/net_a", "top/net_b"],
            "timing_evidence_sink_pins": ["top/sink_a/D", "top/sink_b/D"],
            "source_checkpoint_identity": {
                "path": "best.dcp",
                "byte_count": 10,
                "sha256": "a" * 64,
            },
            "reason_tags": ["branch_pin_scope"],
            "rw_localization": {
                "status": "ok",
                "candidate_dcp_path": "scratch_2.dcp",
                "resolved_scope": {"net_names": ["top/net_a", "top/net_b"]},
                "disturbed_route": {"pip_count": 5},
                "repair_scope": {
                    "mode": "targeted_nets_delay",
                    "net_names": ["top/net_a", "top/net_b"],
                    "pin_names": [],
                },
                "selected_branch_evidence": [],
                "source_checkpoint_identity": {},
                "candidate_checkpoint_identity": {},
            },
            "vivado_repair": {
                "command_family": "route_design",
                "repair_mode": "targeted_nets_delay",
                "net_names": ["top/net_a", "top/net_b"],
                "pin_names": [],
                "options": ["-nets", "-delay"],
                "route_clean_validation": "immediate_report_route_status",
            },
        },
    )


def _failed_reroute_provenance() -> RecipeProvenance:
    action_id = "reroute.hot_branch"
    return RecipeProvenance(
        candidate_id="0003_reroute-hot-branch",
        iteration=3,
        action_id=action_id,
        preset_ref=action_id,
        action_params={
            "max_branches": 2,
            "damage_mode": "branch_subtree",
            "repair_mode": "auto",
            "timeout_sec": 240,
        },
        scratch_checkpoint_path=Path("scratch_3.dcp"),
        mutation_status=RecipeMutationStatus.FAILED,
        recipe_name="selective_reroute",
        recipe_version="p5-seam4",
        scope_kind=RecipeScopeKind.SELECTIVE_REROUTE,
        scope_data={
            "recipe": "selective_reroute",
            "recipe_version": "p5-seam4",
            "action_id": action_id,
            "preset_ref": action_id,
            "damage_mode": "branch_subtree",
            "repair_mode": "auto",
            "timeout_sec": 240,
            "max_branches": 2,
            "max_subpaths": None,
            "source_path_indexes": [],
            "branch_indexes": {},
            "selected_branch_evidence": [],
            "route_signatures": [],
            "timing_evidence_net_names": [],
            "timing_evidence_sink_pins": [],
            "source_checkpoint_identity": None,
            "reason_tags": ["empty_reroute_scope"],
            "rw_localization": None,
            "later_phase_candidate": None,
        },
        failure_reason_code="empty_reroute_scope",
    )


if __name__ == "__main__":
    unittest.main()
