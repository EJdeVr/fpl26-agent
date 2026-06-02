from __future__ import annotations

import json
import shutil
import unittest
from pathlib import Path

from fpl26_agent.config import repo_root
from fpl26_agent.history.candidate_store import CandidateStore
from fpl26_agent.history.regression_log import RegressionLog
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import (
    CandidateOutcome,
    EquivalenceMode,
    EquivalenceOutcome,
    EquivalenceReasonCode,
    EquivalenceResult,
)
import fpl26_agent.validation.promotion_gate as promotion_gate_module
from fpl26_agent.validation.checkpoint_manager import (
    CheckpointManager,
    checkpoint_edif_path,
    fingerprint_checkpoint,
)
from fpl26_agent.validation.checkpoint_lifecycle import (
    CandidateOutputSource,
    CheckpointLifecycle,
    CheckpointLifecycleError,
    EngineName,
    EngineRole,
    RecipeEngineContract,
)
from fpl26_agent.validation.fast_gate import ROUTE_NOT_CLEAN
from fpl26_agent.validation.equivalence import (
    OfficialLogicalFingerprintCache,
    build_logical_fingerprint,
)
from fpl26_agent.validation.promotion_gate import (
    EQUIVALENCE_ARTIFACT_MISSING,
    EQUIVALENCE_FAILED,
    PROMOTION_FAILED,
    PromotionPersistenceError,
    RejectionCleanupError,
    SCRATCH_OPEN_FAILED,
    PromotionGateRequest,
    run_promotion_gate,
)


WORK = repo_root() / "tests" / "unit" / "_tmp_promotion_gate"


class PromotionGateTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True)
        self.input_dcp = WORK / "input.dcp"
        self.official = WORK / "official_output.dcp"
        self.scratch_root = WORK / "scratch"
        self.artifact_root = WORK / "artifacts"
        self.input_dcp.write_text("input", encoding="utf-8")
        self.manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )
        self.manager.initialize_official()

    def tearDown(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)

    def test_fast_gate_failure_rejects_and_rolls_back_both_engines(self) -> None:
        scratch = self.manager.create_scratch(1)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(route_ok=False),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
        )
        rw_worker = FakeRwWorker()
        store = CandidateStore(self.artifact_root, benchmark_id="bench", run_id="run-001")
        log = RegressionLog(self.artifact_root, benchmark_id="bench", run_id="run-001")

        result = run_promotion_gate(
            request=self._request(scratch.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=rw_worker,
            candidate_store=store,
            regression_log=log,
        ).candidate_result

        self.assertEqual(result.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(result.rejection_reason, ROUTE_NOT_CLEAN)
        self.assertEqual(result.rollback_source, str(self.official.resolve()))
        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertEqual(rw_worker.reloaded[-1], self.official.resolve())
        self.assertFalse(scratch.path.exists())
        self.assertTrue(_candidate_records(self.artifact_root))
        self.assertTrue((self.artifact_root / "runs" / "bench" / "run-001" / "regressions.jsonl").exists())

    def test_fmax_regression_rejects_before_equivalence_and_rolls_back(self) -> None:
        scratch = self.manager.create_scratch(2)
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.26, fmax=234.741784),
        )

        gate_result = run_promotion_gate(
            request=self._request(scratch.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
        )

        self.assertEqual(gate_result.candidate_result.rejection_reason, "no_contest_fmax_gain")
        self.assertIsNone(gate_result.equivalence_result)
        self.assertEqual(session.logical_edif_exports, [])
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertFalse(scratch.path.exists())

    def test_exact_neutral_candidate_accepts_and_promotes_checkpoint(self) -> None:
        scratch = self.manager.create_scratch(3)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.25, fmax=235.294118),
            logical_content={
                self.official.resolve(): "same_logical_netlist",
                scratch.path.resolve(): "same_logical_netlist",
            },
        )
        rw_worker = FakeRwWorker()

        gate_result = run_promotion_gate(
            request=self._request(scratch.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=rw_worker,
        )
        result = gate_result.candidate_result

        self.assertEqual(result.outcome, CandidateOutcome.ACCEPTED_NEUTRAL)
        self.assertFalse(result.promoted)
        self.assertIsNone(result.rejection_reason)
        self.assertIsNone(result.rollback_source)
        self.assertEqual(result.delta_fmax_mhz, 0.0)
        self.assertEqual(result.equivalence_outcome, EquivalenceOutcome.PASS)
        self.assertEqual(self.official.read_text(encoding="utf-8"), "candidate")
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertEqual(rw_worker.reloaded[-1], self.official.resolve())
        self.assertFalse(scratch.path.exists())

    def test_fmax_regression_uses_replication_certificate_physical_diagnosis(self) -> None:
        scratch = self.manager.create_scratch(22)
        certificate = WORK / "ff_replication_certificate.json"
        certificate.write_text(
            json.dumps(
                {
                    "replication_type": "ff_driver_fanout_replication_v1",
                    "worker_evidence": {
                        "proof_stages": {
                            "pre_apply_admission": {
                                "ff_source_classification": "state_or_fsm_driver",
                                "data_boundary_classification": "ordinary_routed_inter_site_net",
                            }
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.26, fmax=234.741784),
        )

        gate_result = run_promotion_gate(
            request=self._request(scratch.path, certificate_path=certificate),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
        )

        self.assertEqual(
            gate_result.candidate_result.rejection_reason,
            "wrong_source_class_after_apply",
        )
        self.assertIsNone(gate_result.equivalence_result)

    def test_fmax_regression_diagnoses_large_fanout_boundary_cost(self) -> None:
        scratch = self.manager.create_scratch(32)
        certificate = WORK / "ff_replication_large_fanout_certificate.json"
        certificate.write_text(
            json.dumps(
                {
                    "replication_type": "ff_driver_fanout_replication_v1",
                    "worker_evidence": {
                        "proof_stages": {
                            "pre_apply_admission": {
                                "ff_source_classification": "data_ff_driver",
                                "data_boundary_classification": "ordinary_routed_inter_site_net",
                                "large_fanout_mode": "bounded_full_partition_proof",
                                "large_fanout_full_sink_count": 174,
                                "large_fanout_moved_sink_count": 4,
                                "predicted_route_span_reduction": 0.001999,
                                "full_topology_score": 0.053136,
                                "data_boundary_route_cost": 1.0,
                                "control_boundary_route_cost": 1.0,
                            }
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.30, fmax=232.558140),
        )

        gate_result = run_promotion_gate(
            request=self._request(scratch.path, certificate_path=certificate),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
        )

        self.assertEqual(
            gate_result.candidate_result.rejection_reason,
            "large_fanout_boundary_cost_dominates_q_savings",
        )
        self.assertIsNone(gate_result.equivalence_result)

    def test_fmax_regression_diagnoses_large_fanout_noncritical_split(self) -> None:
        scratch = self.manager.create_scratch(33)
        certificate = WORK / "ff_replication_large_fanout_noncritical_certificate.json"
        certificate.write_text(
            json.dumps(
                {
                    "replication_type": "ff_driver_fanout_replication_v1",
                    "worker_evidence": {
                        "proof_stages": {
                            "pre_apply_admission": {
                                "ff_source_classification": "data_ff_driver",
                                "data_boundary_classification": "ordinary_routed_inter_site_net",
                                "large_fanout_mode": "bounded_full_partition_proof",
                                "large_fanout_full_sink_count": 174,
                                "large_fanout_moved_sink_count": 18,
                                "critical_sink_moved_to_replica": False,
                                "critical_sink_driver_distance_reduction": 0.0,
                                "full_topology_score": 0.17,
                                "data_boundary_route_cost": 1.0,
                                "control_boundary_route_cost": 0.99,
                            }
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.26, fmax=234.741784),
        )

        gate_result = run_promotion_gate(
            request=self._request(scratch.path, certificate_path=certificate),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
        )

        self.assertEqual(
            gate_result.candidate_result.rejection_reason,
            "critical_sink_not_moved_for_large_fanout",
        )
        self.assertIsNone(gate_result.equivalence_result)

    def test_fmax_regression_uses_lut_replication_certificate_physical_diagnosis(self) -> None:
        scratch = self.manager.create_scratch(34)
        certificate = WORK / "lut_replication_certificate.json"
        certificate.write_text(
            json.dumps(
                {
                    "replication_type": "lut_cell_replication_v1",
                    "worker_evidence": {
                        "proof_stages": {
                            "pre_apply_admission": {
                                "critical_sink_moved_to_replica": True,
                                "critical_sink_driver_distance_reduction": 0.25,
                                "threshold_lut_min_critical_sink_distance_reduction": 0.000001,
                                "total_lut_input_boundary_cost": 1.0,
                                "lut_output_benefit": 0.40,
                                "output_route_span_reduction": 0.0,
                                "threshold_lut_boundary_cost_dominance_multiplier": 1.0,
                                "threshold_lut_min_route_reduction_when_boundary_dominates": 0.02,
                            },
                            "physical_repair": {
                                "vivado_repair_scope": {
                                    "net_names": ["source_net", "replica_net"],
                                },
                            },
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.30, fmax=232.558140),
        )

        gate_result = run_promotion_gate(
            request=self._request(scratch.path, certificate_path=certificate),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
        )

        self.assertEqual(
            gate_result.candidate_result.rejection_reason,
            "input_boundary_cost_dominates_output_savings",
        )
        self.assertIsNone(gate_result.equivalence_result)

    def test_fmax_regression_uses_short_cone_replication_certificate_diagnosis(self) -> None:
        scratch = self.manager.create_scratch(35)
        certificate = WORK / "short_cone_replication_certificate.json"
        certificate.write_text(
            json.dumps(
                {
                    "replication_type": "short_cone_replication_v1",
                    "worker_evidence": {
                        "proof_stages": {
                            "pre_apply_admission": {
                                "short_cone_source_classification": "data_short_cone_driver",
                                "short_cone_boundary_cost_unfavorable": True,
                                "short_cone_candidate_score": 0.031,
                                "short_cone_timing_estimate": {
                                    "not_signoff_truth": True,
                                    "model_scope": "comparative_pre_vivado_ranking_only",
                                },
                                "short_cone_boundary_evidence": {
                                    "short_cone_boundary_input_count": 2,
                                },
                                "pre_timing_geometry_status": "closer_by_geometry",
                            },
                            "post_apply_topology": {
                                "status": "proven",
                                "short_cone_actual_topology": {
                                    "status": "proven",
                                },
                            },
                            "physical_repair": {
                                "vivado_repair_scope": {
                                    "net_names": ["source_net", "cone_copy_0_root"],
                                },
                            },
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.30, fmax=232.558140),
        )

        gate_result = run_promotion_gate(
            request=self._request(scratch.path, certificate_path=certificate),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
        )

        self.assertEqual(
            gate_result.candidate_result.rejection_reason,
            "short_cone_boundary_cost_unfavorable",
        )
        self.assertIsNone(gate_result.equivalence_result)

    def test_fmax_regression_uses_equivalent_driver_certificate_diagnosis(self) -> None:
        scratch = self.manager.create_scratch(36)
        certificate = WORK / "equivalent_driver_rewire_certificate.json"
        certificate.write_text(
            json.dumps(
                {
                    "replication_type": "equivalent_driver_rewire_v1",
                    "worker_evidence": {
                        "proof_stages": {
                            "pre_apply_admission": {
                                "replication_type": "equivalent_driver_rewire_v1",
                            }
                        }
                    },
                    "variant_proof": {
                        "equivalent_driver_rewire": {
                            "structural_equivalence_proof": {
                                "method": "same_lut_init_and_inputs_v1",
                                "digest": "equivalent-driver-structural-sha256:abc",
                            },
                            "no_state_divergence_proof": {
                                "stateful_elements_proven_absent": True,
                            },
                            "actual_sink_reassignment": {
                                "top/source/O": ["top/original/A"],
                                "top/alt/O": ["top/moved/B"],
                            },
                            "alternative_net_before_after": {
                                "preserved_existing_sinks": True,
                            },
                            "topology_score_components": {
                                "critical_sink_moved_to_alternative": True,
                                "source_fanout_reduction": 0.05,
                                "source_route_span_reduction": 0.0,
                                "alternative_net_fanout_growth_penalty": 0.50,
                            },
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.30, fmax=232.558140),
        )

        gate_result = run_promotion_gate(
            request=self._request(scratch.path, certificate_path=certificate),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
        )

        self.assertEqual(
            gate_result.candidate_result.rejection_reason,
            "equivalent_driver_alternative_fanout_growth_dominates_source_relief",
        )
        self.assertIsNone(gate_result.equivalence_result)

    def test_logical_hash_mismatch_blocks_promotion_even_with_gain(self) -> None:
        scratch = self.manager.create_scratch(3)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "logical_before",
                scratch.path.resolve(): "logical_after",
            },
        )

        gate_result = run_promotion_gate(
            request=self._request(scratch.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
        )
        result = gate_result.candidate_result

        self.assertEqual(result.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(result.rejection_reason, EQUIVALENCE_FAILED)
        self.assertFalse(gate_result.equivalence_result.ok)
        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertFalse(scratch.path.exists())

    def test_passing_candidate_promotes_through_checkpoint_manager(self) -> None:
        scratch = self.manager.create_scratch(4)
        scratch.path.write_text("candidate", encoding="utf-8")
        checkpoint_edif_path(scratch.path).write_text("candidate-edif", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "same_logical_netlist",
                scratch.path.resolve(): "same_logical_netlist",
            },
        )
        rw_worker = FakeRwWorker()

        gate_result = run_promotion_gate(
            request=self._request(scratch.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=rw_worker,
        )
        result = gate_result.candidate_result

        self.assertEqual(result.outcome, CandidateOutcome.PROMOTED)
        self.assertTrue(result.promoted)
        self.assertIsNone(result.rejection_reason)
        self.assertGreater(result.delta_fmax_mhz, 0.0)
        self.assertEqual(self.official.read_text(encoding="utf-8"), "candidate")
        self.assertEqual(checkpoint_edif_path(self.official).read_text(encoding="utf-8"), "candidate-edif")
        self.assertFalse(scratch.path.exists())
        self.assertFalse(checkpoint_edif_path(scratch.path).exists())
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertEqual(rw_worker.reloaded[-1], self.official.resolve())

    def test_promoted_path_candidate_persistence_failure_raises_after_promotion(self) -> None:
        scratch = self.manager.create_scratch(31)
        scratch.path.write_text("candidate", encoding="utf-8")
        checkpoint_edif_path(scratch.path).write_text("candidate-edif", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "same_logical_netlist",
                scratch.path.resolve(): "same_logical_netlist",
            },
        )

        with self.assertRaisesRegex(
            PromotionPersistenceError,
            "promoted but artifact persistence failed",
        ):
            run_promotion_gate(
                request=self._request(scratch.path),
                vivado_session=session,
                checkpoint_manager=self.manager,
                rw_worker=FakeRwWorker(),
                candidate_store=FailingCandidateStore(),
            )

        self.assertEqual(self.official.read_text(encoding="utf-8"), "candidate")
        self.assertEqual(checkpoint_edif_path(self.official).read_text(encoding="utf-8"), "candidate-edif")
        self.assertFalse(scratch.path.exists())
        self.assertFalse(checkpoint_edif_path(scratch.path).exists())
        self.assertEqual(_candidate_records(self.artifact_root), [])

    def test_loaded_vivado_candidate_skips_scratch_open_and_promotes_without_vivado_reload(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "same_logical_netlist",
            },
            current_logical_content="same_logical_netlist",
        )
        rw_worker = FakeRwWorker()
        lifecycle.load_initial_working_best(
            vivado_session=session,
            rw_worker=rw_worker,
        )
        cache = OfficialLogicalFingerprintCache()
        cache.store(
            identity=fingerprint_checkpoint(self.official),
            fingerprint=build_logical_fingerprint(
                vivado_session=session,
                checkpoint_path=self.official,
                artifact_dir=self.artifact_root / "equivalence" / "bench" / "run-001",
                label="generation_0000_current_best_before",
            ),
        )
        candidate_id = "candidate-loaded-physopt"
        lifecycle.mark_vivado_dirty(candidate_id=candidate_id, reason="physopt")
        scratch = self.manager.scratch_path(24).resolve()
        scratch.parent.mkdir(parents=True, exist_ok=True)
        scratch.write_text("candidate", encoding="utf-8")
        checkpoint_edif_path(scratch).write_text("candidate-edif", encoding="utf-8")
        lifecycle.record_saved_candidate(
            candidate_id=candidate_id,
            candidate_path=scratch,
            source_engine=EngineName.VIVADO,
            output_source=CandidateOutputSource.VIVADO_CURRENT,
        )

        gate_result = run_promotion_gate(
            request=self._request(scratch, candidate_id=candidate_id),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=rw_worker,
            official_fingerprint_cache=cache,
            checkpoint_lifecycle=lifecycle,
        )
        result = gate_result.candidate_result

        self.assertEqual(result.outcome, CandidateOutcome.PROMOTED)
        self.assertEqual(self.official.read_text(encoding="utf-8"), "candidate")
        self.assertEqual(checkpoint_edif_path(self.official).read_text(encoding="utf-8"), "candidate-edif")
        self.assertFalse(scratch.exists())
        self.assertFalse(checkpoint_edif_path(scratch).exists())
        self.assertEqual(session.opened, [lifecycle.working_best_path(0)])
        self.assertEqual(
            rw_worker.reloaded,
            [lifecycle.working_best_path(0), self.official.resolve()],
        )
        self.assertEqual([call[0] for call in session.logical_edif_exports], [self.official.resolve()])
        self.assertEqual(len(session.current_logical_edif_exports), 1)

    def test_loaded_neutral_candidate_accepts_and_reconciles_like_promotion(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.25, fmax=235.294118),
            logical_content={
                self.official.resolve(): "same_logical_netlist",
            },
            current_logical_content="same_logical_netlist",
        )
        rw_worker = FakeRwWorker()
        lifecycle.load_initial_working_best(
            vivado_session=session,
            rw_worker=rw_worker,
        )
        cache = OfficialLogicalFingerprintCache()
        cache.store(
            identity=fingerprint_checkpoint(self.official),
            fingerprint=build_logical_fingerprint(
                vivado_session=session,
                checkpoint_path=self.official,
                artifact_dir=self.artifact_root / "equivalence" / "bench" / "run-001",
                label="generation_0000_current_best_before",
            ),
        )
        candidate_id = "candidate-loaded-neutral"
        lifecycle.mark_vivado_dirty(candidate_id=candidate_id, reason="physopt")
        scratch = self.manager.scratch_path(25).resolve()
        scratch.parent.mkdir(parents=True, exist_ok=True)
        scratch.write_text("candidate-neutral", encoding="utf-8")
        lifecycle.record_saved_candidate(
            candidate_id=candidate_id,
            candidate_path=scratch,
            source_engine=EngineName.VIVADO,
            output_source=CandidateOutputSource.VIVADO_CURRENT,
        )

        gate_result = run_promotion_gate(
            request=self._request(scratch, candidate_id=candidate_id),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=rw_worker,
            official_fingerprint_cache=cache,
            checkpoint_lifecycle=lifecycle,
        )
        result = gate_result.candidate_result

        self.assertEqual(result.outcome, CandidateOutcome.ACCEPTED_NEUTRAL)
        self.assertFalse(result.promoted)
        self.assertIsNone(result.rejection_reason)
        self.assertIsNone(result.rollback_source)
        self.assertEqual(self.official.read_text(encoding="utf-8"), "candidate-neutral")
        self.assertEqual(lifecycle.generation_id, 1)
        self.assertTrue(lifecycle.current_vivado_clean_best_valid())
        self.assertEqual(lifecycle.feature_checkpoint_identity().path, self.official.resolve())
        self.assertEqual(session.opened, [lifecycle.working_best_path(0)])
        self.assertEqual(
            rw_worker.reloaded,
            [lifecycle.working_best_path(0), self.official.resolve()],
        )

    def test_loaded_candidate_persistence_failure_preserves_promoted_lifecycle_state(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "same_logical_netlist",
            },
            current_logical_content="same_logical_netlist",
        )
        rw_worker = FakeRwWorker()
        lifecycle.load_initial_working_best(
            vivado_session=session,
            rw_worker=rw_worker,
        )
        cache = OfficialLogicalFingerprintCache()
        cache.store(
            identity=fingerprint_checkpoint(self.official),
            fingerprint=build_logical_fingerprint(
                vivado_session=session,
                checkpoint_path=self.official,
                artifact_dir=self.artifact_root / "equivalence" / "bench" / "run-001",
                label="generation_0000_current_best_before",
            ),
        )
        candidate_id = "candidate-loaded-persist-fails"
        lifecycle.mark_vivado_dirty(candidate_id=candidate_id, reason="physopt")
        scratch = self.manager.scratch_path(32).resolve()
        scratch.parent.mkdir(parents=True, exist_ok=True)
        scratch.write_text("candidate", encoding="utf-8")
        checkpoint_edif_path(scratch).write_text("candidate-edif", encoding="utf-8")
        lifecycle.record_saved_candidate(
            candidate_id=candidate_id,
            candidate_path=scratch,
            source_engine=EngineName.VIVADO,
            output_source=CandidateOutputSource.VIVADO_CURRENT,
        )

        with self.assertRaisesRegex(
            PromotionPersistenceError,
            "promoted but artifact persistence failed",
        ):
            run_promotion_gate(
                request=self._request(scratch, candidate_id=candidate_id),
                vivado_session=session,
                checkpoint_manager=self.manager,
                rw_worker=rw_worker,
                official_fingerprint_cache=cache,
                checkpoint_lifecycle=lifecycle,
                candidate_store=FailingCandidateStore(),
            )

        self.assertEqual(self.official.read_text(encoding="utf-8"), "candidate")
        self.assertEqual(checkpoint_edif_path(self.official).read_text(encoding="utf-8"), "candidate-edif")
        self.assertFalse(scratch.exists())
        self.assertFalse(checkpoint_edif_path(scratch).exists())
        self.assertEqual(lifecycle.generation_id, 1)
        self.assertTrue(lifecycle.current_vivado_clean_best_valid())
        self.assertEqual(lifecycle.feature_checkpoint_identity().path, self.official.resolve())
        self.assertEqual(_candidate_records(self.artifact_root), [])

    def test_loaded_vivado_candidate_without_before_cache_rejects_fail_closed(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = CurrentClobberingPromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "same_logical_netlist",
            },
            current_logical_content="different_candidate_logical_netlist",
        )
        rw_worker = FakeRwWorker()
        lifecycle.load_initial_working_best(
            vivado_session=session,
            rw_worker=rw_worker,
        )
        candidate_id = "candidate-loaded-no-cache"
        lifecycle.mark_vivado_dirty(candidate_id=candidate_id, reason="physopt")
        scratch = self.manager.scratch_path(25).resolve()
        scratch.parent.mkdir(parents=True, exist_ok=True)
        scratch.write_text("candidate", encoding="utf-8")
        lifecycle.record_saved_candidate(
            candidate_id=candidate_id,
            candidate_path=scratch,
            source_engine=EngineName.VIVADO,
            output_source=CandidateOutputSource.VIVADO_CURRENT,
        )

        gate_result = run_promotion_gate(
            request=self._request(scratch, candidate_id=candidate_id),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=rw_worker,
            checkpoint_lifecycle=lifecycle,
        )
        result = gate_result.candidate_result

        self.assertEqual(result.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(result.rejection_reason, EQUIVALENCE_FAILED)
        self.assertFalse(gate_result.equivalence_result.ok)
        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertFalse(scratch.exists())
        self.assertEqual(session.logical_edif_exports, [])
        self.assertEqual(session.current_logical_edif_exports, [])
        self.assertEqual(session.opened, [lifecycle.working_best_path(0), lifecycle.working_best_path(0)])
        self.assertEqual(rw_worker.reloaded, [lifecycle.working_best_path(0)])

    def test_loaded_candidate_promotion_rw_restore_failure_raises_without_result(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "same_logical_netlist",
            },
            current_logical_content="same_logical_netlist",
        )
        rw_worker = FailAfterFirstReloadRwWorker()
        lifecycle.load_initial_working_best(
            vivado_session=session,
            rw_worker=rw_worker,
        )
        cache = OfficialLogicalFingerprintCache()
        cache.store(
            identity=fingerprint_checkpoint(self.official),
            fingerprint=build_logical_fingerprint(
                vivado_session=session,
                checkpoint_path=self.official,
                artifact_dir=self.artifact_root / "equivalence" / "bench" / "run-001",
                label="generation_0000_current_best_before",
            ),
        )
        candidate_id = "candidate-loaded-rw-fails"
        lifecycle.mark_vivado_dirty(candidate_id=candidate_id, reason="physopt")
        scratch = self.manager.scratch_path(26).resolve()
        scratch.parent.mkdir(parents=True, exist_ok=True)
        scratch.write_text("candidate", encoding="utf-8")
        lifecycle.record_saved_candidate(
            candidate_id=candidate_id,
            candidate_path=scratch,
            source_engine=EngineName.VIVADO,
            output_source=CandidateOutputSource.VIVADO_CURRENT,
        )

        with self.assertRaisesRegex(RejectionCleanupError, "cleanup failed"):
            run_promotion_gate(
                request=self._request(scratch, candidate_id=candidate_id),
                vivado_session=session,
                checkpoint_manager=self.manager,
                rw_worker=rw_worker,
                candidate_store=CandidateStore(
                    self.artifact_root,
                    benchmark_id="bench",
                    run_id="run-001",
                ),
                official_fingerprint_cache=cache,
                checkpoint_lifecycle=lifecycle,
            )

        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertFalse(scratch.exists())
        self.assertEqual(_candidate_records(self.artifact_root), [])
        self.assertEqual(
            rw_worker.reloaded,
            [
                lifecycle.working_best_path(0),
                self.official.resolve(),
                lifecycle.working_best_path(0),
            ],
        )

    def test_lifecycle_path_fallback_regression_reconciles_clean_best(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.26, fmax=234.741784),
        )
        initial_rw = FakeRwWorker()
        lifecycle.load_initial_working_best(
            vivado_session=session,
            rw_worker=initial_rw,
        )
        scratch = self.manager.create_scratch(27)
        scratch.path.write_text("candidate", encoding="utf-8")
        rw_worker = FakeRwWorker()

        gate_result = run_promotion_gate(
            request=self._request(scratch.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=rw_worker,
            checkpoint_lifecycle=lifecycle,
        )

        self.assertEqual(
            gate_result.candidate_result.rejection_reason,
            "no_contest_fmax_gain",
        )
        self.assertEqual(lifecycle.generation_id, 0)
        self.assertEqual(lifecycle.vivado.role, EngineRole.CLEAN_BEST)
        self.assertEqual(lifecycle.rapidwright.role, EngineRole.CLEAN_BEST)
        self.assertEqual(lifecycle.vivado.checkpoint, fingerprint_checkpoint(self.official))
        self.assertEqual(lifecycle.rapidwright.checkpoint, fingerprint_checkpoint(self.official))
        self.assertTrue(
            lifecycle.snapshot().ready_for_action(
                RecipeEngineContract(reads_vivado_best=True, reads_rapidwright_best=True)
            )
        )
        self.assertEqual(rw_worker.reloaded, [self.official.resolve()])

    def test_lifecycle_path_fallback_promotion_reconciles_new_generation(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "same_logical_netlist",
            },
        )
        initial_rw = FakeRwWorker()
        lifecycle.load_initial_working_best(
            vivado_session=session,
            rw_worker=initial_rw,
        )
        scratch = self.manager.create_scratch(28)
        scratch.path.write_text("candidate", encoding="utf-8")
        session.logical_content[scratch.path.resolve()] = "same_logical_netlist"
        rw_worker = FakeRwWorker()

        gate_result = run_promotion_gate(
            request=self._request(scratch.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=rw_worker,
            checkpoint_lifecycle=lifecycle,
        )

        self.assertEqual(gate_result.candidate_result.outcome, CandidateOutcome.PROMOTED)
        self.assertEqual(lifecycle.generation_id, 1)
        self.assertEqual(lifecycle.vivado.role, EngineRole.CLEAN_BEST)
        self.assertEqual(lifecycle.rapidwright.role, EngineRole.CLEAN_BEST)
        self.assertEqual(lifecycle.vivado.checkpoint, fingerprint_checkpoint(self.official))
        self.assertEqual(lifecycle.rapidwright.checkpoint, fingerprint_checkpoint(self.official))
        self.assertTrue(lifecycle.current_vivado_clean_best_valid())
        self.assertTrue(
            lifecycle.snapshot().ready_for_action(
                RecipeEngineContract(reads_vivado_best=True, reads_rapidwright_best=True)
            )
        )
        self.assertEqual(self.official.read_text(encoding="utf-8"), "candidate")
        self.assertEqual(rw_worker.reloaded, [self.official.resolve()])

    def test_lifecycle_path_fallback_rollback_mismatch_marks_unknown_and_raises(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.26, fmax=234.741784),
        )
        lifecycle.load_initial_working_best(
            vivado_session=session,
            rw_worker=FakeRwWorker(),
        )
        scratch = self.manager.create_scratch(29)

        with self.assertRaisesRegex(RejectionCleanupError, "cleanup failed"):
            run_promotion_gate(
                request=self._request(scratch.path),
                vivado_session=session,
                checkpoint_manager=self.manager,
                rw_worker=MismatchingRwWorker(),
                checkpoint_lifecycle=lifecycle,
            )

        self.assertEqual(lifecycle.vivado.role, EngineRole.UNKNOWN)
        self.assertEqual(lifecycle.rapidwright.role, EngineRole.UNKNOWN)
        self.assertFalse(
            lifecycle.snapshot().ready_for_action(
                RecipeEngineContract(reads_vivado_best=True, reads_rapidwright_best=True)
            )
        )
        self.assertFalse(scratch.path.exists())

    def test_lifecycle_without_valid_candidate_proof_falls_back_to_path_open(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.26, fmax=234.741784),
        )
        lifecycle.load_initial_working_best(
            vivado_session=session,
            rw_worker=FakeRwWorker(),
        )
        candidate_id = "candidate-invalid-proof"
        lifecycle.mark_vivado_dirty(candidate_id=candidate_id, reason="external")
        scratch = self.manager.create_scratch(30)
        scratch.path.write_text("candidate", encoding="utf-8")
        with self.assertRaisesRegex(CheckpointLifecycleError, "current Vivado design"):
            lifecycle.record_saved_candidate(
                candidate_id=candidate_id,
                candidate_path=scratch.path,
                source_engine=EngineName.VIVADO,
                output_source=CandidateOutputSource.EXTERNAL_DCP,
            )

        gate_result = run_promotion_gate(
            request=self._request(scratch.path, candidate_id=candidate_id),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
            checkpoint_lifecycle=lifecycle,
        )

        self.assertEqual(
            gate_result.candidate_result.rejection_reason,
            "no_contest_fmax_gain",
        )
        self.assertEqual(
            session.opened,
            [
                lifecycle.working_best_path(0),
                scratch.path.resolve(),
                self.official.resolve(),
            ],
        )
        self.assertFalse(lifecycle.current_vivado_candidate_valid(candidate_id=candidate_id))
        self.assertFalse(scratch.path.exists())

    def test_official_cache_survives_equivalence_rejection_after_rollback(self) -> None:
        scratch_one = self.manager.create_scratch(15)
        scratch_one.path.write_text("candidate-one", encoding="utf-8")
        scratch_two = self.manager.create_scratch(16)
        scratch_two.path.write_text("candidate-two", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "same_logical_netlist",
                scratch_one.path.resolve(): "different_logical_netlist",
                scratch_two.path.resolve(): "same_logical_netlist",
            },
        )
        cache = OfficialLogicalFingerprintCache()

        first = run_promotion_gate(
            request=self._request(scratch_one.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
            official_fingerprint_cache=cache,
        )
        second = run_promotion_gate(
            request=self._request(scratch_two.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
            official_fingerprint_cache=cache,
        )

        self.assertEqual(first.candidate_result.rejection_reason, EQUIVALENCE_FAILED)
        self.assertEqual(second.candidate_result.outcome, CandidateOutcome.PROMOTED)
        exported = [call[0] for call in session.logical_edif_exports]
        self.assertEqual(exported.count(self.official.resolve()), 1)
        self.assertEqual(exported.count(scratch_one.path.resolve()), 1)
        self.assertEqual(exported.count(scratch_two.path.resolve()), 1)

    def test_official_cache_updates_from_promoted_candidate(self) -> None:
        scratch_one = self.manager.create_scratch(17)
        scratch_one.path.write_text("candidate-one", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "same_logical_netlist",
                scratch_one.path.resolve(): "same_logical_netlist",
            },
        )
        cache = OfficialLogicalFingerprintCache()

        first = run_promotion_gate(
            request=self._request(scratch_one.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
            official_fingerprint_cache=cache,
        )
        scratch_two = self.manager.create_scratch(18)
        scratch_two.path.write_text("candidate-two", encoding="utf-8")
        session.contest_after = _metrics(wns=0.00, fmax=250.0)
        session.logical_content[scratch_two.path.resolve()] = "same_logical_netlist"

        second = run_promotion_gate(
            request=self._request(
                scratch_two.path,
                current_best_metrics=first.candidate_result.contest_after,
            ),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
            official_fingerprint_cache=cache,
        )

        self.assertEqual(first.candidate_result.outcome, CandidateOutcome.PROMOTED)
        self.assertEqual(second.candidate_result.outcome, CandidateOutcome.PROMOTED)
        exported = [call[0] for call in session.logical_edif_exports]
        self.assertEqual(exported.count(self.official.resolve()), 1)
        self.assertEqual(exported.count(scratch_one.path.resolve()), 1)
        self.assertEqual(exported.count(scratch_two.path.resolve()), 1)

    def test_missing_equivalence_artifact_blocks_promotion(self) -> None:
        scratch = self.manager.create_scratch(5)
        original = promotion_gate_module.evaluate_equivalence

        def fake_equivalence(**kwargs):
            return EquivalenceResult(
                candidate_id=kwargs["candidate_id"],
                iteration=kwargs["iteration"],
                action_id=kwargs["action_id"],
                required=True,
                mode=EquivalenceMode.EXACT_LOGICAL_HASH,
                ok=True,
                outcome=EquivalenceOutcome.PASS,
                artifact_path=WORK / "missing.equivalence.json",
                failure_reason_code=EquivalenceReasonCode.LOGICAL_HASH_MATCH,
                before_logical_fingerprint="logical:a",
                after_logical_fingerprint="logical:a",
            )

        promotion_gate_module.evaluate_equivalence = fake_equivalence
        try:
            gate_result = run_promotion_gate(
                request=self._request(scratch.path),
                vivado_session=FakePromotionSession(
                    fast_gate=_fast_gate(),
                    contest_after=_metrics(wns=-0.10, fmax=243.902439),
                ),
                checkpoint_manager=self.manager,
                rw_worker=FakeRwWorker(),
            )
        finally:
            promotion_gate_module.evaluate_equivalence = original

        self.assertEqual(
            gate_result.candidate_result.rejection_reason,
            EQUIVALENCE_ARTIFACT_MISSING,
        )
        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertFalse(scratch.path.exists())

    def test_promotion_reload_failure_restores_official_and_records_rejection_when_cleanup_succeeds(self) -> None:
        scratch = self.manager.create_scratch(6)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "same_logical_netlist",
                scratch.path.resolve(): "same_logical_netlist",
            },
        )
        rw_worker = FailThenRecoverRwWorker(fail_count=1)
        store = CandidateStore(self.artifact_root, benchmark_id="bench", run_id="run-001")

        gate_result = run_promotion_gate(
            request=self._request(scratch.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=rw_worker,
            candidate_store=store,
        )
        result = gate_result.candidate_result

        self.assertEqual(result.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(result.rejection_reason, PROMOTION_FAILED)
        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertTrue(rw_worker.reloaded)
        self.assertTrue(all(path == self.official.resolve() for path in rw_worker.reloaded))
        self.assertFalse(scratch.path.exists())
        records = _candidate_records(self.artifact_root)
        self.assertEqual([record["outcome"] for record in records], ["REJECTED"])

    def test_fast_gate_rejection_surfaces_rw_rollback_reload_failure(self) -> None:
        scratch = self.manager.create_scratch(10)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(route_ok=False),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
        )

        with self.assertRaisesRegex(RejectionCleanupError, "cleanup failed"):
            run_promotion_gate(
                request=self._request(scratch.path),
                vivado_session=session,
                checkpoint_manager=self.manager,
                rw_worker=FailingRwWorker(),
                candidate_store=CandidateStore(
                    self.artifact_root,
                    benchmark_id="bench",
                    run_id="run-001",
                ),
            )

        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertFalse(scratch.path.exists())
        self.assertEqual(_candidate_records(self.artifact_root), [])

    def test_fast_gate_rejection_surfaces_rw_rollback_identity_mismatch(self) -> None:
        scratch = self.manager.create_scratch(11)
        session = FakePromotionSession(
            fast_gate=_fast_gate(route_ok=False),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
        )

        with self.assertRaisesRegex(RejectionCleanupError, "cleanup failed"):
            run_promotion_gate(
                request=self._request(scratch.path),
                vivado_session=session,
                checkpoint_manager=self.manager,
                rw_worker=MismatchingRwWorker(),
            )

        self.assertFalse(scratch.path.exists())

    def test_regression_rejection_surfaces_vivado_rollback_reload_failure(self) -> None:
        scratch = self.manager.create_scratch(12)
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.26, fmax=234.741784),
            fail_open_for={self.official.resolve()},
        )

        with self.assertRaisesRegex(RejectionCleanupError, "cleanup failed"):
            run_promotion_gate(
                request=self._request(scratch.path),
                vivado_session=session,
                checkpoint_manager=self.manager,
                rw_worker=FakeRwWorker(),
            )

        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertFalse(scratch.path.exists())

    def test_equivalence_failure_surfaces_rollback_failure_without_normal_result(self) -> None:
        scratch = self.manager.create_scratch(13)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "logical_before",
                scratch.path.resolve(): "logical_after",
            },
        )

        with self.assertRaisesRegex(RejectionCleanupError, "cleanup failed"):
            run_promotion_gate(
                request=self._request(scratch.path),
                vivado_session=session,
                checkpoint_manager=self.manager,
                rw_worker=FailingRwWorker(),
            )

        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertFalse(scratch.path.exists())

    def test_promotion_restore_or_rollback_reload_failure_is_not_hidden(self) -> None:
        scratch = self.manager.create_scratch(14)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "same_logical_netlist",
                scratch.path.resolve(): "same_logical_netlist",
            },
        )

        with self.assertRaisesRegex(RejectionCleanupError, "cleanup failed"):
            run_promotion_gate(
                request=self._request(scratch.path),
                vivado_session=session,
                checkpoint_manager=self.manager,
                rw_worker=FailingRwWorker(),
            )

        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertFalse(scratch.path.exists())

    def test_scratch_open_failure_rolls_back_and_deletes_scratch(self) -> None:
        scratch = self.manager.create_scratch(7)
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            fail_open_for={scratch.path.resolve()},
        )
        rw_worker = FakeRwWorker()

        result = run_promotion_gate(
            request=self._request(scratch.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=rw_worker,
        ).candidate_result

        self.assertEqual(result.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(result.rejection_reason, SCRATCH_OPEN_FAILED)
        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertEqual(rw_worker.reloaded[-1], self.official.resolve())
        self.assertFalse(scratch.path.exists())

    def test_provided_clean_fast_gate_evidence_still_runs_current_scratch_fast_gate(self) -> None:
        scratch = self.manager.create_scratch(19)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(route_ok=False),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "same_logical_netlist",
                scratch.path.resolve(): "same_logical_netlist",
            },
        )
        rw_worker = FakeRwWorker()

        result = run_promotion_gate(
            request=self._request(
                scratch.path,
                fast_gate_evidence=_fast_gate(),
            ),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=rw_worker,
        ).candidate_result

        self.assertEqual(result.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(result.rejection_reason, "route_not_clean")
        self.assertEqual(session.fast_gate_runs, 1)
        self.assertEqual(session.contest_queries, 0)
        self.assertEqual(session.logical_edif_exports, [])
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertEqual(rw_worker.reloaded[-1], self.official.resolve())
        self.assertFalse(scratch.path.exists())

    def test_provided_failing_fast_gate_evidence_rejects_before_timing_or_equivalence(self) -> None:
        cases = (
            (_fast_gate(route_ok=False), "route_not_clean"),
            (_fast_gate(hold_ok=False), "hold_failed"),
            (_fast_gate(pulse_width_ok=False), "pulse_width_failed"),
        )
        for index, (evidence, reason) in enumerate(cases, start=20):
            with self.subTest(reason=reason):
                scratch = self.manager.create_scratch(index)
                scratch.path.write_text(f"candidate-{index}", encoding="utf-8")
                session = FakePromotionSession(
                    fast_gate=_fast_gate(),
                    contest_after=_metrics(wns=-0.10, fmax=243.902439),
                )

                result = run_promotion_gate(
                    request=self._request(
                        scratch.path,
                        fast_gate_evidence=evidence,
                    ),
                    vivado_session=session,
                    checkpoint_manager=self.manager,
                    rw_worker=FakeRwWorker(),
                ).candidate_result

                self.assertEqual(result.outcome, CandidateOutcome.REJECTED)
                self.assertEqual(result.rejection_reason, reason)
                self.assertEqual(session.fast_gate_runs, 0)
                self.assertEqual(session.contest_queries, 0)
                self.assertEqual(session.logical_edif_exports, [])
                self.assertFalse(scratch.path.exists())

    def test_scratch_open_failure_ignores_provided_fast_gate_evidence(self) -> None:
        scratch = self.manager.create_scratch(23)
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            fail_open_for={scratch.path.resolve()},
        )

        result = run_promotion_gate(
            request=self._request(
                scratch.path,
                fast_gate_evidence=_fast_gate(route_ok=False),
            ),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
        ).candidate_result

        self.assertEqual(result.rejection_reason, SCRATCH_OPEN_FAILED)
        self.assertEqual(session.fast_gate_runs, 0)
        self.assertEqual(session.contest_queries, 0)
        self.assertEqual(session.logical_edif_exports, [])

    def test_equivalence_artifact_exception_rolls_back_before_raising(self) -> None:
        scratch = self.manager.create_scratch(8)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
        )
        original = promotion_gate_module.evaluate_equivalence

        def failing_equivalence(**kwargs):
            raise RuntimeError("equivalence artifact write failed")

        promotion_gate_module.evaluate_equivalence = failing_equivalence
        try:
            with self.assertRaisesRegex(RuntimeError, "artifact write failed"):
                run_promotion_gate(
                    request=self._request(scratch.path),
                    vivado_session=session,
                    checkpoint_manager=self.manager,
                    rw_worker=FakeRwWorker(),
                )
        finally:
            promotion_gate_module.evaluate_equivalence = original

        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertFalse(scratch.path.exists())

    def test_candidate_store_failure_happens_after_rejection_cleanup(self) -> None:
        scratch = self.manager.create_scratch(9)
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.30, fmax=232.558140),
        )

        with self.assertRaisesRegex(RuntimeError, "candidate write failed"):
            run_promotion_gate(
                request=self._request(scratch.path),
                vivado_session=session,
                checkpoint_manager=self.manager,
                rw_worker=FakeRwWorker(),
                candidate_store=FailingCandidateStore(),
            )

        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertFalse(scratch.path.exists())

    def _request(
        self,
        scratch: Path,
        *,
        candidate_id: str | None = None,
        current_best_metrics: ContestClockMetrics | None = None,
        fast_gate_evidence: FastGateResult | None = None,
        certificate_path: Path | None = None,
    ) -> PromotionGateRequest:
        return PromotionGateRequest(
            candidate_id=candidate_id or f"candidate-{scratch.stem}",
            iteration=1,
            action_id="test.validation_action",
            action_params={"mode": "test"},
            equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
            contest_clock="clk_fpl26contest",
            current_best_checkpoint=self.official,
            current_best_metrics=current_best_metrics
            or _metrics(wns=-0.25, fmax=235.294118),
            scratch_checkpoint=scratch,
            equivalence_artifact_dir=self.artifact_root / "equivalence" / "bench" / "run-001",
            fast_gate_evidence=fast_gate_evidence,
            certificate_path=certificate_path,
        )


class FakePromotionSession:
    def __init__(
        self,
        *,
        fast_gate: FastGateResult,
        contest_after: ContestClockMetrics,
        logical_content: dict[Path, str] | None = None,
        current_logical_content: str = "same_logical_netlist",
        fail_open_for: set[Path] | None = None,
    ) -> None:
        self.fast_gate = fast_gate
        self.contest_after = contest_after
        self.logical_content = logical_content or {}
        self.current_logical_content = current_logical_content
        self.fail_open_for = fail_open_for or set()
        self.opened: list[Path] = []
        self.logical_edif_exports: list[tuple[Path, Path]] = []
        self.current_logical_edif_exports: list[Path] = []
        self.fast_gate_runs = 0
        self.contest_queries = 0

    def open_checkpoint(self, dcp_path: str | Path) -> None:
        path = Path(dcp_path).resolve()
        self.opened.append(path)
        if path in self.fail_open_for:
            raise RuntimeError("open failed")

    def run_fast_gate(self) -> FastGateResult:
        self.fast_gate_runs += 1
        return self.fast_gate

    def query_contest_clock(self, clock_name: str) -> ContestClockMetrics:
        self.contest_queries += 1
        return self.contest_after

    def write_logical_edif(self, checkpoint_path: str | Path, edif_path: str | Path) -> object:
        checkpoint = Path(checkpoint_path).resolve()
        edif = Path(edif_path)
        self.logical_edif_exports.append((checkpoint, edif))
        edif.parent.mkdir(parents=True, exist_ok=True)
        logical = self.logical_content.get(checkpoint, "same_logical_netlist")
        edif.write_text(f"(edif {logical})\n", encoding="utf-8")
        return object()

    def write_logical_edif_current(self, edif_path: str | Path) -> object:
        edif = Path(edif_path)
        self.current_logical_edif_exports.append(edif)
        edif.parent.mkdir(parents=True, exist_ok=True)
        edif.write_text(f"(edif {self.current_logical_content})\n", encoding="utf-8")
        return object()


class CurrentClobberingPromotionSession(FakePromotionSession):
    def write_logical_edif(self, checkpoint_path: str | Path, edif_path: str | Path) -> object:
        result = super().write_logical_edif(checkpoint_path, edif_path)
        checkpoint = Path(checkpoint_path).resolve()
        self.current_logical_content = self.logical_content.get(
            checkpoint,
            "same_logical_netlist",
        )
        return result


class FakeRwWorker:
    def __init__(self) -> None:
        self.reloaded: list[Path] = []

    def reload_from(self, dcp_path: str | Path):
        path = Path(dcp_path).resolve()
        self.reloaded.append(path)
        identity = fingerprint_checkpoint(path)
        return type(
            "Response",
            (),
            {
                "result": {
                    "current_path": str(identity.path),
                    "byte_count": identity.byte_count,
                    "sha256": identity.sha256,
                }
            },
        )()


class FailingRwWorker(FakeRwWorker):
    def reload_from(self, dcp_path: str | Path):
        path = Path(dcp_path).resolve()
        self.reloaded.append(path)
        raise RuntimeError("rw reload failed")


class FailThenRecoverRwWorker(FakeRwWorker):
    def __init__(self, *, fail_count: int) -> None:
        super().__init__()
        self.fail_count = fail_count

    def reload_from(self, dcp_path: str | Path):
        if len(self.reloaded) < self.fail_count:
            path = Path(dcp_path).resolve()
            self.reloaded.append(path)
            raise RuntimeError("rw reload failed")
        return super().reload_from(dcp_path)


class FailAfterFirstReloadRwWorker(FakeRwWorker):
    def reload_from(self, dcp_path: str | Path):
        if self.reloaded:
            path = Path(dcp_path).resolve()
            self.reloaded.append(path)
            raise RuntimeError("rw reload failed")
        return super().reload_from(dcp_path)


class MismatchingRwWorker(FakeRwWorker):
    def reload_from(self, dcp_path: str | Path):
        path = Path(dcp_path).resolve()
        self.reloaded.append(path)
        identity = fingerprint_checkpoint(path)
        return type(
            "Response",
            (),
            {
                "result": {
                    "current_path": str(path),
                    "byte_count": identity.byte_count + 1,
                    "sha256": identity.sha256,
                }
            },
        )()


class FailingCandidateStore:
    def write_candidate(self, result):
        raise RuntimeError("candidate write failed")

    def write_equivalence_result(self, result):
        return WORK / "unused.equivalence.json"


def _candidate_records(root: Path) -> list[dict]:
    records = []
    for path in (root / "runs" / "bench" / "run-001").glob("*.candidate.json"):
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


def _metrics(*, wns: float, fmax: float) -> ContestClockMetrics:
    return ContestClockMetrics(
        clock_name="clk_fpl26contest",
        period_ns=4.0,
        wns_ns=wns,
        fmax_mhz=fmax,
        path_group="clk_fpl26contest",
    )


def _fast_gate(
    *,
    route_ok: bool = True,
    hold_ok: bool = True,
    pulse_width_ok: bool = True,
) -> FastGateResult:
    return FastGateResult(
        route_ok=route_ok,
        hold_pulse=HoldPulseResult(
            hold_ok=hold_ok,
            pulse_width_ok=pulse_width_ok,
            hold_wns_ns=0.01 if hold_ok else -0.01,
            pulse_width_violations=0 if pulse_width_ok else 1,
        ),
        raw_line="fixture",
    )


if __name__ == "__main__":
    unittest.main()

