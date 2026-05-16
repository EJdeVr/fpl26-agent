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


def _artifacts() -> dict[str, object]:
    return {
        "candidate_artifact_paths": [],
        "recipe_provenance_artifact_paths": [],
        "movement_proof_artifact_paths": [],
        "equivalence_artifact_paths": [],
        "regression_log_path": Path("regressions.jsonl"),
        "regression_log_exists": False,
        "surviving_scratch_paths": [],
        "lifecycle_working_best_paths": [],
        "preserved_candidate_paths": [],
    }


def _event_counts() -> dict[str, object]:
    return {
        "candidate_scratch_open_paths": [],
        "rw_detour_move_apply_calls": [],
        "rw_detour_move_plan_calls": [],
        "rw_detour_move_apply_call_count": 0,
        "rw_detour_move_plan_call_count": 0,
        "rw_reload_count": 1,
        "vivado_open_checkpoint_count": 1,
        "vivado_route_repair_call_count": 0,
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
