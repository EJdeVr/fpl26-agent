from __future__ import annotations

import json
import shutil
import unittest
from pathlib import Path

from fpl26_agent.history.candidate_store import (
    CandidateStore,
    equivalence_artifact_dir,
    run_artifact_dir,
)
from fpl26_agent.history.regression_log import RegressionLog
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.recipes.base import (
    RecipeMutationStatus,
    RecipeProvenance,
    RecipeScopeKind,
)
from fpl26_agent.types import (
    CandidateOutcome,
    CandidateResult,
    EquivalenceMode,
    EquivalenceOutcome,
    EquivalenceReasonCode,
    EquivalenceResult,
)
from tests.p6_replication_fixtures import replication_certificate, write_checkpoint_pair


class HistoryArtifactTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path("tests/unit/_tmp_p4_history")
        shutil.rmtree(self.root, ignore_errors=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_artifact_directories_follow_p4_convention(self) -> None:
        self.assertEqual(
            run_artifact_dir(self.root, benchmark_id="bench", run_id="run-001"),
            self.root / "runs" / "bench" / "run-001",
        )
        self.assertEqual(
            equivalence_artifact_dir(self.root, benchmark_id="bench", run_id="run-001"),
            self.root / "equivalence" / "bench" / "run-001",
        )

    def test_candidate_store_writes_append_only_json_records(self) -> None:
        store = CandidateStore(self.root, benchmark_id="bench", run_id="run-001")
        result = _candidate_result()

        first = store.write_candidate(result)
        second = store.write_candidate(result)

        self.assertNotEqual(first, second)
        self.assertTrue(first.exists())
        self.assertTrue(second.exists())
        self.assertEqual(json.loads(first.read_text(encoding="utf-8"))["candidate_id"], "candidate-0001")

    def test_candidate_store_writes_equivalence_under_equivalence_root(self) -> None:
        store = CandidateStore(self.root, benchmark_id="bench", run_id="run-001")

        path = store.write_equivalence_result(
            EquivalenceResult(
                candidate_id="candidate-0001",
                iteration=1,
                action_id="p4.validation_noop",
                required=True,
                mode=EquivalenceMode.EXACT_LOGICAL_HASH,
                ok=True,
                outcome=EquivalenceOutcome.PASS,
                artifact_path=None,
                failure_reason_code=EquivalenceReasonCode.LOGICAL_HASH_MATCH,
                before_logical_fingerprint="logical:aaa",
                after_logical_fingerprint="logical:aaa",
            )
        )

        self.assertEqual(
            path.parent,
            self.root / "equivalence" / "bench" / "run-001",
        )

    def test_candidate_store_writes_recipe_provenance_under_run_root(self) -> None:
        store = CandidateStore(self.root, benchmark_id="bench", run_id="run-001")

        path = store.write_recipe_provenance(_recipe_provenance())

        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(path.parent, self.root / "runs" / "bench" / "run-001")
        self.assertEqual(data["candidate_id"], "candidate-0001")
        self.assertEqual(data["scope_kind"], "physopt_design")

    def test_candidate_store_writes_replication_certificate_under_run_root(self) -> None:
        before, after = write_checkpoint_pair(self.root)
        store = CandidateStore(self.root, benchmark_id="bench", run_id="run-001")

        path = store.write_replication_certificate(
            replication_certificate(before, after)
        )

        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(path.parent, self.root / "runs" / "bench" / "run-001")
        self.assertEqual(data["certificate_kind"], "clustered_replication_v1")
        self.assertEqual(data["candidate_id"], "0001_replicate-clustered-small")

    def test_regression_log_appends_compact_jsonl_records(self) -> None:
        log = RegressionLog(self.root, benchmark_id="bench", run_id="run-001")

        path = log.append_candidate(_candidate_result())

        records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["candidate_id"], "candidate-0001")
        self.assertEqual(records[0]["rejection_reason"], "no_contest_fmax_gain")
        self.assertTrue(records[0]["rollback_performed"])

    def test_artifact_ids_reject_path_separators(self) -> None:
        with self.assertRaises(ValueError):
            CandidateStore(self.root, benchmark_id="../bench", run_id="run-001")


def _candidate_result() -> CandidateResult:
    contest = ContestClockMetrics(
        clock_name="clk_fpl26contest",
        period_ns=4.0,
        wns_ns=-0.25,
        fmax_mhz=235.294118,
        path_group="clk_fpl26contest",
    )
    return CandidateResult(
        candidate_id="candidate-0001",
        iteration=1,
        action_id="p4.validation_noop",
        action_params={},
        checkpoint_path=Path("scratch_1.dcp"),
        scratch_dcp=Path("scratch_1.dcp"),
        official_output=Path("official_output.dcp"),
        contest_before=contest,
        contest_after=contest,
        delta_fmax_mhz=0.0,
        delta_wns_ns=0.0,
        fast_gate=FastGateResult(
            route_ok=True,
            hold_pulse=HoldPulseResult(
                hold_ok=True,
                pulse_width_ok=True,
                hold_wns_ns=0.01,
                pulse_width_violations=0,
            ),
            raw_line="fixture",
        ),
        outcome=CandidateOutcome.REJECTED,
        promoted=False,
        rejection_reason="no_contest_fmax_gain",
        rollback_source="official_output.dcp",
        equivalence_required=True,
        equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        equivalence_ok=True,
        equivalence_outcome=EquivalenceOutcome.PASS,
        equivalence_artifact_path=Path("artifacts/equivalence/bench/run-001/candidate-0001.json"),
    )


def _recipe_provenance() -> RecipeProvenance:
    return RecipeProvenance(
        candidate_id="candidate-0001",
        iteration=1,
        action_id="physopt.runtime",
        preset_ref="physopt.runtime",
        action_params={
            "physopt_mode": "scoped_routing_opt",
            "path_group": "clk_fpl26contest",
            "timeout_sec": 180,
        },
        scratch_checkpoint_path=Path("scratch_1.dcp"),
        mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
        recipe_name="physopt_portfolio",
        recipe_version="p5-seam2",
        scope_kind=RecipeScopeKind.PHYSOPT_DESIGN,
        scope_data={
            "preset_ref": "physopt.runtime",
            "physopt_mode": "scoped_routing_opt",
            "path_group": "clk_fpl26contest",
            "options": ["-routing_opt", "-path_groups", "clk_fpl26contest"],
            "timeout_sec": 180,
            "source_checkpoint_identity": {
                "path": "best.dcp",
                "byte_count": 10,
                "sha256": "a" * 64,
            },
        },
    )


if __name__ == "__main__":
    unittest.main()
