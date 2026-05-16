from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

from fpl26_agent.config import repo_root
from fpl26_agent.controller import NO_EXECUTABLE_ACTION


class Phase7BenchmarkToolTests(unittest.TestCase):
    def test_zero_candidate_run_flags_official_mutation_without_promotion(self) -> None:
        tool = _load_tool_module()

        classification = tool.classify_phase7_safety(
            scenario="policy",
            result=SimpleNamespace(promoted_count=0, stop_reason=NO_EXECUTABLE_ACTION),
            input_before_sha256="before",
            input_after_sha256="before",
            final_official_sha256="after",
            candidate_records=[],
            provenance_records=[],
            movement_proof_records=[],
            equivalence_records=[],
            artifacts=_artifacts(),
            event_counts=_event_counts(),
        )

        self.assertEqual(classification.status, "failed")
        self.assertIn(
            "official_hash_changed_without_promotion",
            classification.failures,
        )

    def test_zero_candidate_no_executable_action_without_mutation_succeeds(self) -> None:
        tool = _load_tool_module()

        classification = tool.classify_phase7_safety(
            scenario="policy",
            result=SimpleNamespace(promoted_count=0, stop_reason=NO_EXECUTABLE_ACTION),
            input_before_sha256="same",
            input_after_sha256="same",
            final_official_sha256="same",
            candidate_records=[],
            provenance_records=[],
            movement_proof_records=[],
            equivalence_records=[],
            artifacts=_artifacts(),
            event_counts=_event_counts(),
        )

        self.assertEqual(classification.status, "succeeded")
        self.assertNotIn(
            "official_hash_changed_without_promotion",
            classification.failures,
        )
        self.assertIn(
            "no_candidate_attempted_no_executable_action",
            classification.warnings,
        )

    def test_planner_rejection_without_fpga_evidence_fails(self) -> None:
        tool = _load_tool_module()

        classification = tool.classify_phase7_safety(
            scenario="policy",
            result=SimpleNamespace(promoted_count=0, stop_reason=NO_EXECUTABLE_ACTION),
            input_before_sha256="same",
            input_after_sha256="same",
            final_official_sha256="same",
            candidate_records=[
                _planner_rejected_candidate("0001_move-detour_guided")
            ],
            provenance_records=[],
            movement_proof_records=[],
            equivalence_records=[],
            artifacts=_artifacts(candidate_artifact_count=1, regression_log_exists=True),
            event_counts=_event_counts(
                plan_calls=[
                    {
                        "action_id": "move.detour_guided",
                        "status": "error",
                        "rejection_reason": "detour_move_planning_no_supported_candidate",
                    }
                ]
            ),
        )

        self.assertEqual(classification.status, "failed")
        self.assertIn(
            "planner_rejection_without_fpga_evidence:0001_move-detour_guided",
            classification.failures,
        )

    def test_planner_rejection_with_rejected_counts_is_evidence_backed(self) -> None:
        tool = _load_tool_module()

        classification = tool.classify_phase7_safety(
            scenario="policy",
            result=SimpleNamespace(promoted_count=0, stop_reason=NO_EXECUTABLE_ACTION),
            input_before_sha256="same",
            input_after_sha256="same",
            final_official_sha256="same",
            candidate_records=[
                _planner_rejected_candidate("0001_move-detour_guided")
            ],
            provenance_records=[],
            movement_proof_records=[],
            equivalence_records=[],
            artifacts=_artifacts(candidate_artifact_count=1, regression_log_exists=True),
            event_counts=_event_counts(
                plan_calls=[
                    {
                        "action_id": "move.detour_guided",
                        "status": "error",
                        "rejection_reason": "detour_move_planning_no_supported_candidate",
                        "rejected_counts_by_reason": {
                            "detour_ratio_below_minimum": 3
                        },
                    }
                ]
            ),
        )

        self.assertEqual(classification.status, "succeeded")
        self.assertNotIn(
            "planner_rejection_without_fpga_evidence:0001_move-detour_guided",
            classification.failures,
        )

    def test_planner_rejection_evidence_text_summarizes_counts(self) -> None:
        tool = _load_tool_module()

        text = tool.planner_rejection_evidence_text(
            {
                "rejected_counts_by_reason": {
                    "unsupported_cell": 2,
                    "detour_ratio_below_minimum": 5,
                    "ignored_zero": 0,
                }
            }
        )

        self.assertEqual(
            text,
            "detour_ratio_below_minimum:5, unsupported_cell:2",
        )


def _artifacts(
    *,
    candidate_artifact_count: int = 0,
    regression_log_exists: bool = False,
) -> dict[str, object]:
    return {
        "candidate_artifact_paths": [
            Path(f"candidate_{index}.json")
            for index in range(candidate_artifact_count)
        ],
        "recipe_provenance_artifact_paths": [],
        "movement_proof_artifact_paths": [],
        "equivalence_artifact_paths": [],
        "regression_log_path": Path("regressions.jsonl"),
        "regression_log_exists": regression_log_exists,
        "surviving_scratch_paths": [],
        "lifecycle_working_best_paths": [],
        "preserved_candidate_paths": [],
    }


def _event_counts(
    *,
    plan_calls: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    plan_calls = [] if plan_calls is None else plan_calls
    return {
        "candidate_scratch_open_paths": [],
        "rw_detour_move_apply_calls": [],
        "rw_detour_move_plan_calls": plan_calls,
        "rw_detour_move_apply_call_count": 0,
        "rw_detour_move_plan_call_count": len(plan_calls),
        "rw_reload_count": 1,
        "vivado_open_checkpoint_count": 1,
        "vivado_route_repair_call_count": 0,
    }


def _planner_rejected_candidate(candidate_id: str) -> dict[str, object]:
    return {
        "action_id": "move.detour_guided",
        "candidate_id": candidate_id,
        "equivalence_mode": "EXACT_LOGICAL_HASH",
        "outcome": "REJECTED",
        "promoted": False,
        "rejection_reason": "detour_move_planning_no_supported_candidate",
    }


def _load_tool_module():
    path = repo_root() / "tools" / "phase7" / "run_recipe_portfolio_benchmark.py"
    spec = importlib.util.spec_from_file_location("phase7_benchmark_tool_for_tests", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load benchmark tool module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    unittest.main()
