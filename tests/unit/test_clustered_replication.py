from __future__ import annotations

import shutil
import subprocess
import textwrap
import unittest
import os
from pathlib import Path

from fpl26_agent.metrics.contest_clock import ContestCriticalPath
from fpl26_agent.config import discover_rapidwright_jar
from fpl26_agent.history.candidate_store import CandidateStore
from fpl26_agent.policy.action_catalog import ActionCatalogEntry, ImplementationStatus
from fpl26_agent.recipes.base import RecipeExecutionRequest
from fpl26_agent.recipes.clustered_replication import (
    CLUSTERED_REPLICATION_PLANNER_ALGORITHM,
    CANDIDATE_CHECKPOINT_IDENTITY_MISMATCH,
    EMPTY_REPLICATION_PLAN,
    EMPTY_REPLICATION_TIMING_EVIDENCE,
    EQUIVALENT_DRIVER_REWIRE,
    FF_DRIVER_FANOUT_REPLICATION,
    LUT_CELL_REPLICATION,
    PLAN_OVER_CAP,
    ClusteredReplicationCleanupError,
    REPLICATION_CERTIFICATE_WRITE_FAILED,
    RW_REPLICATION_APPLY_FAILED,
    RW_REPLICATION_APPLY_RESPONSE_INVALID,
    SHORT_CONE_REPLICATION,
    SOURCE_CHECKPOINT_IDENTITY_REQUIRED,
    SUPPORTED_REPLICATION_TYPES,
    VIVADO_CANDIDATE_OPEN_FAILED,
    VIVADO_REPAIR_FAILED,
    VIVADO_SAVE_FAILED,
    ClusteredReplicationPlan,
    ClusteredReplicationRecipe,
    build_clustered_replication_plan_request,
    clustered_replication_plan_digest,
    clustered_replication_plan_payload_digest,
    clustered_replication_scope_digest,
    normalize_clustered_replication_params,
)
from fpl26_agent.sessions.rw_worker_client import (
    RwWorkerClientError,
    clustered_replication_plan_payload_digest as client_plan_payload_digest,
)
from fpl26_agent.types import ActionId, EquivalenceMode
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint
from tests.p6_replication_fixtures import refresh_digest, replication_certificate


class ClusteredReplicationPlanningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path("tests/unit/_tmp_clustered_replication")
        shutil.rmtree(self.root, ignore_errors=True)
        self.root.mkdir(parents=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_sandbox_comparator_failed_edit_prevents_noop_win(self) -> None:
        javac = shutil.which("javac")
        java = shutil.which("java")
        if javac is None or java is None:
            self.skipTest("javac/java not available")
        classes = self.root / "sandbox_comparator_classes"
        classes.mkdir(parents=True)
        harness = self.root / "SandboxComparatorHarness.java"
        harness.write_text(
            textwrap.dedent(
                """
                import com.fpl26.rw.sandbox.SandboxComparator;
                import com.fpl26.rw.sandbox.SandboxMeasurement;
                import com.fpl26.rw.sandbox.SandboxResult;
                import java.util.List;
                import java.util.Map;

                public final class SandboxComparatorHarness {
                    private static SandboxMeasurement clean(
                        String candidateId,
                        int order,
                        boolean originalNoop,
                        double delayPs
                    ) {
                        return new SandboxMeasurement(
                            candidateId,
                            order,
                            candidateId,
                            originalNoop,
                            true,
                            true,
                            originalNoop ? "not_run" : "partial_repair_run",
                            0,
                            0,
                            delayPs,
                            delayPs,
                            null,
                            "bounded_relief_burden_ensemble_worst_rw_delay",
                            "ok",
                            List.of(0),
                            1,
                            0,
                            4,
                            0,
                            !originalNoop,
                            originalNoop ? 0 : 1,
                            1,
                            0,
                            0,
                            0,
                            0,
                            0,
                            0,
                            null,
                            "",
                            "relief_vivado_critical",
                            "path_index=0",
                            "ok",
                            "",
                            "",
                            0,
                            0,
                            originalNoop ? 0 : 1,
                            originalNoop ? 0 : 1,
                            originalNoop ? 0 : 1,
                            1L,
                            2L,
                            1L,
                            "none",
                            "",
                            "",
                            Map.of()
                        );
                    }

                    private static SandboxMeasurement failedEdit(String candidateId, int order) {
                        return new SandboxMeasurement(
                            candidateId,
                            order,
                            candidateId,
                            false,
                            false,
                            false,
                            "failed",
                            0,
                            0,
                            null,
                            null,
                            null,
                            "",
                            "",
                            List.of(),
                            0,
                            0,
                            0,
                            0,
                            false,
                            0,
                            0,
                            0,
                            0,
                            0,
                            0,
                            0,
                            0,
                            null,
                            "",
                            "",
                            "",
                            "",
                            "",
                            "",
                            0,
                            0,
                            0,
                            0,
                            0,
                            1L,
                            2L,
                            1L,
                            "apply_failed",
                            "java.lang.IllegalStateException",
                            "synthetic edit apply failure",
                            Map.of()
                        );
                    }

                    private static void check(boolean condition, String message) {
                        if (!condition) {
                            throw new AssertionError(message);
                        }
                    }

                    public static void main(String[] args) {
                        SandboxComparator.Decision failed = SandboxComparator.chooseWinner(
                            List.of(
                                clean("original_noop", 0, true, 100.0),
                                failedEdit("failed_edit", 1),
                                clean("worse_edit", 2, false, 125.0)
                            )
                        );
                        check(
                            SandboxResult.STATUS_FAILED.equals(failed.status()),
                            "failed edit must make sandbox comparison fail"
                        );
                        check(
                            "failed_edit".equals(failed.selectedCandidateId()),
                            "failed edit should be identified as the failed measurement"
                        );
                        check(
                            "clustered_sandbox_edit_measurement_failed".equals(
                                failed.decisionReason()
                            ),
                            "failed edit should not become a no-op win reason"
                        );
                        check(!failed.originalNoopWon(), "failed edit must not mark no-op as winner");

                        SandboxComparator.Decision noop = SandboxComparator.chooseWinner(
                            List.of(
                                clean("original_noop", 0, true, 100.0),
                                clean("worse_edit_a", 1, false, 120.0),
                                clean("worse_edit_b", 2, false, 130.0)
                            )
                        );
                        check(SandboxResult.STATUS_OK.equals(noop.status()), "clean comparison should be ok");
                        check(noop.originalNoopWon(), "no-op should win when every edit is clean and worse");
                        check(
                            "clustered_sandbox_original_noop_wins".equals(noop.decisionReason()),
                            "clean no-op win should keep no-op reason"
                        );

                        SandboxComparator.Decision tiedEdits = SandboxComparator.chooseWinner(
                            List.of(
                                clean("original_noop", 0, true, 100.0),
                                clean("z_first_by_pool_order", 1, false, 80.0),
                                clean("a_second_by_id_only", 2, false, 80.0)
                            )
                        );
                        check(SandboxResult.STATUS_OK.equals(tiedEdits.status()), "edit tie comparison should be ok");
                        check(
                            "z_first_by_pool_order".equals(tiedEdits.selectedCandidateId()),
                            "equal-delay edit tie should preserve sandbox pool order, not candidate id order"
                        );
                    }
                }
                """
            ),
            encoding="utf-8",
        )
        sandbox_root = Path("java/rw_worker/src/main/java/com/fpl26/rw/sandbox")
        compile_command = [
            javac,
            "-d",
            str(classes),
            str(sandbox_root / "SandboxMeasurement.java"),
            str(sandbox_root / "SandboxResult.java"),
            str(sandbox_root / "SandboxComparator.java"),
            str(harness),
        ]
        subprocess.run(compile_command, check=True, capture_output=True, text=True)
        subprocess.run(
            [java, "-cp", str(classes), "SandboxComparatorHarness"],
            check=True,
            capture_output=True,
            text=True,
        )

    def test_sandbox_pool_is_lazy_bounded_and_dedupes_before_fill(self) -> None:
        javac = shutil.which("javac")
        java = shutil.which("java")
        if javac is None or java is None:
            self.skipTest("javac/java not available")
        classes = self.root / "sandbox_pool_classes"
        classes.mkdir(parents=True)
        stubs = self.root / "stubs"
        (stubs / "com/fpl26/rw/context").mkdir(parents=True)
        (stubs / "com/fpl26/rw/sandbox").mkdir(parents=True)
        (stubs / "com/fpl26/rw/edit").mkdir(parents=True)
        (stubs / "com/fpl26/rw/context/WorkerTimingContext.java").write_text(
            "package com.fpl26.rw.context; public final class WorkerTimingContext {}\n",
            encoding="utf-8",
        )
        (stubs / "com/fpl26/rw/sandbox/SandboxEditPlan.java").write_text(
            textwrap.dedent(
                """
                package com.fpl26.rw.sandbox;
                public final class SandboxEditPlan {
                    private final String candidateId;
                    public SandboxEditPlan(String candidateId) {
                        this.candidateId = candidateId == null ? "" : candidateId;
                    }
                    public String candidateId() { return candidateId; }
                    public SandboxEditPlan withCandidateId(String candidateId) {
                        return new SandboxEditPlan(candidateId);
                    }
                }
                """
            ),
            encoding="utf-8",
        )
        (stubs / "com/fpl26/rw/edit/ReplicationCandidateEnvelope.java").write_text(
            "package com.fpl26.rw.edit; public final class ReplicationCandidateEnvelope {}\n",
            encoding="utf-8",
        )
        harness = self.root / "SandboxPoolHarness.java"
        harness.write_text(
            textwrap.dedent(
                """
                package com.fpl26.rw.edit;

                import com.fpl26.rw.sandbox.SandboxEditPlan;
                import java.util.LinkedHashMap;
                import java.util.List;
                import java.util.Map;

                public final class SandboxPoolHarness {
                    private static void check(boolean condition, String message) {
                        if (!condition) {
                            throw new AssertionError(message);
                        }
                    }

                    private static ClusteredCandidate candidate(
                        String id,
                        ReplicationTactic tactic,
                        int fanoutDrop,
                        String family
                    ) {
                        return candidate(id, tactic, fanoutDrop, family, "VIVADO_ELIGIBLE", true);
                    }

                    private static ClusteredCandidate candidate(
                        String id,
                        ReplicationTactic tactic,
                        int fanoutDrop,
                        String family,
                        String admissionTier,
                        boolean rankable
                    ) {
                        Map<String, Object> evidence = new LinkedHashMap<>();
                        evidence.put("sandbox_family_key", family);
                        if (admissionTier != null && !admissionTier.isEmpty()) {
                            evidence.put("planner_admission_tier", admissionTier);
                        }
                        StructuralImpact impact = StructuralImpact
                            .builder(StructuralImpactClass.CRITICAL_BRANCH_LOAD_RELIEF)
                            .movedCriticalSinkCount(1)
                            .sourceFanoutDrop(fanoutDrop)
                            .sourceSpanDrop(fanoutDrop)
                            .build();
                        return new ClusteredCandidate(
                            id,
                            tactic,
                            rankable ? FunctionalProof.safe() : FunctionalProof.unsafe("hard_reject"),
                            impact,
                            EditSize.of(1, 1, 1, 1),
                            (rank, count) -> "{\\"scope_digest\\":\\"" + id + "\\"}",
                            (rank, count, timingContext) -> new SandboxEditPlan(id),
                            id,
                            evidence
                        );
                    }

                    public static void main(String[] args) {
                        List<ClusteredCandidate> candidates = List.of(
                            candidate("ff_leader", ReplicationTactic.FF_DRIVER_FANOUT_REPLICATION, 100, "ff|a"),
                            candidate("lut_duplicate", ReplicationTactic.LUT_CELL_REPLICATION, 90, "lut|b"),
                            candidate("ed_refill", ReplicationTactic.EQUIVALENT_DRIVER_REWIRE, 80, "ed|c"),
                            candidate("short_refill", ReplicationTactic.SHORT_CONE_REPLICATION, 70, "short|d"),
                            candidate("late_never_resolved", ReplicationTactic.LUT_CELL_REPLICATION, 60, "lut|e")
                        );
                        Map<String, String> operationKeys = Map.of(
                            "ff_leader", "same_operation",
                            "lut_duplicate", "same_operation",
                            "ed_refill", "ed_operation",
                            "short_refill", "short_operation",
                            "late_never_resolved", "late_operation"
                        );
                        Map<String, Integer> resolveCounts = new LinkedHashMap<>();
                        FinalConsiderationSetBuilder builder = new FinalConsiderationSetBuilder(
                            3,
                            0.90,
                            0.75
                        );
                        FinalConsiderationSetBuilder.Result result = builder.buildSandboxPoolLazily(
                            candidates,
                            candidates.size(),
                            "ff_leader",
                            (candidate, rank) -> {
                                resolveCounts.put(
                                    candidate.candidateId(),
                                    resolveCounts.getOrDefault(candidate.candidateId(), 0) + 1
                                );
                                return new SandboxCandidateEntry(
                                    candidate,
                                    new ReplicationCandidateEnvelope(),
                                    new SandboxEditPlan(candidate.candidateId()),
                                    operationKeys.get(candidate.candidateId()),
                                    rank,
                                    "{\\"scope_digest\\":\\"" + candidate.candidateId() + "\\"}"
                                );
                            }
                        );

                        check(result.candidates().size() == 3, "sandbox cap must be hard");
                        check(
                            result.candidates().stream().anyMatch(c -> c.candidateId().equals("ff_leader")),
                            "global leader should be kept"
                        );
                        check(
                            result.candidates().stream().noneMatch(c -> c.candidateId().equals("lut_duplicate")),
                            "duplicate operation should not enter final sandbox pool"
                        );
                        check(
                            result.candidates().stream().anyMatch(c -> c.candidateId().equals("short_refill")),
                            "slot freed by duplicate should be refilled by next unique candidate"
                        );
                        check(
                            result.toMap().get("sandbox_deduped_candidates").toString().contains("lut_duplicate"),
                            "duplicate should be logged before final pool execution"
                        );
                        check(
                            !resolveCounts.containsKey("late_never_resolved"),
                            "lazy pool builder should stop resolving after the hard cap is filled"
                        );

                        FinalConsiderationSetBuilder.Result capResult =
                            new FinalConsiderationSetBuilder(2, 0.90, 0.75).buildSandboxPoolLazily(
                                candidates,
                                candidates.size(),
                                "ff_leader",
                                (candidate, rank) -> new SandboxCandidateEntry(
                                    candidate,
                                    new ReplicationCandidateEnvelope(),
                                    new SandboxEditPlan(candidate.candidateId()),
                                    candidate.candidateId() + "_operation",
                                    rank,
                                    "{}"
                                )
                            );
                        check(capResult.candidates().size() == 2, "tactic leaders must not exceed cap");
                        check(
                            capResult.toMap().get("sandbox_omitted_tactic_leaders").toString()
                                .contains("sandbox_global_cap_reached"),
                            "omitted tactic leaders should be logged when cap is reached"
                        );

                        List<ClusteredCandidate> admissionCandidates = List.of(
                            candidate(
                                "ed_model_eligible",
                                ReplicationTactic.EQUIVALENT_DRIVER_REWIRE,
                                100,
                                "ed|model",
                                "MODEL_ELIGIBLE",
                                true
                            ),
                            candidate(
                                "ed_missing_tier",
                                ReplicationTactic.EQUIVALENT_DRIVER_REWIRE,
                                90,
                                "ed|missing",
                                "",
                                true
                            ),
                            candidate(
                                "ed_hard_reject",
                                ReplicationTactic.EQUIVALENT_DRIVER_REWIRE,
                                1000,
                                "ed|hard",
                                "HARD_REJECT",
                                false
                            )
                        );
                        FinalConsiderationSetBuilder.Result admissionResult =
                            new FinalConsiderationSetBuilder(5, 0.90, 0.75).buildSandboxPoolLazily(
                                admissionCandidates,
                                admissionCandidates.size(),
                                "ed_model_eligible",
                                (candidate, rank) -> new SandboxCandidateEntry(
                                    candidate,
                                    new ReplicationCandidateEnvelope(),
                                    new SandboxEditPlan(candidate.candidateId()),
                                    candidate.candidateId() + "_operation",
                                    rank,
                                    "{}"
                                )
                            );
                        String admissionEvidence = admissionResult.toMap().toString();
                        check(
                            admissionResult.candidates().stream()
                                .anyMatch(c -> c.candidateId().equals("ed_model_eligible")),
                            "MODEL_ELIGIBLE ED candidate with exact sandbox plan should be sandboxable"
                        );
                        check(
                            admissionResult.candidates().stream()
                                .anyMatch(c -> c.candidateId().equals("ed_missing_tier")),
                            "missing admission tier should not starve an otherwise sandboxable candidate"
                        );
                        check(
                            admissionResult.candidates().stream()
                                .noneMatch(c -> c.candidateId().equals("ed_hard_reject")),
                            "HARD_REJECT candidate should remain excluded from sandbox pool"
                        );
                        check(
                            admissionEvidence.contains("planner_admission_tier=MODEL_ELIGIBLE"),
                            "sandbox pool evidence should report MODEL_ELIGIBLE tier"
                        );
                    }
                }
                """
            ),
            encoding="utf-8",
        )
        edit_root = Path("java/rw_worker/src/main/java/com/fpl26/rw/edit")
        compile_command = [
            javac,
            "-d",
            str(classes),
            str(stubs / "com/fpl26/rw/context/WorkerTimingContext.java"),
            str(stubs / "com/fpl26/rw/sandbox/SandboxEditPlan.java"),
            str(stubs / "com/fpl26/rw/edit/ReplicationCandidateEnvelope.java"),
            str(edit_root / "CandidatePlanFactory.java"),
            str(edit_root / "CandidateSandboxPlanFactory.java"),
            str(edit_root / "ClusteredCandidate.java"),
            str(edit_root / "EditSize.java"),
            str(edit_root / "FinalConsiderationSetBuilder.java"),
            str(edit_root / "FunctionalProof.java"),
            str(edit_root / "ReplicationTactic.java"),
            str(edit_root / "SandboxCandidateEntry.java"),
            str(edit_root / "StructuralImpact.java"),
            str(edit_root / "StructuralImpactClass.java"),
            str(edit_root / "StructuralRanker.java"),
            str(harness),
        ]
        subprocess.run(compile_command, check=True, capture_output=True, text=True)
        subprocess.run(
            [java, "-cp", str(classes), "com.fpl26.rw.edit.SandboxPoolHarness"],
            check=True,
            capture_output=True,
            text=True,
        )

    def test_sandbox_physical_snapshot_diff_fabricated_changes(self) -> None:
        javac = shutil.which("javac")
        java = shutil.which("java")
        if javac is None or java is None:
            self.skipTest("javac/java not available")
        try:
            rapidwright_jar = discover_rapidwright_jar()
        except Exception as exc:  # pragma: no cover - machine local dependency
            self.skipTest(f"RapidWright jar unavailable: {exc}")
        classes = self.root / "sandbox_physical_diff_classes"
        classes.mkdir(parents=True)
        harness = self.root / "SandboxPhysicalDiffHarness.java"
        harness.write_text(
            textwrap.dedent(
                """
                package com.fpl26.rw.sandbox;

                import java.util.List;
                import java.util.Map;

                public final class SandboxPhysicalDiffHarness {
                    private static SandboxPhysicalSnapshot.CellFingerprint cell(
                        String name,
                        String type,
                        String site,
                        String bel
                    ) {
                        return new SandboxPhysicalSnapshot.CellFingerprint(
                            name,
                            type,
                            site,
                            bel,
                            Map.of("I", List.of("A1"), "O", List.of("O")),
                            Map.of("A1", "I", "O", "O"),
                            Map.of("I", "A1", "O", "O")
                        );
                    }

                    private static SandboxPhysicalSnapshot.NetFingerprint net(
                        String name,
                        String source,
                        List<String> sinks,
                        List<String> pips
                    ) {
                        return new SandboxPhysicalSnapshot.NetFingerprint(
                            name,
                            source,
                            sinks,
                            pips,
                            sinks
                        );
                    }

                    private static SandboxPhysicalSnapshot snapshot(
                        Map<String, SandboxPhysicalSnapshot.CellFingerprint> cells,
                        Map<String, SandboxPhysicalSnapshot.NetFingerprint> nets,
                        Map<String, String> pinToNet
                    ) {
                        return new SandboxPhysicalSnapshot(cells, nets, pinToNet);
                    }

                    private static void check(boolean condition, String message) {
                        if (!condition) {
                            throw new AssertionError(message);
                        }
                    }

                    public static void main(String[] args) {
                        SandboxPhysicalSnapshot before = snapshot(
                            Map.of(
                                "src", cell("src", "LUT6", "SLICE_X0Y0", "A6LUT"),
                                "sink", cell("sink", "FDRE", "SLICE_X1Y0", "AFF")
                            ),
                            Map.of(
                                "net_a", net("net_a", "src/O", List.of("sink/D"), List.of("PIP_A")),
                                "net_b", net("net_b", "src/O", List.of("other/D"), List.of("PIP_B")),
                                "clk", net("clk", "BUFG/O", List.of("sink/C"), List.of("PIP_CLK_0"))
                            ),
                            Map.of(
                                "sink/D", "net_a",
                                "other/D", "net_b",
                                "sink/C", "clk"
                            )
                        );

                        SandboxPhysicalSnapshot after = snapshot(
                            Map.of(
                                "src", cell("src", "LUT6", "SLICE_X0Y0", "A6LUT"),
                                "sink", cell("sink", "FDRE", "SLICE_X2Y0", "BFF"),
                                "clone", cell("clone", "LUT6", "SLICE_X3Y0", "C6LUT")
                            ),
                            Map.of(
                                "net_a", net("net_a", "src/O", List.of(), List.of("PIP_A")),
                                "net_b", net("net_b", "src/O", List.of("other/D", "sink/D"), List.of("PIP_B")),
                                "net_c", net("net_c", "clone/O", List.of("new_sink/D"), List.of("PIP_C")),
                                "clk", net("clk", "BUFG/O", List.of("sink/C"), List.of("PIP_CLK_1"))
                            ),
                            Map.of(
                                "sink/D", "net_b",
                                "other/D", "net_b",
                                "new_sink/D", "net_c",
                                "sink/C", "clk"
                            )
                        );

                        SandboxPhysicalDiff diff = SandboxPhysicalDiff.between(before, after);
                        check(diff.createdCellNames().equals(List.of("clone")), "created cell should be detected");
                        check(diff.movedCellNames().equals(List.of("sink")), "moved cell should be detected");
                        check(diff.changedCellNames().contains("sink"), "changed cell should include moved cell");
                        check(diff.createdNetNames().equals(List.of("net_c")), "created net should be detected");
                        check(diff.changedNetSinkNames().contains("net_a"), "source net sink change should be detected");
                        check(diff.changedNetSinkNames().contains("net_b"), "destination net sink change should be detected");
                        check(diff.changedNetPipNames().contains("clk"), "PIP change should be detected");
                        check(diff.routeOnlyNetNames().equals(List.of("clk")), "route-only net should be detected");
                        check(diff.changedPinConnectivity().size() == 2, "pin connectivity changes should be detected");
                        check(diff.movedSinkPins().size() == 1, "moved sink should require before and after nets");
                        check(
                            diff.movedSinkPins().get(0).pinName().equals("sink/D")
                                && diff.movedSinkPins().get(0).beforeNetName().equals("net_a")
                                && diff.movedSinkPins().get(0).afterNetName().equals("net_b"),
                            "moved sink before/after nets should be preserved"
                        );
                        check(
                            diff.changedBoundaryControlNetNames().contains("clk"),
                            "changed clock/control route should be visible in control-net summary"
                        );
                        check(
                            ((Integer) diff.toMap().get("moved_sink_pin_count")) == 1,
                            "toMap should expose deterministic counts"
                        );
                    }
                }
                """
            ),
            encoding="utf-8",
        )
        sandbox_root = Path("java/rw_worker/src/main/java/com/fpl26/rw/sandbox")
        subprocess.run(
            [
                javac,
                "-cp",
                str(rapidwright_jar),
                "-d",
                str(classes),
                str(sandbox_root / "SandboxPhysicalSnapshot.java"),
                str(sandbox_root / "SandboxPhysicalDiff.java"),
                str(harness),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            [
                java,
                "-cp",
                os.pathsep.join([str(classes), str(rapidwright_jar)]),
                "com.fpl26.rw.sandbox.SandboxPhysicalDiffHarness",
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    def test_sandbox_probe_union_is_stable_deduped_and_round_robin_capped(self) -> None:
        javac = shutil.which("javac")
        java = shutil.which("java")
        if javac is None or java is None:
            self.skipTest("javac/java not available")
        try:
            rapidwright_jar = discover_rapidwright_jar()
        except Exception as exc:  # pragma: no cover - machine local dependency
            self.skipTest(f"RapidWright jar unavailable: {exc}")
        classes = self.root / "sandbox_probe_union_classes"
        classes.mkdir(parents=True)
        harness = self.root / "SandboxProbeUnionHarness.java"
        harness.write_text(
            textwrap.dedent(
                """
                package com.fpl26.rw.sandbox;

                import com.fpl26.rw.context.WorkerCriticalPath;
                import com.fpl26.rw.context.WorkerCriticalPathSegment;
                import java.util.LinkedHashSet;
                import java.util.List;
                import java.util.Map;
                import java.util.Set;

                public final class SandboxProbeUnionHarness {
                    private static WorkerCriticalPath path(int index) {
                        return new WorkerCriticalPath(
                            index,
                            -0.1,
                            1.5,
                            2.0,
                            1.0,
                            1.0,
                            2,
                            "clk_fpl26contest",
                            "src" + index + "/Q",
                            "dst" + index + "/D",
                            List.of("src" + index + "/Q", "dst" + index + "/D"),
                            List.of("src" + index, "dst" + index),
                            List.of(new WorkerCriticalPathSegment("critical_net_" + index, "src" + index + "/Q", "dst" + index + "/D")),
                            "{}"
                        );
                    }

                    private static SandboxPhysicalDiff diff(
                        List<String> createdNets,
                        List<String> changedSinkNets,
                        List<String> routeOnlyNets,
                        List<SandboxPhysicalDiff.PinConnectivityChange> movedPins,
                        List<String> movedCells
                    ) {
                        return new SandboxPhysicalDiff(
                            List.of(),
                            List.of(),
                            movedCells,
                            movedCells,
                            createdNets,
                            List.of(),
                            List.of(),
                            changedSinkNets,
                            routeOnlyNets,
                            routeOnlyNets,
                            movedPins,
                            movedPins,
                            List.of("clk")
                        );
                    }

                    private static void check(boolean condition, String message) {
                        if (!condition) {
                            throw new AssertionError(message);
                        }
                    }

                    private static long countKind(
                        List<SandboxProbeSpec> probes,
                        String kind
                    ) {
                        return probes.stream().filter(p -> p.kind().equals(kind)).count();
                    }

                    private static SandboxProbeSpec firstByKind(
                        List<SandboxProbeSpec> probes,
                        String kind
                    ) {
                        return probes.stream().filter(p -> p.kind().equals(kind)).findFirst().orElseThrow();
                    }

                    public static void main(String[] args) {
                        SandboxPhysicalDiff diffA = diff(
                            List.of("created_net"),
                            List.of("aaa_shared_net", "net_a", "net_b", "net_c"),
                            List.of("route_a", "route_b", "route_c"),
                            List.of(new SandboxPhysicalDiff.PinConnectivityChange("sink_a/D", "old_net", "aaa_shared_net")),
                            List.of("moved_cell")
                        );
                        SandboxPhysicalDiff diffB = diff(
                            List.of(),
                            List.of("aaa_shared_net", "net_d"),
                            List.of("route_d"),
                            List.of(new SandboxPhysicalDiff.PinConnectivityChange("sink_b/D", "old_net_b", "net_d")),
                            List.of()
                        );
                        List<SandboxProbeUnionBuilder.CandidateDiffContribution> contributions = List.of(
                            new SandboxProbeUnionBuilder.CandidateDiffContribution("candidate_a", diffA),
                            new SandboxProbeUnionBuilder.CandidateDiffContribution("candidate_b", diffB)
                        );
                        SandboxProbeUnionBuilder.Config config = new SandboxProbeUnionBuilder.Config(2, 2);
                        SandboxProbeUnionBuilder.Result first = SandboxProbeUnionBuilder.build(
                            List.of(path(1), path(2), path(3)),
                            contributions,
                            config
                        );
                        SandboxProbeUnionBuilder.Result second = SandboxProbeUnionBuilder.build(
                            List.of(path(1), path(2), path(3)),
                            contributions,
                            config
                        );

                        check(
                            first.probes().get(0).kind().equals(SandboxProbeSpec.VIVADO_CRITICAL_PATH)
                                && first.probes().get(1).kind().equals(SandboxProbeSpec.VIVADO_CRITICAL_PATH),
                            "Vivado top-K probes must be first in the union"
                        );
                        check(
                            first.probes().get(0).stableKey().contains("path_index=1")
                                && first.probes().get(1).stableKey().contains("path_index=2"),
                            "Vivado top-K order should follow timing context order"
                        );
                        check(
                            countKind(first.probes(), SandboxProbeSpec.VIVADO_CRITICAL_PATH) == 2,
                            "Vivado critical path cap should be applied without dropping earlier top-K paths"
                        );
                        check(
                            countKind(first.probes(), SandboxProbeSpec.CHANGED_NET_BRANCH) == 2,
                            "changed net probes should honor per-kind cap"
                        );
                        Set<String> changedNetNames = new LinkedHashSet<>();
                        for (SandboxProbeSpec probe : first.probes()) {
                            if (probe.kind().equals(SandboxProbeSpec.CHANGED_NET_BRANCH)) {
                                changedNetNames.add(probe.netName());
                            }
                        }
                        check(
                            changedNetNames.size() == 2,
                            "round-robin cap should preserve probes from multiple changed-net groups"
                        );
                        SandboxProbeSpec shared = first.probes().stream()
                            .filter(p -> p.stableKey().contains("net=aaa_shared_net"))
                            .findFirst()
                            .orElseThrow();
                        check(
                            shared.contributorCandidateIds().equals(List.of("candidate_a", "candidate_b")),
                            "duplicate canonical probes should merge contributor ids without changing stable key"
                        );
                        check(
                            countKind(first.probes(), SandboxProbeSpec.REROUTE_ONLY_BRANCH) == 2,
                            "reroute-only probes should honor per-kind cap"
                        );
                        check(
                            firstByKind(first.probes(), SandboxProbeSpec.CREATED_DRIVER_PATH).editOnly(),
                            "created-driver probes should be marked edit-only"
                        );
                        check(
                            first.probeUnionDigest().equals(second.probeUnionDigest()),
                            "probe union digest should be stable across repeated builds"
                        );
                        check(
                            first.probes().equals(second.probes()),
                            "probe union ordering should be stable across repeated builds"
                        );
                        check(
                            first.toMap().get("probe_union_digest").equals(first.probeUnionDigest()),
                            "toMap should expose digest evidence"
                        );
                    }
                }
                """
            ),
            encoding="utf-8",
        )
        sandbox_root = Path("java/rw_worker/src/main/java/com/fpl26/rw/sandbox")
        context_root = Path("java/rw_worker/src/main/java/com/fpl26/rw/context")
        subprocess.run(
            [
                javac,
                "-cp",
                str(rapidwright_jar),
                "-d",
                str(classes),
                str(context_root / "WorkerCriticalPath.java"),
                str(context_root / "WorkerCriticalPathSegment.java"),
                str(sandbox_root / "SandboxPhysicalSnapshot.java"),
                str(sandbox_root / "SandboxPhysicalDiff.java"),
                str(sandbox_root / "SandboxProbeSpec.java"),
                str(sandbox_root / "SandboxProbeUnionBuilder.java"),
                str(harness),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            [
                java,
                "-cp",
                os.pathsep.join([str(classes), str(rapidwright_jar)]),
                "com.fpl26.rw.sandbox.SandboxProbeUnionHarness",
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    def test_sandbox_probe_resolver_maps_canonical_probes_without_scoring(self) -> None:
        javac = shutil.which("javac")
        java = shutil.which("java")
        if javac is None or java is None:
            self.skipTest("javac/java not available")
        try:
            rapidwright_jar = discover_rapidwright_jar()
        except Exception as exc:  # pragma: no cover - machine local dependency
            self.skipTest(f"RapidWright jar unavailable: {exc}")
        classes = self.root / "sandbox_probe_resolver_classes"
        classes.mkdir(parents=True)
        harness = self.root / "SandboxProbeResolverHarness.java"
        harness.write_text(
            textwrap.dedent(
                """
                package com.fpl26.rw.sandbox;

                import java.util.List;
                import java.util.Map;

                public final class SandboxProbeResolverHarness {
                    private static SandboxPhysicalSnapshot.CellFingerprint cell(String name) {
                        return new SandboxPhysicalSnapshot.CellFingerprint(
                            name,
                            name.contains("sink") ? "FDRE" : "LUT6",
                            "SLICE_X0Y0",
                            name.contains("sink") ? "AFF" : "A6LUT",
                            Map.of("Q", List.of("O"), "D", List.of("A1")),
                            Map.of("O", "Q", "A1", "D"),
                            Map.of("Q", "O", "D", "A1")
                        );
                    }

                    private static SandboxPhysicalSnapshot.NetFingerprint net(
                        String name,
                        String source,
                        List<String> sinks
                    ) {
                        return new SandboxPhysicalSnapshot.NetFingerprint(
                            name,
                            source,
                            sinks,
                            List.of("PIP_" + name),
                            sinks
                        );
                    }

                    private static SandboxPhysicalSnapshot snapshot(
                        Map<String, SandboxPhysicalSnapshot.CellFingerprint> cells,
                        Map<String, SandboxPhysicalSnapshot.NetFingerprint> nets,
                        Map<String, String> pinToNet
                    ) {
                        return new SandboxPhysicalSnapshot(cells, nets, pinToNet);
                    }

                    private static void check(boolean condition, String message) {
                        if (!condition) {
                            throw new AssertionError(message);
                        }
                    }

                    public static void main(String[] args) {
                        SandboxPhysicalSnapshot noop = snapshot(
                            Map.of("src", cell("src"), "sink", cell("sink")),
                            Map.of("source_net", net("source_net", "src/Q", List.of("sink/D"))),
                            Map.of("sink/D", "source_net")
                        );
                        SandboxPhysicalSnapshot edit = snapshot(
                            Map.of("src", cell("src"), "src_clone", cell("src_clone"), "sink", cell("sink")),
                            Map.of(
                                "source_net", net("source_net", "src/Q", List.of()),
                                "clone_net", net("clone_net", "src_clone/Q", List.of("sink/D")),
                                "created_net", net("created_net", "src_clone/Q", List.of())
                            ),
                            Map.of("sink/D", "clone_net")
                        );
                        SandboxEditIdentityMap identities = new SandboxEditIdentityMap(
                            Map.of("src", "src_clone"),
                            Map.of("source_net", "clone_net"),
                            Map.of("sink/D", "source_net"),
                            Map.of("sink/D", "clone_net"),
                            Map.of()
                        );
                        SandboxProbeSpec movedSinkProbe = new SandboxProbeSpec(
                            SandboxProbeSpec.MOVED_SINK_DOWNSTREAM,
                            "",
                            "src/Q",
                            "sink/D",
                            "sink/D",
                            "",
                            "source_net",
                            "",
                            List.of("src/Q", "sink/D"),
                            false,
                            List.of("candidate_a")
                        );

                        SandboxProbeResolver.Resolution noopResolution =
                            SandboxProbeResolver.resolve(noop, movedSinkProbe, identities, true);
                        check(noopResolution.resolved(), "moved-sink probe should resolve in no-op");
                        check(
                            noopResolution.resolvedSourcePin().equals("src/Q"),
                            "no-op should keep original source driver"
                        );
                        check(
                            noopResolution.resolvedNetName().equals("source_net"),
                            "no-op should use moved sink original net"
                        );
                        check(
                            noopResolution.resolvedPathPins().equals(List.of("src/Q", "sink/D")),
                            "no-op exact path pins should stay original"
                        );

                        SandboxProbeResolver.Resolution editResolution =
                            SandboxProbeResolver.resolve(edit, movedSinkProbe, identities, false);
                        check(editResolution.resolved(), "moved-sink probe should resolve in edit");
                        check(
                            editResolution.resolvedSourcePin().equals("src_clone/Q"),
                            "edit should map original source to clone source"
                        );
                        check(
                            editResolution.resolvedNetName().equals("clone_net"),
                            "edit should use moved sink edited net"
                        );
                        check(
                            editResolution.resolvedPathPins().equals(List.of("src_clone/Q", "sink/D")),
                            "edit exact path pins should map through identity"
                        );

                        SandboxProbeSpec editOnly = SandboxProbeSpec.createdDriverPath(
                            "created_net",
                            "candidate_a"
                        );
                        SandboxProbeResolver.Resolution editOnlyNoop =
                            SandboxProbeResolver.resolve(noop, editOnly, identities, true);
                        check(
                            editOnlyNoop.status().equals(SandboxProbeResolver.STATUS_ABSENT_IN_NOOP_EDIT_ONLY),
                            "edit-only load probe should be absent in no-op, not unresolved"
                        );
                        SandboxProbeResolver.Resolution editOnlyEdit =
                            SandboxProbeResolver.resolve(edit, editOnly, identities, false);
                        check(editOnlyEdit.resolved(), "edit-only load probe should resolve in edited design");
                        check(
                            editOnlyEdit.resolvedNetName().equals("created_net"),
                            "edit-only load should keep created net in edit"
                        );

                        SandboxProbeSpec missing = SandboxProbeSpec.changedNetBranch(
                            "missing_net",
                            "candidate_a"
                        );
                        SandboxProbeResolver.Resolution missingNoop =
                            SandboxProbeResolver.resolve(noop, missing, identities, true);
                        check(
                            missingNoop.status().equals(SandboxProbeResolver.STATUS_UNRESOLVED),
                            "missing no-op probe should be unresolved with evidence"
                        );
                        check(
                            missingNoop.reason().contains("missing_net"),
                            "unresolved probe should preserve missing object reason"
                        );
                        SandboxProbeResolver.Resolution missingEdit =
                            SandboxProbeResolver.resolve(edit, missing, identities, false);
                        check(
                            missingEdit.status().equals(SandboxProbeResolver.STATUS_ABSENT_IN_EDIT_DELETED),
                            "missing edit probe should be marked absent/deleted in edit"
                        );
                        check(
                            missingEdit.toMap().get("reason").toString().contains("missing_net"),
                            "resolution map should expose unresolved reason"
                        );
                    }
                }
                """
            ),
            encoding="utf-8",
        )
        sandbox_root = Path("java/rw_worker/src/main/java/com/fpl26/rw/sandbox")
        context_root = Path("java/rw_worker/src/main/java/com/fpl26/rw/context")
        subprocess.run(
            [
                javac,
                "-cp",
                str(rapidwright_jar),
                "-d",
                str(classes),
                str(context_root / "WorkerCriticalPath.java"),
                str(context_root / "WorkerCriticalPathSegment.java"),
                str(sandbox_root / "SandboxPhysicalSnapshot.java"),
                str(sandbox_root / "SandboxPhysicalDiff.java"),
                str(sandbox_root / "SandboxProbeSpec.java"),
                str(sandbox_root / "SandboxEditIdentityMap.java"),
                str(sandbox_root / "SandboxProbeResolver.java"),
                str(harness),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            [
                java,
                "-cp",
                os.pathsep.join([str(classes), str(rapidwright_jar)]),
                "com.fpl26.rw.sandbox.SandboxProbeResolverHarness",
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    def test_sandbox_design_cache_obeys_memory_budget_only(self) -> None:
        javac = shutil.which("javac")
        java = shutil.which("java")
        if javac is None or java is None:
            self.skipTest("javac/java not available")
        try:
            rapidwright_jar = discover_rapidwright_jar()
        except Exception as exc:  # pragma: no cover - machine local dependency
            self.skipTest(f"RapidWright jar unavailable: {exc}")
        classes = self.root / "sandbox_design_cache_classes"
        classes.mkdir(parents=True)
        harness = self.root / "SandboxDesignCacheHarness.java"
        harness.write_text(
            textwrap.dedent(
                """
                package com.fpl26.rw.sandbox;

                import com.xilinx.rapidwright.design.Design;

                public final class SandboxDesignCacheHarness {
                    private static void check(boolean condition, String message) {
                        if (!condition) {
                            throw new AssertionError(message);
                        }
                    }

                    public static void main(String[] args) {
                        SandboxDesignCache disabled = new SandboxDesignCache(0);
                        Design disabledDesign = new Design("disabled", "xcvu3p-ffvc1517-2-e");
                        check(
                            !disabled.putIfRoom("a", disabledDesign, 1),
                            "budget zero should disable caching"
                        );
                        check(disabled.take("a") == null, "disabled cache should not store designs");

                        SandboxDesignCache cache = new SandboxDesignCache(2);
                        Design first = new Design("first", "xcvu3p-ffvc1517-2-e");
                        check(cache.putIfRoom("first", first, 1), "first design should fit");
                        check(cache.contains("first"), "cache should report stored design");
                        check(cache.take("first") == first, "take should return the cached design");
                        check(!cache.contains("first"), "take should consume the cached design");

                        Design tooLarge = new Design("too_large", "xcvu3p-ffvc1517-2-e");
                        check(
                            !cache.putIfRoom("too_large", tooLarge, 3),
                            "single design above budget should not be cached"
                        );
                        check(
                            cache.toMap().get("memory_budget_mb").equals(2L),
                            "cache evidence should expose budget"
                        );
                        check(
                            cache.toMap().get("store_hit_count").equals(1),
                            "cache evidence should expose store hits"
                        );
                        check(
                            cache.toMap().get("take_hit_count").equals(1),
                            "cache evidence should expose take hits"
                        );
                    }
                }
                """
            ),
            encoding="utf-8",
        )
        sandbox_root = Path("java/rw_worker/src/main/java/com/fpl26/rw/sandbox")
        subprocess.run(
            [
                javac,
                "-cp",
                str(rapidwright_jar),
                "-d",
                str(classes),
                str(sandbox_root / "SandboxPhysicalSnapshot.java"),
                str(sandbox_root / "SandboxDesignCache.java"),
                str(harness),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            [
                java,
                "-cp",
                os.pathsep.join([str(classes), str(rapidwright_jar)]),
                "com.fpl26.rw.sandbox.SandboxDesignCacheHarness",
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    def test_sandbox_runner_is_prepare_diff_then_shared_union_timing(self) -> None:
        sandbox_root = Path("java/rw_worker/src/main/java/com/fpl26/rw/sandbox")
        runner_source = (sandbox_root / "SandboxRunner.java").read_text(encoding="utf-8")
        worker_source = (sandbox_root / "SandboxWorker.java").read_text(encoding="utf-8")
        preparation_source = (sandbox_root / "SandboxCandidatePreparation.java").read_text(
            encoding="utf-8"
        )

        self.assertIn("prepare_diff_then_shared_union_timing_v1", runner_source)
        self.assertIn("snapshotOriginal(request.originalDcp())", runner_source)
        self.assertIn("prepareCandidates(", runner_source)
        self.assertIn("SandboxPhysicalDiff.between", worker_source)
        self.assertIn("SandboxProbeUnionBuilder.build", runner_source)
        self.assertIn("MeasurementJob.noop", runner_source)
        self.assertIn("measurementJobCount = Math.max(1, editJobs.size() + 1)", runner_source)
        self.assertIn("measurementJobs.size()", runner_source)
        self.assertIn("measurePreparedCandidate", runner_source)
        self.assertIn("preparation.toFailedMeasurement()", worker_source)
        self.assertIn("runEdit(\n                originalDcp", worker_source)
        self.assertIn("cachedDesignStored", preparation_source)

    def test_normalized_params_are_deterministic_explicit_cap_profiles(self) -> None:
        small = normalize_clustered_replication_params(
            action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
            params={
                **_base_params(),
                "allowed_replication_types": list(reversed(SUPPORTED_REPLICATION_TYPES)),
            },
        )
        medium = normalize_clustered_replication_params(
            action_id=ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            params=_medium_params(),
        )

        self.assertEqual(small.allowed_replication_types, SUPPORTED_REPLICATION_TYPES)
        self.assertEqual(medium.allowed_replication_types, SUPPORTED_REPLICATION_TYPES)
        self.assertEqual(small.planner_algorithm, CLUSTERED_REPLICATION_PLANNER_ALGORITHM)
        self.assertEqual(medium.planner_algorithm, CLUSTERED_REPLICATION_PLANNER_ALGORITHM)
        self.assertEqual(small.cluster_policy, medium.cluster_policy)
        self.assertEqual(small.repair_mode, medium.repair_mode)
        self.assertTrue(small.timing_estimate_enabled)
        self.assertFalse(small.timing_estimate_use_for_pruning)
        self.assertEqual(small.timing_estimate_geometry_slack_ratio, 0.10)
        self.assertFalse(small.clustered_sandbox_enabled)
        self.assertEqual(small.clustered_sandbox_worker_count, 1)
        self.assertEqual(small.clustered_sandbox_global_candidate_cap, 5)
        self.assertEqual(small.clustered_sandbox_design_cache_memory_mb, 0)
        self.assertEqual(small.clustered_sandbox_close_relief_ratio, 0.90)
        self.assertEqual(small.clustered_sandbox_safer_destination_relief_ratio, 0.75)
        self.assertEqual(small.lut_min_moved_sink_fraction, 0.05)
        self.assertEqual(small.lut_min_moved_sinks_per_replica, 2)
        self.assertEqual(small.lut_boundary_benefit_gate_mode, "timing_prune_only")
        self.assertEqual(small.ff_green_fanout_threshold, 4)
        self.assertEqual(small.ff_model_eligible_min_fanout, 2)
        self.assertEqual(small.ff_large_fanout_benefit_gate_mode, "timing_prune_only")
        self.assertEqual(small.ff_placement_frontier_cap_per_partition, 4)
        self.assertEqual(small.short_cone_benefit_gate_mode, "timing_prune_only")
        self.assertEqual(small.short_cone_min_marginal_benefit_per_replica, 0.01)
        self.assertEqual(small.timing_estimate_pruning_mode, "strong_only")
        self.assertTrue(small.load_relief_path_impact_enabled)
        self.assertEqual(small.load_relief_min_route_span_reduction, 0.02)
        self.assertEqual(small.load_relief_min_fanout_drop, 1)
        self.assertEqual(small.load_relief_min_moved_branch_outlier_score, 0.20)
        self.assertFalse(small.load_relief_requires_timing_model)
        self.assertFalse(small.short_cone_model_positive_cap_bump_enabled)
        self.assertEqual(small.short_cone_model_positive_cap_bump_max_extra_replicas, 1)
        self.assertEqual(small.short_cone_model_positive_cap_bump_min_benefit_ps, 50.0)
        self.assertEqual(small.short_cone_model_positive_cap_bump_max_candidates, 1)
        self.assertIn("timing_estimate_enabled", small.to_action_params())
        self.assertIn("lut_min_moved_sink_fraction", small.to_action_params())
        self.assertIn("timing_estimate_pruning_mode", small.to_action_params())
        self.assertIn("load_relief_path_impact_enabled", small.to_action_params())
        self.assertIn("short_cone_model_positive_cap_bump_enabled", small.to_action_params())
        self.assertIn("clustered_sandbox_enabled", small.to_action_params())
        self.assertIn("clustered_sandbox_design_cache_memory_mb", small.to_action_params())
        for old_key in (
            "timing_estimate_max_candidates",
            "timing_estimate_use_for_ranking",
            "cross_tactic_incomplete_timing_fallback_penalty",
            "cross_tactic_model_eligible_rank_penalty",
            "cross_tactic_changed_cell_rank_penalty",
            "cross_tactic_changed_net_rank_penalty",
            "equivalent_driver_post_rewire_" + "sandbox_enabled",
        ):
            self.assertNotIn(old_key, small.to_action_params())
        self.assertIn("timing_estimate_enabled", small.selected_planner_caps())
        self.assertLessEqual(small.max_replicas, medium.max_replicas)
        self.assertLessEqual(small.max_sink_groups, medium.max_sink_groups)
        self.assertEqual(small.clustered_sandbox_global_candidate_cap, 5)
        self.assertEqual(medium.clustered_sandbox_global_candidate_cap, 5)

    def test_param_normalization_clamps_profile_hard_caps(self) -> None:
        params = {
            **_base_params(),
            "max_candidate_objects": 999,
            "max_paths_scanned": 999,
            "max_candidate_sinks": 999,
            "max_sink_groups": 999,
            "max_replicas": 999,
            "max_cone_cells": 999,
            "max_cone_depth": 999,
            "max_changed_cells": 999,
            "max_changed_nets": 999,
            "placement_search_radius_tiles": 999,
            "timeout_sec": 999,
            "clustered_sandbox_worker_count": 999,
            "clustered_sandbox_global_candidate_cap": 999,
        }

        small = normalize_clustered_replication_params(
            action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
            params=params,
        )
        medium = normalize_clustered_replication_params(
            action_id=ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            params=params,
        )

        self.assertEqual(small.max_replicas, 1)
        self.assertEqual(small.max_sink_groups, 2)
        self.assertEqual(small.timeout_sec, 240)
        self.assertEqual(small.clustered_sandbox_worker_count, 8)
        self.assertEqual(small.clustered_sandbox_global_candidate_cap, 5)
        self.assertEqual(medium.max_replicas, 32)
        self.assertEqual(medium.max_sink_groups, 33)
        self.assertEqual(medium.timeout_sec, 420)
        self.assertEqual(medium.clustered_sandbox_worker_count, 8)
        self.assertEqual(medium.clustered_sandbox_global_candidate_cap, 5)
        self.assertIn("max_replicas_capped", small.cap_reason_tags())
        self.assertIn("timeout_sec_capped", medium.cap_reason_tags())
        self.assertIn("clustered_sandbox_worker_count_capped", small.cap_reason_tags())
        self.assertIn(
            "clustered_sandbox_global_candidate_cap_capped",
            small.cap_reason_tags(),
        )

    def test_sandbox_worker_count_can_request_bounded_parallelism(self) -> None:
        params = {**_base_params(), "clustered_sandbox_worker_count": 2}

        medium = normalize_clustered_replication_params(
            action_id=ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            params=params,
        )

        self.assertEqual(medium.clustered_sandbox_worker_count, 2)
        self.assertNotIn(
            "clustered_sandbox_worker_count_capped",
            medium.cap_reason_tags(),
        )

        six_worker_params = {**_base_params(), "clustered_sandbox_worker_count": 6}
        six_worker_medium = normalize_clustered_replication_params(
            action_id=ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            params=six_worker_params,
        )

        self.assertEqual(six_worker_medium.clustered_sandbox_worker_count, 6)
        self.assertNotIn(
            "clustered_sandbox_worker_count_capped",
            six_worker_medium.cap_reason_tags(),
        )

        eight_worker_params = {**_base_params(), "clustered_sandbox_worker_count": 8}
        eight_worker_medium = normalize_clustered_replication_params(
            action_id=ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            params=eight_worker_params,
        )

        self.assertEqual(eight_worker_medium.clustered_sandbox_worker_count, 8)
        self.assertNotIn(
            "clustered_sandbox_worker_count_capped",
            eight_worker_medium.cap_reason_tags(),
        )

    def test_invalid_params_fail_closed(self) -> None:
        with self.assertRaisesRegex(ValueError, "unsupported_replication_type"):
            normalize_clustered_replication_params(
                action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
                params={**_base_params(), "allowed_replication_types": ["unknown"]},
            )
        with self.assertRaisesRegex(ValueError, "unsupported_replication_param"):
            normalize_clustered_replication_params(
                action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
                params={**_base_params(), "hidden_knob": 1},
            )
        for old_key, old_value in (
            ("timing_estimate_max_candidates", 4),
            ("timing_estimate_use_for_ranking", True),
            ("cross_tactic_incomplete_timing_fallback_penalty", 0.15),
            ("cross_tactic_model_eligible_rank_penalty", 0.02),
            ("cross_tactic_changed_cell_rank_penalty", 0.0),
            ("cross_tactic_changed_net_rank_penalty", 0.0),
            ("equivalent_driver_post_rewire_" + "sandbox_enabled", True),
        ):
            with self.assertRaisesRegex(ValueError, "unsupported_replication_param"):
                normalize_clustered_replication_params(
                    action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
                    params={**_base_params(), old_key: old_value},
                )
        with self.assertRaisesRegex(ValueError, "invalid_replication_limit"):
            normalize_clustered_replication_params(
                action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
                params={**_base_params(), "max_replicas": 0},
            )
        with self.assertRaisesRegex(ValueError, "unsupported_replication_param"):
            normalize_clustered_replication_params(
                action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
                params={**_base_params(), "lut_boundary_benefit_gate_mode": "surprise"},
            )
        with self.assertRaisesRegex(ValueError, "invalid_replication_limit"):
            normalize_clustered_replication_params(
                action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
                params={
                    **_base_params(),
                    "ff_model_eligible_min_fanout": 5,
                    "ff_green_fanout_threshold": 4,
                },
            )

    def test_plan_request_requires_source_identity_and_fresh_paths(self) -> None:
        request = build_clustered_replication_plan_request(
            action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
            params=_base_params(),
            preset_ref=ActionId.REPLICATE_CLUSTERED_SMALL.value,
            critical_paths=(
                _path(index=2, slack=-0.1, net="late"),
                _path(index=1, slack=-0.4, net="worst"),
            ),
            source_checkpoint_identity=_identity(),
            snapshot={"fanout_cluster_score_max": 0.9},
        )

        self.assertEqual(request["planner_algorithm"], CLUSTERED_REPLICATION_PLANNER_ALGORITHM)
        self.assertEqual(request["source_checkpoint_identity"]["byte_count"], 12)
        self.assertEqual(
            [item["path_index"] for item in request["contest_critical_paths"]],
            [1, 2],
        )
        self.assertEqual(request["feature_snapshot"]["fanout_cluster_score_max"], 0.9)

        with self.assertRaisesRegex(ValueError, SOURCE_CHECKPOINT_IDENTITY_REQUIRED):
            build_clustered_replication_plan_request(
                action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
                params=_base_params(),
                preset_ref=None,
                critical_paths=(_path(index=1, slack=-0.1, net="n1"),),
                source_checkpoint_identity=None,
            )
        with self.assertRaisesRegex(ValueError, EMPTY_REPLICATION_TIMING_EVIDENCE):
            build_clustered_replication_plan_request(
                action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
                params=_base_params(),
                preset_ref=None,
                critical_paths=(),
                source_checkpoint_identity=_identity(),
            )

    def test_plan_and_scope_digests_are_stable_and_scope_relevant(self) -> None:
        plan = _plan()
        equivalent = _plan(
            selected_object={
                "source_net": "hot_net",
                "logical_name": "u_src_reg",
                "source_object_kind": "ff",
                "driver_pin": "u_src_reg/Q",
            }
        )
        changed_identity = _plan(
            source_checkpoint_identity={
                "path": "other.dcp",
                "byte_count": 12,
                "sha256": "a" * 64,
            }
        )
        changed_partition = _plan(
            partition_evidence={
                "original_sink_pins": ["a/D", "b/D"],
                "sink_partition": {"original": ["b/D"], "replica_0": ["a/D"]},
            }
        )

        self.assertEqual(clustered_replication_plan_digest(plan), equivalent.plan_digest())
        self.assertEqual(
            clustered_replication_plan_payload_digest(plan.to_worker_plan()),
            plan.plan_digest(),
        )
        self.assertEqual(
            client_plan_payload_digest(plan.to_worker_plan()),
            plan.plan_digest(),
        )
        self.assertEqual(clustered_replication_scope_digest(plan), equivalent.scope_digest())
        self.assertNotEqual(plan.scope_digest(), changed_identity.scope_digest())
        self.assertNotEqual(plan.scope_digest(), changed_partition.scope_digest())
        self.assertTrue(plan.plan_digest().startswith("replication-plan-sha256:"))
        self.assertTrue(plan.scope_digest().startswith("replication-scope-sha256:"))

        scope = plan.scope_data()
        self.assertEqual(scope["selected_object"]["logical_name"], "u_src_reg")
        self.assertEqual(scope["replication_type"], FF_DRIVER_FANOUT_REPLICATION)
        self.assertEqual(scope["partition_evidence"]["sink_partition"]["replica_0"], ["b/D"])
        self.assertEqual(scope["source_checkpoint_identity"]["sha256"], "a" * 64)

    def test_plan_enforces_selected_values_within_caps(self) -> None:
        with self.assertRaisesRegex(ValueError, PLAN_OVER_CAP):
            _plan(selected_replica_count=2)

    def test_equivalent_driver_plan_allows_zero_replicas(self) -> None:
        plan = _plan(
            selected_object={
                "source_object_kind": "equivalent_driver",
                "logical_name": "u_src_lut",
                "source_cell": "u_src_lut",
                "source_net": "hot_net",
                "driver_pin": "u_src_lut/O",
                "alternative_driver": "u_alt_lut",
                "alternative_net": "alt_hot_net",
                "alternative_driver_pin": "u_alt_lut/O",
            },
            replication_type=EQUIVALENT_DRIVER_REWIRE,
            selected_replica_count=0,
            placement_targets=(),
        )

        self.assertEqual(plan.selected_replica_count, 0)
        self.assertEqual(plan.to_worker_plan()["placement_targets"], [])

    def test_equivalent_driver_plan_rejects_positive_replica_count(self) -> None:
        with self.assertRaisesRegex(ValueError, PLAN_OVER_CAP):
            _plan_for_replication_type(
                EQUIVALENT_DRIVER_REWIRE,
                selected_replica_count=1,
            )

    def test_medium_plan_may_keep_single_short_cone_replica_when_evidence_is_narrow(self) -> None:
        params = normalize_clustered_replication_params(
            action_id="replicate.clustered.medium",
            params=_medium_params(),
        )

        plan = _plan(
            action_id="replicate.clustered.medium",
            normalized_params=params,
            selected_object={
                "source_object_kind": "short_cone",
                "logical_name": "u_cone_root",
                "source_cell": "u_cone_root",
                "source_net": "hot_net",
                "driver_pin": "u_cone_root/O",
                "cone_root": "u_cone_root",
                "cone_cell_count": 1,
                "cone_depth": 1,
            },
            replication_type=SHORT_CONE_REPLICATION,
            selected_replica_count=1,
            placement_targets=(
                {
                    "replica_id": "replica_0",
                    "cone_copy_id": "replica_0",
                    "cone_cell_id": "cone_cell_0",
                    "source_cell": "u_cone_root",
                    "site": "SLICE_X10Y20",
                    "bel": "A6LUT",
                },
            ),
            reason_tags=("short_cone_clone_candidate", "timing_region_balanced_v1"),
        )

        self.assertEqual(params.max_replicas, 18)
        self.assertEqual(params.max_sink_groups, 19)
        self.assertEqual(plan.selected_replica_count, 1)
        self.assertEqual(plan.to_worker_plan()["replication_type"], SHORT_CONE_REPLICATION)

    def test_multicell_short_cone_plan_passes_within_selected_caps(self) -> None:
        plan = _plan_for_replication_type(
            SHORT_CONE_REPLICATION,
            selected_object={
                "source_object_kind": "short_cone",
                "logical_name": "top/cone_root",
                "source_cell": "top/cone_root",
                "source_net": "top/cone_root/fanout_net",
                "driver_pin": "top/cone_root/O",
                "cone_root": "top/cone_root",
                "cone_cell_count": 2,
                "cone_depth": 2,
                "cone_cells": ["top/cone_mid", "top/cone_root"],
            },
            placement_targets=(
                {
                    "replica_id": "replica_0",
                    "cone_copy_id": "replica_0",
                    "cone_cell_id": "cone_cell_0",
                    "source_cell": "top/cone_mid",
                    "site": "SLICE_X10Y20",
                    "bel": "A6LUT",
                },
                {
                    "replica_id": "replica_0",
                    "cone_copy_id": "replica_0",
                    "cone_cell_id": "cone_cell_1",
                    "source_cell": "top/cone_root",
                    "site": "SLICE_X10Y21",
                    "bel": "B6LUT",
                },
            ),
        )

        worker_plan = plan.to_worker_plan()

        self.assertEqual(worker_plan["selected_object"]["cone_cell_count"], 2)
        self.assertEqual(worker_plan["selected_object"]["cone_depth"], 2)
        self.assertEqual(
            worker_plan["selected_object"]["cone_cells"],
            ["top/cone_mid", "top/cone_root"],
        )
        self.assertEqual(worker_plan["placement_targets"][0]["cone_copy_id"], "replica_0")
        self.assertEqual(worker_plan["placement_targets"][0]["cone_cell_id"], "cone_cell_0")

        two_copy_plan = _plan_for_replication_type(
            SHORT_CONE_REPLICATION,
            action_id=ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            preset_ref=ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            normalized_params=normalize_clustered_replication_params(
                action_id=ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
                params=_medium_params(),
            ),
            selected_replica_count=2,
            selected_object={
                "source_object_kind": "short_cone",
                "logical_name": "top/cone_root",
                "source_cell": "top/cone_root",
                "source_net": "top/cone_root/fanout_net",
                "driver_pin": "top/cone_root/O",
                "cone_root": "top/cone_root",
                "cone_cell_count": 2,
                "cone_depth": 2,
                "cone_cells": ["top/cone_mid", "top/cone_root"],
            },
            placement_targets=(
                {
                    "replica_id": "replica_0",
                    "cone_copy_id": "replica_0",
                    "cone_cell_id": "cone_cell_0",
                    "source_cell": "top/cone_mid",
                    "site": "SLICE_X10Y20",
                    "bel": "A6LUT",
                },
                {
                    "replica_id": "replica_0",
                    "cone_copy_id": "replica_0",
                    "cone_cell_id": "cone_cell_1",
                    "source_cell": "top/cone_root",
                    "site": "SLICE_X10Y21",
                    "bel": "B6LUT",
                },
                {
                    "replica_id": "replica_1",
                    "cone_copy_id": "replica_1",
                    "cone_cell_id": "cone_cell_0",
                    "source_cell": "top/cone_mid",
                    "site": "SLICE_X11Y20",
                    "bel": "A6LUT",
                },
                {
                    "replica_id": "replica_1",
                    "cone_copy_id": "replica_1",
                    "cone_cell_id": "cone_cell_1",
                    "source_cell": "top/cone_root",
                    "site": "SLICE_X11Y21",
                    "bel": "B6LUT",
                },
            ),
        )

        two_copy_worker_plan = two_copy_plan.to_worker_plan()
        self.assertEqual(len(two_copy_worker_plan["placement_targets"]), 4)
        self.assertEqual(
            {
                (
                    target["replica_id"],
                    target["cone_copy_id"],
                    target["cone_cell_id"],
                    target["source_cell"],
                )
                for target in two_copy_worker_plan["placement_targets"]
            },
            {
                ("replica_0", "replica_0", "cone_cell_0", "top/cone_mid"),
                ("replica_0", "replica_0", "cone_cell_1", "top/cone_root"),
                ("replica_1", "replica_1", "cone_cell_0", "top/cone_mid"),
                ("replica_1", "replica_1", "cone_cell_1", "top/cone_root"),
            },
        )

    def test_multicell_short_cone_plan_requires_target_per_cone_cell(self) -> None:
        selected_object = {
            "source_object_kind": "short_cone",
            "logical_name": "top/cone_root",
            "source_cell": "top/cone_root",
            "source_net": "top/cone_root/fanout_net",
            "driver_pin": "top/cone_root/O",
            "cone_root": "top/cone_root",
            "cone_cell_count": 2,
            "cone_depth": 2,
            "cone_cells": ["top/cone_mid", "top/cone_root"],
        }
        with self.assertRaisesRegex(ValueError, EMPTY_REPLICATION_PLAN):
            _plan_for_replication_type(
                SHORT_CONE_REPLICATION,
                selected_object=selected_object,
                placement_targets=(
                    {
                        "replica_id": "replica_0",
                        "cone_copy_id": "replica_0",
                        "cone_cell_id": "cone_cell_0",
                        "source_cell": "top/cone_mid",
                        "site": "SLICE_X10Y20",
                        "bel": "A6LUT",
                    },
                ),
            )

        with self.assertRaisesRegex(ValueError, EMPTY_REPLICATION_PLAN):
            _plan_for_replication_type(
                SHORT_CONE_REPLICATION,
                action_id=ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
                preset_ref=ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
                normalized_params=normalize_clustered_replication_params(
                    action_id=ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
                    params=_medium_params(),
                ),
                selected_replica_count=2,
                selected_object=selected_object,
                placement_targets=(
                    {
                        "replica_id": "replica_0",
                        "cone_copy_id": "replica_0",
                        "cone_cell_id": "cone_cell_0",
                        "source_cell": "top/cone_mid",
                        "site": "SLICE_X10Y20",
                        "bel": "A6LUT",
                    },
                    {
                        "replica_id": "replica_0",
                        "cone_copy_id": "replica_0",
                        "cone_cell_id": "cone_cell_1",
                        "source_cell": "top/cone_root",
                        "site": "SLICE_X10Y21",
                        "bel": "B6LUT",
                    },
                    {
                        "replica_id": "replica_1",
                        "cone_copy_id": "replica_1",
                        "cone_cell_id": "cone_cell_0",
                        "source_cell": "top/cone_mid",
                        "site": "SLICE_X11Y20",
                        "bel": "A6LUT",
                    },
                ),
            )

        with self.assertRaisesRegex(ValueError, EMPTY_REPLICATION_PLAN):
            _plan_for_replication_type(
                SHORT_CONE_REPLICATION,
                selected_object=selected_object,
                placement_targets=(
                    {
                        "replica_id": "replica_0",
                        "cone_copy_id": "replica_0",
                        "cone_cell_id": "cone_cell_0",
                        "source_cell": "top/cone_mid",
                        "site": "SLICE_X10Y20",
                        "bel": "A6LUT",
                    },
                    {
                        "replica_id": "replica_0",
                        "cone_copy_id": "replica_0",
                        "cone_cell_id": "cone_cell_1",
                        "source_cell": "top/unrelated",
                        "site": "SLICE_X10Y21",
                        "bel": "B6LUT",
                    },
                ),
            )

    def test_short_cone_plan_requires_bounded_cone_fields(self) -> None:
        with self.assertRaisesRegex(ValueError, EMPTY_REPLICATION_PLAN):
            _plan(
                selected_object={
                    "source_object_kind": "short_cone",
                    "logical_name": "u_cone_root",
                    "source_cell": "u_cone_root",
                    "source_net": "hot_net",
                    "driver_pin": "u_cone_root/O",
                },
                replication_type=SHORT_CONE_REPLICATION,
                selected_replica_count=1,
            )

        with self.assertRaisesRegex(ValueError, PLAN_OVER_CAP):
            _plan_for_replication_type(
                SHORT_CONE_REPLICATION,
                selected_object={
                    "source_object_kind": "short_cone",
                    "logical_name": "top/cone_root",
                    "source_cell": "top/cone_root",
                    "source_net": "top/cone_root/fanout_net",
                    "driver_pin": "top/cone_root/O",
                    "cone_root": "top/cone_root",
                    "cone_cell_count": 99,
                    "cone_depth": 1,
                },
            )

    def test_direct_ff_driver_recipe_repairs_candidate_and_writes_certificate(self) -> None:
        source = self.root / "best.dcp"
        source.write_text("source checkpoint", encoding="utf-8")
        candidate = self.root / "scratch.dcp"
        store = CandidateStore(
            self.root / "artifacts",
            benchmark_id="bench",
            run_id="run",
        )
        request = _recipe_request(
            source=source,
            candidate=candidate,
            rw_worker=_FakeReplicationWorker(source=source, candidate=candidate),
            vivado_session=_FakeVivadoSession(),
        )

        result = ClusteredReplicationRecipe().execute_direct(
            request,
            certificate_store=store,
        )

        self.assertTrue(result.mutated)
        self.assertIsNone(result.failure_reason_code)
        self.assertIsNotNone(result.replication_certificate_artifact_path)
        self.assertTrue(result.replication_certificate_artifact_path.is_file())
        self.assertEqual(
            result.replication_certificate["candidate_checkpoint_identity"]["sha256"],
            fingerprint_checkpoint(candidate).sha256,
        )
        self.assertEqual(
            result.vivado_repair["route_clean_validation"],
            "immediate_report_route_status",
        )

    def test_direct_ff_driver_recipe_syncs_vivado_replica_placement_before_repair(self) -> None:
        source = self.root / "best.dcp"
        source.write_text("source checkpoint", encoding="utf-8")
        candidate = self.root / "scratch.dcp"
        placement = {
            "method": "planned_vs_fanout_optimization_actual_placement_v1",
            "replicas": [
                {
                    "replica_cell": "top/u_clone",
                    "planned_site": "SLICE_X1Y2",
                    "planned_bel": "AFF",
                    "actual_site": "SLICE_X1Y2",
                    "actual_bel": "AFF",
                }
            ],
        }
        worker = _FakeReplicationWorker(
            source=source,
            candidate=candidate,
            placement_intent_evidence=placement,
        )
        vivado = _FakeVivadoSession()
        request = _recipe_request(
            source=source,
            candidate=candidate,
            rw_worker=worker,
            vivado_session=vivado,
        )

        result = ClusteredReplicationRecipe().execute_direct(
            request,
            certificate_store=CandidateStore(
                self.root / "artifacts",
                benchmark_id="bench",
                run_id="placement_sync",
            ),
        )

        self.assertTrue(result.mutated)
        self.assertEqual(vivado.events[:3], ["open", "sync_placements", "repair"])
        self.assertEqual(vivado.synced_placements[0][0]["replica_cell"], "top/u_clone")
        sync = result.replication_certificate["worker_evidence"]["proof_stages"][
            "physical_repair"
        ]["vivado_replica_placement_sync"]
        self.assertEqual(sync["status"], "ok")
        self.assertEqual(
            result.vivado_repair["replica_placement_sync"]["replicas"][0]["actual_site"],
            "SLICE_X1Y2",
        )

    def test_direct_lut_and_equivalent_driver_recipe_preserve_variant_certificate_method(self) -> None:
        for replication_type, expected_method in (
            (LUT_CELL_REPLICATION, "lut_cell_clone_v1"),
            (EQUIVALENT_DRIVER_REWIRE, "equivalent_driver_rewire_v1"),
        ):
            with self.subTest(replication_type=replication_type):
                source = self.root / f"best_{replication_type}.dcp"
                source.write_text("source checkpoint", encoding="utf-8")
                candidate = self.root / f"scratch_{replication_type}.dcp"
                store = CandidateStore(
                    self.root / "artifacts",
                    benchmark_id="bench",
                    run_id=replication_type,
                )
                worker = _FakeReplicationWorker(
                    source=source,
                    candidate=candidate,
                    replication_type=replication_type,
                )
                request = _recipe_request(
                    source=source,
                    candidate=candidate,
                    rw_worker=worker,
                    vivado_session=_FakeVivadoSession(),
                )

                result = ClusteredReplicationRecipe().execute_direct(
                    request,
                    certificate_store=store,
                )

                self.assertTrue(result.mutated)
                self.assertEqual(result.replication_certificate["replication_type"], replication_type)
                self.assertEqual(
                    result.replication_certificate["worker_evidence"]["method"],
                    expected_method,
                )
                self.assertTrue(result.replication_certificate_artifact_path.is_file())

    def test_direct_ff_driver_recipe_fails_closed_for_worker_and_repair_errors(self) -> None:
        cases = (
            (
                "apply_worker_failure",
                _FakeReplicationWorker(
                    source=self.root / "best.dcp",
                    candidate=self.root / "scratch.dcp",
                    apply_result={
                        "status": "error",
                        "rejection_reason": RW_REPLICATION_APPLY_FAILED,
                    },
                ),
                _FakeVivadoSession(),
                None,
                RW_REPLICATION_APPLY_FAILED,
            ),
            (
                "candidate_identity_mismatch",
                _FakeReplicationWorker(
                    source=self.root / "best.dcp",
                    candidate=self.root / "scratch.dcp",
                    wrong_candidate_identity=True,
                ),
                _FakeVivadoSession(),
                None,
                CANDIDATE_CHECKPOINT_IDENTITY_MISMATCH,
            ),
            (
                "vivado_open_failure",
                _FakeReplicationWorker(
                    source=self.root / "best.dcp",
                    candidate=self.root / "scratch.dcp",
                ),
                _FakeVivadoSession(fail_at="open"),
                None,
                VIVADO_CANDIDATE_OPEN_FAILED,
            ),
            (
                "route_repair_failure",
                _FakeReplicationWorker(
                    source=self.root / "best.dcp",
                    candidate=self.root / "scratch.dcp",
                ),
                _FakeVivadoSession(fail_at="repair"),
                None,
                VIVADO_REPAIR_FAILED,
            ),
            (
                "save_failure",
                _FakeReplicationWorker(
                    source=self.root / "best.dcp",
                    candidate=self.root / "scratch.dcp",
                ),
                _FakeVivadoSession(fail_at="save"),
                None,
                VIVADO_SAVE_FAILED,
            ),
            (
                "certificate_write_failure",
                _FakeReplicationWorker(
                    source=self.root / "best.dcp",
                    candidate=self.root / "scratch.dcp",
                ),
                _FakeVivadoSession(),
                _FailingCertificateStore(),
                REPLICATION_CERTIFICATE_WRITE_FAILED,
            ),
        )
        for name, worker, vivado, store, expected in cases:
            with self.subTest(name=name):
                source = self.root / "best.dcp"
                source.write_text("source checkpoint", encoding="utf-8")
                candidate = self.root / "scratch.dcp"
                request = _recipe_request(
                    source=source,
                    candidate=candidate,
                    rw_worker=worker,
                    vivado_session=vivado,
                )

                result = ClusteredReplicationRecipe().execute_direct(
                    request,
                    certificate_store=store or CandidateStore(
                        self.root / "artifacts",
                        benchmark_id="bench",
                        run_id=name,
                    ),
                )

                self.assertFalse(result.mutated)
                self.assertEqual(result.failure_reason_code, expected)
                if name in {
                    "apply_worker_failure",
                    "candidate_identity_mismatch",
                    "vivado_open_failure",
                    "route_repair_failure",
                    "save_failure",
                    "certificate_write_failure",
                }:
                    self.assertEqual(worker.reload_events, [source.resolve()])
                else:
                    self.assertEqual(worker.reload_events, [])
                if name in {
                    "vivado_open_failure",
                    "route_repair_failure",
                    "save_failure",
                    "certificate_write_failure",
                }:
                    self.assertEqual(vivado.open_events[-1], source.resolve())

    def test_direct_recipe_restores_rw_and_preserves_structured_apply_error_reason(self) -> None:
        source = self.root / "best.dcp"
        source.write_text("source checkpoint", encoding="utf-8")
        candidate = self.root / "scratch.dcp"
        worker = _FakeReplicationWorker(
            source=source,
            candidate=candidate,
            apply_result={
                "status": "error",
                "rejection_reason": "rapidwright_recovery_failed",
            },
        )
        request = _recipe_request(
            source=source,
            candidate=candidate,
            rw_worker=worker,
            vivado_session=_FakeVivadoSession(),
        )

        result = ClusteredReplicationRecipe().execute_direct(
            request,
            certificate_store=CandidateStore(
                self.root / "artifacts",
                benchmark_id="bench",
                run_id="structured_apply_error",
            ),
        )

        self.assertFalse(result.mutated)
        self.assertEqual(result.failure_reason_code, "rapidwright_recovery_failed")
        self.assertEqual(worker.reload_events, [source.resolve()])

    def test_direct_recipe_classifies_client_candidate_identity_error_and_restores_rw(self) -> None:
        source = self.root / "best.dcp"
        source.write_text("source checkpoint", encoding="utf-8")
        candidate = self.root / "scratch.dcp"
        worker = _FakeReplicationWorker(
            source=source,
            candidate=candidate,
            raise_client_error=RwWorkerClientError(
                "Clustered replication candidate_checkpoint_identity.sha256 mismatch"
            ),
            write_candidate_before_client_error=True,
        )
        vivado = _FakeVivadoSession()
        request = _recipe_request(
            source=source,
            candidate=candidate,
            rw_worker=worker,
            vivado_session=vivado,
        )

        result = ClusteredReplicationRecipe().execute_direct(
            request,
            certificate_store=CandidateStore(
                self.root / "artifacts",
                benchmark_id="bench",
                run_id="client_identity_error",
            ),
        )

        self.assertFalse(result.mutated)
        self.assertEqual(
            result.failure_reason_code,
            CANDIDATE_CHECKPOINT_IDENTITY_MISMATCH,
        )
        self.assertTrue(candidate.exists())
        self.assertEqual(worker.reload_events, [source.resolve()])
        self.assertEqual(vivado.open_events, [])

    def test_direct_recipe_classifies_client_apply_response_schema_error_and_restores_rw(self) -> None:
        source = self.root / "best.dcp"
        source.write_text("source checkpoint", encoding="utf-8")
        candidate = self.root / "scratch.dcp"
        worker = _FakeReplicationWorker(
            source=source,
            candidate=candidate,
            raise_client_error=RwWorkerClientError(
                "Clustered replication apply response replication_certificate failed schema validation"
            ),
            write_candidate_before_client_error=True,
        )
        request = _recipe_request(
            source=source,
            candidate=candidate,
            rw_worker=worker,
            vivado_session=_FakeVivadoSession(),
        )

        result = ClusteredReplicationRecipe().execute_direct(
            request,
            certificate_store=CandidateStore(
                self.root / "artifacts",
                benchmark_id="bench",
                run_id="client_schema_error",
            ),
        )

        self.assertFalse(result.mutated)
        self.assertEqual(result.failure_reason_code, RW_REPLICATION_APPLY_RESPONSE_INVALID)
        self.assertTrue(candidate.exists())
        self.assertEqual(worker.reload_events, [source.resolve()])

    def test_execute_planned_client_validation_error_leaves_cleanup_to_controller(self) -> None:
        source = self.root / "best.dcp"
        source.write_text("source checkpoint", encoding="utf-8")
        candidate = self.root / "scratch.dcp"
        worker = _FakeReplicationWorker(
            source=source,
            candidate=candidate,
            raise_client_error=RwWorkerClientError(
                "Clustered replication apply response status must be ok or error"
            ),
            write_candidate_before_client_error=True,
        )
        vivado = _FakeVivadoSession()
        request = _recipe_request(
            source=source,
            candidate=candidate,
            rw_worker=worker,
            vivado_session=vivado,
        )
        plan = _plan_for_replication_type(
            FF_DRIVER_FANOUT_REPLICATION,
            source_checkpoint_identity=fingerprint_checkpoint(source).to_dict(),
        ).to_worker_plan()

        result = ClusteredReplicationRecipe().execute_planned(
            request,
            replication_plan=plan,
            certificate_store=CandidateStore(
                self.root / "artifacts",
                benchmark_id="bench",
                run_id="client_cleanup_deferred",
            ),
            cleanup_on_failure=False,
        )

        self.assertFalse(result.mutated)
        self.assertEqual(result.failure_reason_code, RW_REPLICATION_APPLY_RESPONSE_INVALID)
        self.assertTrue(candidate.exists())
        self.assertEqual(worker.reload_events, [])
        self.assertEqual(vivado.open_events, [])

    def test_direct_recipe_raises_when_structured_apply_error_cleanup_fails(self) -> None:
        source = self.root / "best.dcp"
        source.write_text("source checkpoint", encoding="utf-8")
        candidate = self.root / "scratch.dcp"
        worker = _FakeReplicationWorker(
            source=source,
            candidate=candidate,
            apply_result={
                "status": "error",
                "rejection_reason": RW_REPLICATION_APPLY_FAILED,
            },
            fail_reload=True,
        )
        request = _recipe_request(
            source=source,
            candidate=candidate,
            rw_worker=worker,
            vivado_session=_FakeVivadoSession(),
        )

        with self.assertRaises(ClusteredReplicationCleanupError) as raised:
            ClusteredReplicationRecipe().execute_direct(
                request,
                certificate_store=CandidateStore(
                    self.root / "artifacts",
                    benchmark_id="bench",
                    run_id="structured_apply_cleanup_failure",
                ),
            )

        self.assertEqual(raised.exception.failure_reason_code, RW_REPLICATION_APPLY_FAILED)
        self.assertEqual(worker.reload_events, [source.resolve()])

    def test_direct_recipe_restores_both_engines_for_post_apply_vivado_failures(self) -> None:
        source = self.root / "best.dcp"
        source.write_text("source checkpoint", encoding="utf-8")
        candidate = self.root / "scratch.dcp"
        cases = (
            ("repair", VIVADO_REPAIR_FAILED),
            ("save", VIVADO_SAVE_FAILED),
            ("certificate", REPLICATION_CERTIFICATE_WRITE_FAILED),
        )
        for fail_at, expected in cases:
            with self.subTest(fail_at=fail_at):
                worker = _FakeReplicationWorker(source=source, candidate=candidate)
                vivado = _FakeVivadoSession(
                    fail_at=None if fail_at == "certificate" else fail_at
                )
                store = (
                    _FailingCertificateStore()
                    if fail_at == "certificate"
                    else CandidateStore(
                        self.root / "artifacts",
                        benchmark_id="bench",
                        run_id=f"restore_{fail_at}",
                    )
                )
                request = _recipe_request(
                    source=source,
                    candidate=candidate,
                    rw_worker=worker,
                    vivado_session=vivado,
                )

                result = ClusteredReplicationRecipe().execute_direct(
                    request,
                    certificate_store=store,
                )

                self.assertFalse(result.mutated)
                self.assertEqual(result.failure_reason_code, expected)
                self.assertEqual(worker.reload_events, [source.resolve()])
                self.assertEqual(vivado.open_events[0], candidate)
                self.assertEqual(vivado.open_events[-1], source.resolve())

    def test_direct_recipe_raises_when_post_apply_cleanup_fails(self) -> None:
        source = self.root / "best.dcp"
        source.write_text("source checkpoint", encoding="utf-8")
        candidate = self.root / "scratch.dcp"
        worker = _FakeReplicationWorker(
            source=source,
            candidate=candidate,
            fail_reload=True,
        )
        request = _recipe_request(
            source=source,
            candidate=candidate,
            rw_worker=worker,
            vivado_session=_FakeVivadoSession(fail_at="repair"),
        )

        with self.assertRaises(ClusteredReplicationCleanupError) as raised:
            ClusteredReplicationRecipe().execute_direct(
                request,
                certificate_store=CandidateStore(
                    self.root / "artifacts",
                    benchmark_id="bench",
                    run_id="cleanup_failure",
                ),
            )

        self.assertEqual(raised.exception.failure_reason_code, VIVADO_REPAIR_FAILED)

    def test_direct_recipe_raises_when_rw_cleanup_reload_identity_mismatches(self) -> None:
        source = self.root / "best.dcp"
        source.write_text("source checkpoint", encoding="utf-8")
        candidate = self.root / "scratch.dcp"
        worker = _FakeReplicationWorker(
            source=source,
            candidate=candidate,
            wrong_reload_identity=True,
        )
        request = _recipe_request(
            source=source,
            candidate=candidate,
            rw_worker=worker,
            vivado_session=_FakeVivadoSession(fail_at="repair"),
        )

        with self.assertRaises(ClusteredReplicationCleanupError) as raised:
            ClusteredReplicationRecipe().execute_direct(
                request,
                certificate_store=CandidateStore(
                    self.root / "artifacts",
                    benchmark_id="bench",
                    run_id="cleanup_identity_mismatch",
                ),
            )

        self.assertEqual(raised.exception.failure_reason_code, VIVADO_REPAIR_FAILED)
        self.assertIn("byte_count mismatch", str(raised.exception))

    def test_direct_recipe_raises_when_source_checkpoint_drifts_before_vivado_cleanup(self) -> None:
        source = self.root / "best.dcp"
        source.write_text("source checkpoint", encoding="utf-8")
        candidate = self.root / "scratch.dcp"
        worker = _FakeReplicationWorker(
            source=source,
            candidate=candidate,
            drift_source_on_reload=True,
        )
        request = _recipe_request(
            source=source,
            candidate=candidate,
            rw_worker=worker,
            vivado_session=_FakeVivadoSession(fail_at="repair"),
        )

        with self.assertRaises(ClusteredReplicationCleanupError) as raised:
            ClusteredReplicationRecipe().execute_direct(
                request,
                certificate_store=CandidateStore(
                    self.root / "artifacts",
                    benchmark_id="bench",
                    run_id="cleanup_source_drift",
                ),
            )

        self.assertEqual(raised.exception.failure_reason_code, VIVADO_REPAIR_FAILED)
        self.assertIn("identity changed", str(raised.exception))

    def test_direct_recipe_reloads_rw_when_apply_raises_after_worker_mutation(self) -> None:
        source = self.root / "best.dcp"
        source.write_text("source checkpoint", encoding="utf-8")
        candidate = self.root / "scratch.dcp"
        worker = _FakeReplicationWorker(
            source=source,
            candidate=candidate,
            raise_after_apply=True,
        )
        request = _recipe_request(
            source=source,
            candidate=candidate,
            rw_worker=worker,
            vivado_session=_FakeVivadoSession(),
        )

        result = ClusteredReplicationRecipe().execute_direct(
            request,
            certificate_store=CandidateStore(
                self.root / "artifacts",
                benchmark_id="bench",
                run_id="apply_exception_cleanup",
            ),
        )

        self.assertFalse(result.mutated)
        self.assertEqual(result.failure_reason_code, RW_REPLICATION_APPLY_FAILED)
        self.assertTrue(candidate.exists())
        self.assertEqual(worker.reload_events, [source.resolve()])


def _base_params() -> dict:
    return {
        "allowed_replication_types": list(SUPPORTED_REPLICATION_TYPES),
        "max_candidate_objects": 12,
        "max_paths_scanned": 12,
        "max_candidate_sinks": 48,
        "max_sink_groups": 2,
        "max_replicas": 1,
        "max_cone_cells": 4,
        "max_cone_depth": 2,
        "max_changed_cells": 6,
        "max_changed_nets": 8,
        "placement_search_radius_tiles": 12,
        "cluster_policy": "timing_region_balanced_v1",
        "only_use_empty_sites": True,
        "repair_mode": "targeted_nets_delay",
        "timeout_sec": 180,
        "timing_estimate_enabled": True,
        "timing_estimate_use_for_pruning": False,
        "timing_estimate_strong_unfavorable_margin_ps": 150.0,
        "timing_estimate_max_boundary_to_output_ratio": 1.5,
        "timing_estimate_geometry_slack_ratio": 0.10,
        "clustered_sandbox_enabled": False,
        "clustered_sandbox_worker_count": 1,
        "clustered_sandbox_global_candidate_cap": 5,
        "clustered_sandbox_design_cache_memory_mb": 0,
        "clustered_sandbox_close_relief_ratio": 0.90,
        "clustered_sandbox_safer_destination_relief_ratio": 0.75,
        "lut_min_moved_sink_fraction": 0.05,
        "lut_min_moved_sinks_per_replica": 2,
        "lut_boundary_benefit_gate_mode": "timing_prune_only",
        "ff_green_fanout_threshold": 4,
        "ff_model_eligible_min_fanout": 2,
        "ff_large_fanout_benefit_gate_mode": "timing_prune_only",
        "ff_placement_frontier_cap_per_partition": 4,
        "short_cone_benefit_gate_mode": "timing_prune_only",
        "short_cone_min_marginal_benefit_per_replica": 0.01,
        "timing_estimate_pruning_mode": "strong_only",
        "load_relief_path_impact_enabled": True,
        "load_relief_min_route_span_reduction": 0.02,
        "load_relief_min_fanout_drop": 1,
        "load_relief_min_moved_branch_outlier_score": 0.20,
        "load_relief_requires_timing_model": False,
        "short_cone_model_positive_cap_bump_enabled": False,
        "short_cone_model_positive_cap_bump_max_extra_replicas": 1,
        "short_cone_model_positive_cap_bump_min_benefit_ps": 50.0,
        "short_cone_model_positive_cap_bump_max_candidates": 1,
    }


def _medium_params() -> dict:
    return {
        **_base_params(),
        "max_candidate_objects": 32,
        "max_paths_scanned": 64,
        "max_candidate_sinks": 96,
        "max_sink_groups": 19,
        "max_replicas": 18,
        "max_cone_cells": 12,
        "max_cone_depth": 4,
        "max_changed_cells": 18,
        "max_changed_nets": 24,
        "placement_search_radius_tiles": 30,
        "timeout_sec": 300,
    }


def _plan(**overrides) -> ClusteredReplicationPlan:
    normalized = normalize_clustered_replication_params(
        action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
        params=_base_params(),
    )
    values = {
        "action_id": ActionId.REPLICATE_CLUSTERED_SMALL.value,
        "preset_ref": ActionId.REPLICATE_CLUSTERED_SMALL.value,
        "normalized_params": normalized,
        "source_checkpoint_identity": _identity(),
        "selected_object": {
            "source_object_kind": "ff",
            "logical_name": "u_src_reg",
            "source_net": "hot_net",
            "driver_pin": "u_src_reg/Q",
        },
        "replication_type": FF_DRIVER_FANOUT_REPLICATION,
        "sink_clusters": (
            {
                "cluster_id": "original",
                "sink_pins": ["a/D"],
                "region": "clock_region_X0Y0",
            },
            {
                "cluster_id": "replica_0",
                "sink_pins": ["b/D"],
                "region": "clock_region_X1Y0",
            },
        ),
        "selected_replica_count": 1,
        "placement_targets": (
            {
                "replica_id": "replica_0",
                "site": "SLICE_X10Y20",
                "bel": "AFF",
            },
        ),
        "partition_evidence": {
            "original_sink_pins": ["a/D", "b/D"],
            "sink_partition": {"original": ["a/D"], "replica_0": ["b/D"]},
        },
        "reason_tags": ("fanout_cluster", "sink_separability"),
    }
    values.update(overrides)
    return ClusteredReplicationPlan(**values)


def _plan_for_replication_type(replication_type: str, **overrides) -> ClusteredReplicationPlan:
    if replication_type == LUT_CELL_REPLICATION:
        overrides = {
            "selected_object": {
                "source_object_kind": "lut",
                "logical_name": "top/src_lut",
                "source_cell": "top/src_lut",
                "source_net": "top/src_lut/fanout_net",
                "driver_pin": "top/src_lut/O",
            },
            "replication_type": LUT_CELL_REPLICATION,
            "sink_clusters": (
                {"cluster_id": "original", "sink_pins": ["top/sink_a/D"]},
                {
                    "cluster_id": "replica_0",
                    "sink_pins": ["top/sink_b/D", "top/sink_c/D"],
                },
            ),
            "partition_evidence": {
                "original_sink_pins": [
                    "top/sink_a/D",
                    "top/sink_b/D",
                    "top/sink_c/D",
                ],
                "sink_partition": {
                    "original": ["top/sink_a/D"],
                    "replica_0": ["top/sink_b/D", "top/sink_c/D"],
                },
            },
            **overrides,
        }
    elif replication_type == EQUIVALENT_DRIVER_REWIRE:
        overrides = {
            "selected_object": {
                "source_object_kind": "equivalent_driver",
                "logical_name": "top/src_equiv",
                "source_cell": "top/src_equiv",
                "source_net": "top/src_equiv/fanout_net",
                "driver_pin": "top/src_equiv/O",
                "alternative_driver": "top/alt_equiv",
                "alternative_net": "top/alt_equiv/fanout_net",
                "alternative_driver_pin": "top/alt_equiv/O",
            },
            "replication_type": EQUIVALENT_DRIVER_REWIRE,
            "selected_replica_count": 0,
            "placement_targets": (),
            "sink_clusters": (
                {"cluster_id": "original", "sink_pins": ["top/sink_a/D"]},
                {
                    "cluster_id": "alternative",
                    "sink_pins": ["top/sink_b/D", "top/sink_c/D"],
                },
            ),
            "partition_evidence": {
                "original_sink_pins": [
                    "top/sink_a/D",
                    "top/sink_b/D",
                    "top/sink_c/D",
                ],
                "sink_partition": {
                    "original": ["top/sink_a/D"],
                    "alternative": ["top/sink_b/D", "top/sink_c/D"],
                },
            },
            **overrides,
        }
    elif replication_type == SHORT_CONE_REPLICATION:
        overrides = {
            "selected_object": {
                "source_object_kind": "short_cone",
                "logical_name": "top/cone_root",
                "source_cell": "top/cone_root",
                "source_net": "top/cone_root/fanout_net",
                "driver_pin": "top/cone_root/O",
                "cone_root": "top/cone_root",
                "cone_cell_count": 1,
                "cone_depth": 1,
            },
            "replication_type": SHORT_CONE_REPLICATION,
            "sink_clusters": (
                {"cluster_id": "original", "sink_pins": ["top/sink_a/D"]},
                {
                    "cluster_id": "replica_0",
                    "sink_pins": ["top/sink_b/D", "top/sink_c/D"],
                },
            ),
            "partition_evidence": {
                "original_sink_pins": [
                    "top/sink_a/D",
                    "top/sink_b/D",
                    "top/sink_c/D",
                ],
                "sink_partition": {
                    "original": ["top/sink_a/D"],
                    "replica_0": ["top/sink_b/D", "top/sink_c/D"],
                },
            },
            "placement_targets": (
                {
                    "replica_id": "replica_0",
                    "cone_copy_id": "replica_0",
                    "cone_cell_id": "cone_cell_0",
                    "source_cell": "top/cone_root",
                    "site": "SLICE_X10Y20",
                    "bel": "A6LUT",
                },
            ),
            "reason_tags": ("short_cone_clone_candidate", "timing_region_balanced_v1"),
            **overrides,
        }
    else:
        overrides = {"replication_type": replication_type, **overrides}
    return _plan(**overrides)


def _identity() -> dict:
    return {"path": "working_best.dcp", "byte_count": 12, "sha256": "a" * 64}


def _path(*, index: int, slack: float, net: str) -> ContestCriticalPath:
    return ContestCriticalPath(
        path_index=index,
        slack_ns=slack,
        requirement_ns=4.0,
        datapath_delay_ns=4.0 - slack,
        net_delay_ns=2.5,
        logic_delay_ns=1.5,
        logic_levels=3,
        group="clk_fpl26contest",
        startpoint_pin="src/C",
        endpoint_pin="dst/D",
        pins=("src/Q", "dst/D"),
        cells=("src", "dst"),
        nets=(net,),
        net_source_pins=("src/Q",),
        net_sink_pins=("dst/D",),
    )


def _recipe_request(
    *,
    source: Path,
    candidate: Path,
    rw_worker,
    vivado_session,
) -> RecipeExecutionRequest:
    return RecipeExecutionRequest(
        candidate_id="0001_replicate-clustered-small",
        iteration=1,
        catalog_entry=ActionCatalogEntry(
            action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
            params=_base_params(),
            estimated_runtime_sec=180,
            estimated_risk="high",
            required_equivalence_mode=EquivalenceMode.RECIPE_CERTIFICATE,
            implementation_phase=6,
            implementation_status=ImplementationStatus.NOT_IMPLEMENTED,
            preset_ref=ActionId.REPLICATE_CLUSTERED_SMALL.value,
        ),
        snapshot={},
        scratch_checkpoint_path=candidate,
        contest_clock="clk_fpl26contest",
        vivado_session=vivado_session,
        rw_worker=rw_worker,
        critical_paths=(_path(index=1, slack=-0.1, net="hot_net"),),
        source_checkpoint_identity=fingerprint_checkpoint(source).to_dict(),
    )


class _Response:
    def __init__(self, result):
        self.result = result


class _FakeReplicationWorker:
    def __init__(
        self,
        *,
        source: Path,
        candidate: Path,
        plan_result: dict | None = None,
        apply_result: dict | None = None,
        wrong_candidate_identity: bool = False,
        fail_reload: bool = False,
        raise_after_apply: bool = False,
        raise_client_error: RwWorkerClientError | None = None,
        write_candidate_before_client_error: bool = False,
        wrong_reload_identity: bool = False,
        drift_source_on_reload: bool = False,
        replication_type: str = FF_DRIVER_FANOUT_REPLICATION,
        placement_intent_evidence: dict | None = None,
    ) -> None:
        self.source = source
        self.candidate = candidate
        self.plan_result = plan_result
        self.apply_result = apply_result
        self.wrong_candidate_identity = wrong_candidate_identity
        self.fail_reload = fail_reload
        self.raise_after_apply = raise_after_apply
        self.raise_client_error = raise_client_error
        self.write_candidate_before_client_error = write_candidate_before_client_error
        self.wrong_reload_identity = wrong_reload_identity
        self.drift_source_on_reload = drift_source_on_reload
        self.replication_type = replication_type
        self.placement_intent_evidence = placement_intent_evidence
        self.reload_events: list[Path] = []

    def plan_clustered_replication(self, **kwargs):
        if self.plan_result is not None:
            return _Response(self.plan_result)
        plan = _plan_for_replication_type(
            self.replication_type,
            source_checkpoint_identity=fingerprint_checkpoint(self.source).to_dict(),
        ).to_worker_plan()
        return _Response({"status": "ok", "replication_plan": plan})

    def apply_clustered_replication(self, **kwargs):
        if self.apply_result is not None:
            return _Response(self.apply_result)
        if self.raise_client_error is not None:
            if self.write_candidate_before_client_error:
                self.candidate.write_text("rw candidate", encoding="utf-8")
            raise self.raise_client_error
        self.candidate.write_text("rw candidate", encoding="utf-8")
        if self.raise_after_apply:
            raise RuntimeError("client validation failed after worker mutation")
        plan = dict(kwargs["replication_plan"])
        certificate = replication_certificate(
            self.source,
            self.candidate,
            replication_type=self.replication_type,
            candidate_id=str(kwargs["candidate_id"]),
            iteration=int(kwargs["iteration"]),
            action_id=str(kwargs["action_id"]),
        )
        certificate["worker_evidence"]["plan_digest"] = str(kwargs["plan_digest"])
        refresh_digest(certificate)
        identity = fingerprint_checkpoint(self.candidate).to_dict()
        if self.wrong_candidate_identity:
            identity["sha256"] = "b" * 64
        response = {
                "status": "ok",
                "candidate_dcp_path": str(self.candidate),
                "source_checkpoint_identity": fingerprint_checkpoint(self.source).to_dict(),
                "candidate_checkpoint_identity": identity,
                "replication_plan": plan,
                "replication_certificate": certificate,
                "repair_scope": certificate["vivado_repair_scope"],
                "changed_objects": certificate["changed_objects"],
        }
        if self.placement_intent_evidence is not None:
            response["placement_intent_evidence"] = self.placement_intent_evidence
        return _Response(response)

    def reload_from(self, path):
        self.reload_events.append(Path(path))
        if self.fail_reload:
            raise RuntimeError("reload failed")
        self.source = Path(path)
        if self.drift_source_on_reload:
            self.source.write_text("drifted source checkpoint", encoding="utf-8")
        if self.wrong_reload_identity:
            return _Response(
                {
                    "status": "ok",
                    "path": str(Path(path).resolve()),
                    "byte_count": 999,
                    "sha256": "b" * 64,
                }
            )
        return _Response({"status": "ok"})


class _FakeVivadoSession:
    def __init__(
        self,
        *,
        fail_at: str | None = None,
        fail_cleanup_open: bool = False,
    ) -> None:
        self.fail_at = fail_at
        self.fail_cleanup_open = fail_cleanup_open
        self.events: list[str] = []
        self.open_events: list[Path] = []
        self.synced_placements: list[list[dict[str, object]]] = []

    def open_checkpoint(self, path):
        self.events.append("open")
        self.open_events.append(Path(path))
        if self.fail_cleanup_open and len(self.open_events) > 1:
            raise RuntimeError("cleanup open failed")
        if self.fail_at == "open" and len(self.open_events) == 1:
            raise RuntimeError("open failed")

    def run_route_repair(self, *, repair_mode, net_names=(), pin_names=(), timeout_sec):
        self.events.append("repair")
        if self.fail_at == "repair":
            raise RuntimeError("repair failed")

    def sync_replica_placements(self, replica_placements, *, timeout_sec):
        self.events.append("sync_placements")
        if self.fail_at == "sync_placements":
            raise RuntimeError("sync failed")
        placements = [dict(item) for item in replica_placements]
        self.synced_placements.append(placements)
        return {
            "method": "vivado_set_property_loc_bel_v1",
            "status": "ok",
            "replicas": placements,
        }

    def save_checkpoint(self, path):
        self.events.append("save")
        if self.fail_at == "save":
            raise RuntimeError("save failed")
        Path(path).write_text("vivado repaired candidate", encoding="utf-8")


class _FailingCertificateStore:
    def write_replication_certificate(self, certificate):
        raise OSError("certificate write failed")


if __name__ == "__main__":
    unittest.main()
