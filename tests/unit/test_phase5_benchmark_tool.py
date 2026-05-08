from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

from fpl26_agent.config import repo_root


class Phase5BenchmarkToolTests(unittest.TestCase):
    def test_all_promoted_run_does_not_require_regression_log(self) -> None:
        tool = _load_tool_module()
        candidate = _candidate(tool, promoted=True)

        classification = tool.classify_phase5_safety(
            scenario=tool.ActionId.PHYSOPT_EXPLORE.value,
            result=SimpleNamespace(promoted_count=1, stop_reason="iteration_bound"),
            input_before_sha256="input",
            input_after_sha256="input",
            final_official_sha256="promoted",
            candidate_records=[candidate],
            provenance_records=[_provenance(tool)],
            equivalence_records=[_equivalence(tool)],
            artifacts=_artifacts(
                candidate_count=1,
                regression_log_exists=False,
            ),
            event_counts=_event_counts(rw_reload_count=2),
        )

        self.assertEqual(classification.status, "succeeded")
        self.assertNotIn("missing_regression_log", classification.failures)

    def test_rejected_run_still_requires_regression_log(self) -> None:
        tool = _load_tool_module()
        candidate = _candidate(tool, promoted=False, rejection_reason="no_contest_fmax_gain")

        classification = tool.classify_phase5_safety(
            scenario=tool.ActionId.PHYSOPT_EXPLORE.value,
            result=SimpleNamespace(promoted_count=0, stop_reason="iteration_bound"),
            input_before_sha256="same",
            input_after_sha256="same",
            final_official_sha256="same",
            candidate_records=[candidate],
            provenance_records=[_provenance(tool)],
            equivalence_records=[_equivalence(tool)],
            artifacts=_artifacts(
                candidate_count=1,
                regression_log_exists=False,
            ),
            event_counts=_event_counts(rw_reload_count=1),
        )

        self.assertEqual(classification.status, "failed")
        self.assertIn("missing_regression_log", classification.failures)

    def test_promotion_failed_vivado_only_cleanup_reload_is_expected(self) -> None:
        tool = _load_tool_module()
        candidate = _candidate(tool, promoted=False, rejection_reason="promotion_failed")

        classification = tool.classify_phase5_safety(
            scenario=tool.ActionId.PHYSOPT_EXPLORE.value,
            result=SimpleNamespace(promoted_count=0, stop_reason="iteration_bound"),
            input_before_sha256="same",
            input_after_sha256="same",
            final_official_sha256="same",
            candidate_records=[candidate],
            provenance_records=[_provenance(tool)],
            equivalence_records=[_equivalence(tool)],
            artifacts=_artifacts(
                candidate_count=1,
                regression_log_exists=True,
            ),
            event_counts=_event_counts(rw_reload_count=2),
        )

        self.assertEqual(classification.status, "succeeded")
        self.assertNotIn("unexpected_rw_reload_count:2 > 1", classification.failures)

    def test_resource_plan_record_includes_vivado_actual_threads(self) -> None:
        tool = _load_tool_module()
        plan = tool.ResourcePlan(
            logical_cores_source="auto",
            visible_logical_cores=6,
            reserve_cores=0,
            usable_logical_cores=6,
            vivado_max_threads_requested="auto",
            vivado_max_threads_effective=6,
        )

        record = tool.resource_plan_record(
            plan,
            SimpleNamespace(thread_budget=SimpleNamespace(requested=6, actual=6)),
        )

        self.assertEqual(record["visible_logical_cores"], 6)
        self.assertEqual(record["vivado_max_threads_requested"], "auto")
        self.assertEqual(record["vivado_max_threads_effective"], 6)
        self.assertEqual(record["vivado_max_threads_actual"], 6)


def _candidate(tool, *, promoted: bool, rejection_reason: str | None = None) -> dict[str, object]:
    return {
        "candidate_id": "0001_physopt-explore",
        "action_id": tool.ActionId.PHYSOPT_EXPLORE.value,
        "outcome": (
            tool.CandidateOutcome.PROMOTED.value
            if promoted
            else tool.CandidateOutcome.REJECTED.value
        ),
        "promoted": promoted,
        "rejection_reason": rejection_reason,
        "equivalence_mode": tool.EquivalenceMode.RECIPE_CERTIFICATE.value,
        "equivalence_ok": True,
        "delta_fmax_mhz": 1.0 if promoted else 0.0,
        "fast_gate": {"ok": True},
    }


def _provenance(tool) -> dict[str, object]:
    return {
        "candidate_id": "0001_physopt-explore",
        "action_id": tool.ActionId.PHYSOPT_EXPLORE.value,
        "mutation_status": "MUTATED_SCRATCH",
        "equivalence_mode": tool.EquivalenceMode.RECIPE_CERTIFICATE.value,
    }


def _equivalence(tool) -> dict[str, object]:
    return {
        "candidate_id": "0001_physopt-explore",
        "mode": tool.EquivalenceMode.RECIPE_CERTIFICATE.value,
    }


def _artifacts(*, candidate_count: int, regression_log_exists: bool) -> dict[str, object]:
    return {
        "candidate_artifact_paths": [Path(f"candidate_{index}.json") for index in range(candidate_count)],
        "recipe_provenance_artifact_paths": [Path("recipe_provenance.json")],
        "equivalence_artifact_paths": [Path("equivalence.json")],
        "regression_log_path": Path("regressions.jsonl"),
        "regression_log_exists": regression_log_exists,
        "surviving_scratch_paths": [],
        "lifecycle_working_best_paths": [],
    }


def _event_counts(*, rw_reload_count: int) -> dict[str, object]:
    return {
        "candidate_scratch_open_paths": [],
        "rw_reload_count": rw_reload_count,
        "rw_selective_reroute_call_count": 0,
        "vivado_open_checkpoint_count": 1,
        "vivado_route_repair_call_count": 0,
    }


def _load_tool_module():
    path = repo_root() / "tools" / "phase5" / "run_recipe_portfolio_benchmark.py"
    spec = importlib.util.spec_from_file_location("phase5_benchmark_tool_for_tests", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load benchmark tool module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    unittest.main()
