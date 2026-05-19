package com.fpl26.rw.edit.ff;

import com.fpl26.rw.context.WorkerTimingContext;
import com.fpl26.rw.edit.CandidatePlanFactory;
import com.fpl26.rw.edit.ClusteredCandidate;
import com.fpl26.rw.edit.EditSize;
import com.fpl26.rw.edit.FunctionalProof;
import com.fpl26.rw.edit.PlacementSearch.FfPlacementTargetIndex;
import com.fpl26.rw.edit.ReplicationCandidateEnvelope;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.ReplicationActionParams;
import com.fpl26.rw.edit.ReplicationModels.SinkGroup;
import com.fpl26.rw.edit.ReplicationModels.SinkSiteEvidence;
import com.fpl26.rw.edit.ReplicationTactic;
import com.fpl26.rw.edit.SourceSuspicionProof;
import com.fpl26.rw.edit.StructuralImpact;
import com.fpl26.rw.edit.StructuralImpactClass;
import com.fpl26.rw.edit.StructuralRanker;
import com.fpl26.rw.edit.ff.FfReplicationScoring.FfCandidateScore;
import com.fpl26.rw.edit.SinkPartitioning.SinkPartitionPlan;
import com.fpl26.rw.edit.ff.FfSourceClassifier.FfSourceClassEvidence;
import com.fpl26.rw.sandbox.ControlledFfCloneOp;
import com.fpl26.rw.sandbox.NetRemap;
import com.fpl26.rw.sandbox.PathPinRemap;
import com.fpl26.rw.sandbox.RouteRepairScopeSpec;
import com.fpl26.rw.sandbox.SandboxEditPlan;
import com.fpl26.rw.sandbox.SandboxTimingIntent;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.device.BEL;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.SiteTypeEnum;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static com.fpl26.rw.edit.NetSafety.safeVivadoRepairNet;
import static com.fpl26.rw.edit.NetSafety.staticLike;
import static com.fpl26.rw.edit.PlacementSearch.compatiblePlacementsForPhysicalFamily;
import static com.fpl26.rw.edit.PlacementSearch.dominantClockRegion;
import static com.fpl26.rw.edit.PlacementSearch.findFlipFlopPlacementTargetAlternatives;
import static com.fpl26.rw.edit.PlacementSearch.isFabricSliceSite;
import static com.fpl26.rw.edit.PlacementSearch.placementTargetLegalityRejectionReason;
import static com.fpl26.rw.edit.PlacementSearch.placementTargetMaps;
import static com.fpl26.rw.edit.PlacementSearch.siteClockRegion;
import static com.fpl26.rw.edit.PostMutationEvidence.connectedNetNameStrict;
import static com.fpl26.rw.edit.ff.FfBoundaryPlanner.controlledFfBoundaryCostComponents;
import static com.fpl26.rw.edit.ff.FfBoundaryPlanner.controlledFfBoundaryPreconditionError;
import static com.fpl26.rw.edit.ff.FfBoundaryPlanner.resetPinForPrimitive;
import static com.fpl26.rw.edit.ff.FfReplicationScoring.controlledFfDecisionFromReason;
import static com.fpl26.rw.edit.ff.FfReplicationScoring.controlledFfPhysicalBenefitRejectionMessage;
import static com.fpl26.rw.edit.ff.FfReplicationScoring.controlledFfPhysicalBenefitRejectionReason;
import static com.fpl26.rw.edit.ff.FfReplicationScoring.controlledFfPlanRejectionReason;
import static com.fpl26.rw.edit.ff.FfReplicationScoring.largeFanoutEvidence;
import static com.fpl26.rw.edit.ff.FfReplicationScoring.largeFanoutFullSinkProofCap;
import static com.fpl26.rw.edit.ff.FfReplicationScoring.numericComponent;
import static com.fpl26.rw.edit.ff.FfReplicationScoring.scoreFfDriverCandidate;
import static com.fpl26.rw.edit.ff.FfSourceClassifier.mergeFfSourceClassEvidence;

public final class FfDriverFanoutReplication {
    public static final String REPLICATION_TYPE = "ff_driver_fanout_replication_v1";
    private static final String LUT_CELL_REPLICATION = "lut_cell_replication_v1";
    private static final String EQUIVALENT_DRIVER_REWIRE = "equivalent_driver_rewire_v1";
    private static final String SHORT_CONE_REPLICATION = "short_cone_replication_v1";
    private static final int DEFAULT_FF_GREEN_FANOUT_THRESHOLD = 4;
    private static final int DEFAULT_FF_MODEL_ELIGIBLE_MIN_FANOUT = 2;

    private FfDriverFanoutReplication() {
    }

    public interface CriticalNetEvidenceView {
        String netName();

        String sourcePinName();

        String sinkPinName();

        String sourceCellName();

        default int criticalPathIndex() {
            return 0;
        }

        default double criticalPathSlackNs() {
            return Double.NaN;
        }

        default double criticalPathSlackDeficitPs() {
            return 0.0;
        }
    }

    public interface Diagnostics {
        void reject(
            String reason,
            String message,
            CriticalNetEvidenceView evidence,
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered
        );

        void reject(
            String reason,
            String message,
            CriticalNetEvidenceView evidence,
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered,
            Map<String, Object> extraEvidence
        );

        void rejectControlledFfCandidate(
            String reason,
            String message,
            CriticalNetEvidenceView evidence,
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered,
            SinkPartitionPlan partition,
            PlacementTarget target,
            Map<String, Object> scoreComponents
        );

        void recordPlacementIndexBuild(long startedNanos, int targetCount);

        void recordPlacementIndexAccess(
            FfPlacementTargetIndex placementIndex,
            Cell sourceCell
        );

        void recordPlacementAlternativeSearch(long startedNanos, int targetCount);

        void recordControlledFfSinkPartitionEvaluated(int targetCount);

        void recordControlledFfCandidateEvaluated();

        void recordControlledFfAssessment(long startedNanos);

        void recordControlledFfCandidateAccepted(Map<String, Object> scoreComponents);

        void recordFanoutOptimizationFallbackCandidateAccepted();

        int candidateObjectPoolCount();

        Map<String, Object> ffSearchSummary(int acceptedPlanCandidates, int rankedPlanCandidates);

        void rejectSynthetic(
            String reason,
            String message,
            String sourceCellName,
            String sourceNetName
        );

        void rejectSynthetic(
            String reason,
            String message,
            String sourceCellName,
            String sourceNetName,
            Map<String, Object> extraEvidence
        );
    }

    @FunctionalInterface
    public interface PlanJsonBuilder {
        String build(
            String sourceCellName,
            String sourceNetName,
            String driverPin,
            int selectedReplicaCount,
            SinkPartitionPlan partition,
            List<Map<String, Object>> placementTargets,
            Map<String, Object> selectedObjectExtras,
            List<String> reasonTags,
            Map<String, Object> plannerMetadata
        );
    }

    public static boolean isSupportedFlipFlop(Cell cell) {
        if (cell == null || cell.getBEL() == null || !cell.getBEL().isFF()) {
            return false;
        }
        String type = cell.getType();
        return type != null
            && (type.equals("FDRE")
                || type.equals("FDSE")
                || type.equals("FDCE")
                || type.equals("FDPE"));
    }

    public static boolean sourcePrimitiveCanFeedAllowedReplication(
        Cell sourceCell,
        List<String> allowedReplicationTypes,
        boolean sourceIsSupportedLut
    ) {
        if (sourceCell == null || allowedReplicationTypes == null) {
            return false;
        }
        if (allowedReplicationTypes.contains(REPLICATION_TYPE)
            && isSupportedFlipFlop(sourceCell)) {
            return true;
        }
        boolean lutFamilyAllowed =
            allowedReplicationTypes.contains(LUT_CELL_REPLICATION)
                || allowedReplicationTypes.contains(EQUIVALENT_DRIVER_REWIRE)
                || allowedReplicationTypes.contains(SHORT_CONE_REPLICATION);
        return lutFamilyAllowed && sourceIsSupportedLut;
    }

    public static String unsupportedReplicationDriverMessage(
        Cell sourceCell,
        List<String> allowedReplicationTypes
    ) {
        String primitive = sourceCell == null ? "" : sourceCell.getType();
        if (allowedReplicationTypes != null
            && allowedReplicationTypes.size() == 1
            && allowedReplicationTypes.contains(REPLICATION_TYPE)) {
            return "ff_driver_fanout_replication_v1 requires a source FDRE/FDSE/FDCE/FDPE cell; skipping sink recovery for unsupported primitive "
                + primitive;
        }
        return "no enabled clustered-replication tactic supports source primitive "
            + primitive;
    }

    public static boolean collectPlanCandidatesForRecoveredSource(
        Design design,
        List<String> allowedReplicationTypes,
        ReplicationActionParams actionParams,
        CriticalNetEvidenceView evidence,
        Net sourceNet,
        Cell sourceCell,
        RecoveredSinkSet recovered,
        FfSourceClassEvidence ffSourceClass,
        Diagnostics diagnostics,
        List<FfReplicationPlanCandidate> ffCandidates
    ) {
        if (!allowedReplicationTypes.contains(REPLICATION_TYPE)) {
            return false;
        }
        if (!isSupportedFlipFlop(sourceCell)) {
            diagnostics.reject(
                "unsupported_replication_driver",
                "ff_driver_fanout_replication_v1 requires a source FDRE/FDSE/FDCE/FDPE cell",
                evidence,
                sourceNet,
                sourceCell,
                recovered
            );
            return false;
        }
        if (actionParams.maxReplicas <= 0) {
            diagnostics.reject(
                "max_replicas_below_one",
                "ff_driver_fanout_replication_v1 requires at least one replica",
                evidence,
                sourceNet,
                sourceCell,
                recovered
            );
            return true;
        }
        String ffPrecondition = ffDriverFanoutPlanPreconditionError(
            design,
            sourceNet,
            sourceCell,
            recovered,
            actionParams
        );
        if (ffPrecondition != null) {
            diagnostics.reject(
                FfControlledCloneApplier.ffPreconditionReason(ffPrecondition),
                ffPrecondition,
                evidence,
                sourceNet,
                sourceCell,
                recovered
            );
            return true;
        }
        int ffReplicaLimit = Math.min(
            Math.max(1, actionParams.maxReplicas),
            Math.max(1, actionParams.maxSinkGroups - 1)
        );
        List<SinkPartitionPlan> ffPartitions = SinkPartitionPlan.candidatePartitions(
            recovered,
            evidence.sinkPinName(),
            actionParams.clusterPolicy,
            ffReplicaLimit,
            Math.max(1, actionParams.maxSinkGroups),
            sourceCell
        );
        if (ffPartitions.isEmpty()) {
            diagnostics.reject(
                "pre_apply_shared_site_wire_partition_split",
                "all FF-driver sink partitions split a recovered atomic site-wire sink group",
                evidence,
                sourceNet,
                sourceCell,
                recovered,
                Map.of(
                    "atomic_sink_groups",
                    recovered.atomicSinkGroups,
                    "atomic_sink_group_count",
                    recovered.atomicSinkGroups.size()
                )
            );
            return true;
        }
        boolean largeFanout =
            recovered.logicalPins.size() > actionParams.maxCandidateSinks;
        if (largeFanout) {
            Map<String, Object> largeFanoutEvidence = largeFanoutEvidence(
                recovered,
                evidence.sinkPinName(),
                actionParams
            );
            int fullProofCap = largeFanoutFullSinkProofCap(actionParams);
            if (recovered.logicalPins.size() > fullProofCap) {
                diagnostics.reject(
                    "large_fanout_sink_proof_exceeds_runtime_cap",
                    "FF-driver source net sink count exceeds bounded full-sink proof cap: logical_sinks="
                        + recovered.logicalPins.size()
                        + " full_sink_proof_cap="
                        + fullProofCap,
                    evidence,
                    sourceNet,
                    sourceCell,
                    recovered,
                    largeFanoutEvidence
                );
                return true;
            }
            List<SinkPartitionPlan> boundedPartitions = new ArrayList<>();
            for (SinkPartitionPlan ffPartition : ffPartitions) {
                if (
                    !ffPartition.originalGroupPins.isEmpty()
                        && !ffPartition.replicaGroupPins.isEmpty()
                        && ffPartition.maxReplicaGroupSize()
                            <= actionParams.maxCandidateSinks
                ) {
                    boundedPartitions.add(ffPartition);
                }
            }
            if (boundedPartitions.isEmpty()) {
                diagnostics.reject(
                    "large_fanout_no_beneficial_partition",
                    "large FF-driver fanout has no bounded moved-sink partition within max_candidate_sinks",
                    evidence,
                    sourceNet,
                    sourceCell,
                    recovered,
                    largeFanoutEvidence
                );
                return true;
            }
            ffPartitions = boundedPartitions;
        }
        FfPlacementTargetIndex ffPlacementIndex =
            FfPlacementTargetIndex.forSource(
                design,
                sourceCell,
                actionParams.onlyUseEmptySites
            );
        diagnostics.recordPlacementIndexAccess(ffPlacementIndex, sourceCell);
        int acceptedControlledBeforeSource = ffCandidates.size();
        FfReplicationPlanCandidate fallbackBaselineCandidate = null;
        int placementAlternativesPerPartition =
            placementAlternativesPerPartition(actionParams, ffPartitions.size());
        for (SinkPartitionPlan ffPartition : ffPartitions) {
            long placementSearchStarted = System.nanoTime();
            List<List<PlacementTarget>> targetAlternatives =
                findFlipFlopPlacementTargetAlternatives(
                    design,
                    sourceCell,
                    actionParams.placementSearchRadiusTiles,
                    actionParams.onlyUseEmptySites,
                    ffPartition.replicaGroupPinSets,
                    recovered.sinkSiteEvidence,
                    ffPlacementIndex,
                    placementAlternativesPerPartition
                );
            diagnostics.recordPlacementAlternativeSearch(
                placementSearchStarted,
                targetAlternatives.size()
            );
            diagnostics.recordControlledFfSinkPartitionEvaluated(
                targetAlternatives.size()
            );
            if (targetAlternatives.isEmpty()) {
                diagnostics.rejectControlledFfCandidate(
                    "empty_ff_placement_target_unavailable",
                    "no legal nearby FF placement target found for replica",
                    evidence,
                    sourceNet,
                    sourceCell,
                    recovered,
                    ffPartition,
                    null,
                    Map.of()
                );
                continue;
            }
            for (List<PlacementTarget> targets : targetAlternatives) {
                diagnostics.recordControlledFfCandidateEvaluated();
                long assessmentStarted = System.nanoTime();
                ControlledFfPlanAssessment assessment =
                    controlledFfPlanAssessment(
                        design,
                        sourceCell,
                        sourceNet,
                        actionParams,
                        recovered,
                        ffPartition,
                        targets
                    );
                diagnostics.recordControlledFfAssessment(assessmentStarted);
                mergeFfSourceClassEvidence(assessment.components, ffSourceClass);
                SourceSuspicionProof.Proof sourceSuspicionProof =
                    SourceSuspicionProof.prove(
                        REPLICATION_TYPE,
                        sourceNet,
                        sourceCell,
                        ffSourceClass == null ? Map.of() : ffSourceClass.toMap(),
                        "proven".equals(String.valueOf(
                            assessment.components.getOrDefault(
                                "pre_apply_admission_status",
                                ""
                            )
                        )),
                        true
                    );
                SourceSuspicionProof.putProofEvidenceAndAppendSoftFlags(
                    assessment.components,
                    sourceSuspicionProof,
                    "ff_soft_scoring_flags",
                    "ff_soft_scoring_flag_count"
                );
                if (!assessment.accepted) {
                    diagnostics.rejectControlledFfCandidate(
                        assessment.rejectionReason,
                        assessment.message,
                        evidence,
                        sourceNet,
                        sourceCell,
                        recovered,
                        ffPartition,
                        targets.isEmpty() ? null : targets.get(0),
                        assessment.components
                    );
                    if (
                        fallbackBaselineCandidate == null
                            && controlledFfPlanFallbackBaselineAllowed(assessment)
                    ) {
                        FfCandidateScore fallbackScore = scoreFfDriverCandidate(
                            design,
                            sourceCell,
                            sourceNet,
                            actionParams,
                            evidence.sinkPinName(),
                            recovered,
                            ffPartition,
                            targets,
                            assessment.components
                        );
                        fallbackBaselineCandidate = new FfReplicationPlanCandidate(
                            sourceCell.getName(),
                            sourceNet.getName(),
                            evidence.sourcePinName(),
                            ffPartition,
                            targets,
                            fallbackScore,
                            true,
                            actionParams
                        );
                    }
                    continue;
                }
                if (
                    ffSourceClass != null
                        && ffSourceClass.isNameOnlySuspicion()
                        && !"proven".equals(String.valueOf(
                            assessment.components.getOrDefault(
                                "pre_apply_admission_status",
                                ""
                            )
                        ))
                ) {
                    diagnostics.rejectControlledFfCandidate(
                        ffSourceClass.rejectionReason,
                        ffSourceClass.message,
                        evidence,
                        sourceNet,
                        sourceCell,
                        recovered,
                        ffPartition,
                        targets.isEmpty() ? null : targets.get(0),
                        assessment.components
                    );
                    continue;
                }
                FfCandidateScore score = scoreFfDriverCandidate(
                    design,
                    sourceCell,
                    sourceNet,
                    actionParams,
                    evidence.sinkPinName(),
                    recovered,
                    ffPartition,
                    targets,
                    assessment.components
                );
                String physicalBenefitRejection =
                    controlledFfPhysicalBenefitRejectionReason(score);
                if (physicalBenefitRejection != null) {
                    String message =
                        controlledFfPhysicalBenefitRejectionMessage(
                            physicalBenefitRejection,
                            score
                        );
                    diagnostics.rejectControlledFfCandidate(
                        physicalBenefitRejection,
                        message,
                        evidence,
                        sourceNet,
                        sourceCell,
                        recovered,
                        ffPartition,
                        targets.isEmpty() ? null : targets.get(0),
                        score.components
                    );
                    continue;
                }
                ffCandidates.add(new FfReplicationPlanCandidate(
                    sourceCell.getName(),
                    sourceNet.getName(),
                    evidence.sourcePinName(),
                    ffPartition,
                    targets,
                    score,
                    false,
                    actionParams
                ));
                diagnostics.recordControlledFfCandidateAccepted(score.components);
            }
        }
        if (
            ffCandidates.size() == acceptedControlledBeforeSource
                && fallbackBaselineCandidate != null
        ) {
            ffCandidates.add(fallbackBaselineCandidate);
            diagnostics.recordFanoutOptimizationFallbackCandidateAccepted();
        }
        return true;
    }

    public static String selectPlanJson(
        List<FfReplicationPlanCandidate> ffCandidates,
        Set<String> suppressedScopes,
        Diagnostics diagnostics,
        PlanJsonBuilder builder
    ) {
        return ReplicationCandidateEnvelope.selectPlanJson(
            candidateEnvelopes(ffCandidates, diagnostics, builder),
            suppressedScopes,
            (candidate, scopeDigest) -> diagnostics.rejectSynthetic(
                "suppressed_replication_scope",
                "ranked replication scope was already attempted in this run: " + scopeDigest,
                candidate.sourceCellName,
                candidate.sourceNetName,
                Map.of("candidate_envelope", candidate.toEvidenceMap())
            )
        );
    }

    public static List<ReplicationCandidateEnvelope> candidateEnvelopes(
        List<FfReplicationPlanCandidate> ffCandidates,
        Diagnostics diagnostics,
        PlanJsonBuilder builder
    ) {
        if (ffCandidates == null || ffCandidates.isEmpty()) {
            return List.of();
        }
        List<FfReplicationPlanCandidate> ranked =
            FfReplicationPlanCandidate.structuralRanked(ffCandidates);
        for (int index = 0; index < ranked.size(); index++) {
            ranked.get(index).setStructuralRank(index + 1, ranked.size());
        }
        List<ReplicationCandidateEnvelope> envelopes = new ArrayList<>();
        for (int index = 0; index < ranked.size(); index++) {
            FfReplicationPlanCandidate candidate = ranked.get(index);
            candidate.setFinalSelectedRank(index + 1);
            envelopes.add(ffEnvelope(
                candidate,
                diagnostics,
                builder,
                diagnostics.ffSearchSummary(ffCandidates.size(), ranked.size())
            ));
        }
        return envelopes;
    }

    private static ReplicationCandidateEnvelope ffEnvelope(
        FfReplicationPlanCandidate candidate,
        Diagnostics diagnostics,
        PlanJsonBuilder builder,
        Map<String, Object> searchSummary
    ) {
        Map<String, Object> components = candidate.score.components;
        putCrossTacticRankerPolicy(components, candidate.actionParams);
        int changedCells = Math.max(1, candidate.placementTargets.size());
        int changedNets = Math.max(1, candidate.placementTargets.size());
        String tieBreaker = candidate.sourceCellName
            + "|"
            + candidate.sourceNetName
            + "|"
            + candidate.partition.partitionKey()
            + "|"
            + ReplicationCandidateEnvelope.placementTieBreaker(candidate.placementTargets);
        String productionApplyMethod = ffProductionApplyMethodContract(candidate);
        boolean exactControlledSandbox = "controlled_ff_clone_v1".equals(productionApplyMethod)
            && ffControlledPreApplyAdmission(candidate);
        components.put("ff_production_apply_method_contract", productionApplyMethod);
        components.put("ff_fanout_optimization_fallback_expected",
            "fanout_optimization_cut_fanout_v1".equals(productionApplyMethod));
        components.put(
            "ff_sandbox_exact_apply_method",
            exactControlledSandbox ? "controlled_ff_clone_v1" : ""
        );
        components.put("ff_sandbox_exact_apply_available", exactControlledSandbox);
        if (!exactControlledSandbox) {
            components.put(
                "ff_sandbox_exact_apply_unavailable_reason",
                "ff_candidate_would_not_use_controlled_ff_clone_in_production"
            );
        }
        components.put(
            "sandbox_family_key",
            "ff|" + candidate.sourceNetName + "|" + candidate.partition.partitionKey()
        );
        return new ReplicationCandidateEnvelope(
            "ff_driver_fanout_replication_v1",
            candidate.sourceCellName,
            candidate.sourceNetName,
            candidate.driverPin,
            0.0,
            ReplicationCandidateEnvelope.stringComponent(
                components,
                "planner_admission_tier"
            ),
            ReplicationCandidateEnvelope.booleanComponent(
                components,
                "critical_sink_moved_to_replica",
                candidate.partition.criticalSinkMovedToReplica()
            ),
            candidate.partition.replicaGroupPins.size(),
            candidate.placementTargets.size(),
            changedCells,
            changedNets,
            "",
            -Double.MAX_VALUE,
            null,
            false,
            components,
            tieBreaker,
            (finalRank, rankedCandidateCount) -> {
                components.put(
                    "cross_tactic_candidate_ranker",
                    "structural_ranker_final_consideration_v1"
                );
                components.put("cross_tactic_final_rank", finalRank);
                components.put("cross_tactic_ranked_candidate_count", rankedCandidateCount);
                return candidate.toPlanJson(
                    builder,
                    finalRank,
                    diagnostics.candidateObjectPoolCount(),
                    searchSummary
                );
            },
            (finalRank, rankedCandidateCount, timingContext) -> controlledFfSandboxPlan(
                "ff|" + tieBreaker,
                candidate,
                timingContext,
                tieBreaker
            ),
            0,
            null,
            null,
            null
        );
    }

    private static SandboxEditPlan controlledFfSandboxPlan(
        String candidateId,
        FfReplicationPlanCandidate candidate,
        WorkerTimingContext timingContext,
        String proofManifestId
    ) {
        if (
            candidate == null
                || !"controlled_ff_clone_v1".equals(ffProductionApplyMethodContract(candidate))
                || !ffControlledPreApplyAdmission(candidate)
        ) {
            return null;
        }
        List<SinkGroup> sinkGroups = sinkGroupsForPartition(candidate.partition);
        RecoveredSinkSet recovered = recoveredSinkSetForPartition(candidate.partition);
        ControlledFfCloneOp controlledClone = new ControlledFfCloneOp(
            "ff_driver_fanout_replication_v1",
            candidate.sourceCellName,
            candidate.sourceNetName,
            candidate.driverPin,
            candidate.placementTargets.size(),
            candidate.partition.clusterPolicy,
            candidate.placementTargets,
            sinkGroups,
            recovered
        );
        List<String> affectedNets = uniqueStrings(listOfNonEmpty(candidate.sourceNetName));
        List<String> movedSinkPins = uniqueStrings(candidate.partition.replicaGroupPins);
        List<String> movedCells = new ArrayList<>();
        List<String> movedPins = new ArrayList<>();
        for (String sinkPin : movedSinkPins) {
            int slash = sinkPin == null ? -1 : sinkPin.lastIndexOf('/');
            if (slash <= 0 || slash >= sinkPin.length() - 1) {
                continue;
            }
            movedCells.add(sinkPin.substring(0, slash));
            movedPins.add(sinkPin);
        }
        return new SandboxEditPlan(
            candidateId,
            List.of(),
            List.of(),
            List.of(controlledClone),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            new RouteRepairScopeSpec(affectedNets, true),
            new SandboxTimingIntent(
                timingContext == null ? List.of() : timingContext.criticalPaths(),
                affectedNets,
                affectedNets,
                uniqueStrings(movedCells),
                uniqueStrings(movedPins),
                movedSinkPins,
                List.of(),
                List.of(),
                List.of(),
                List.<PathPinRemap>of(),
                List.<NetRemap>of()
            ),
            Math.max(1, candidate.placementTargets.size()),
            Math.max(1, affectedNets.size()),
            movedSinkPins.size(),
            proofManifestId
        );
    }

    private static String ffProductionApplyMethodContract(FfReplicationPlanCandidate candidate) {
        if (candidate == null || candidate.actionParams == null || !candidate.actionParams.onlyUseEmptySites) {
            return "fanout_optimization_cut_fanout_v1";
        }
        return "controlled_ff_clone_v1";
    }

    private static boolean ffControlledPreApplyAdmission(FfReplicationPlanCandidate candidate) {
        if (candidate == null || candidate.score == null || candidate.score.components == null) {
            return false;
        }
        String admission = String.valueOf(
            candidate.score.components.getOrDefault("pre_apply_admission", "")
        );
        String status = String.valueOf(
            candidate.score.components.getOrDefault("pre_apply_admission_status", "")
        );
        boolean admitted = admission.equals("controlled_lone_ff_clone_allowed")
            || admission.equals("controlled_multi_ff_clone_allowed")
            || admission.equals("site_local_d_try_then_prove");
        return admitted && !status.equals("rejected");
    }

    private static List<SinkGroup> sinkGroupsForPartition(SinkPartitionPlan partition) {
        if (partition == null) {
            return List.of();
        }
        List<SinkGroup> groups = new ArrayList<>();
        for (Map.Entry<String, List<String>> entry : partition.sinkPartitionMap().entrySet()) {
            groups.add(new SinkGroup(entry.getKey(), entry.getValue()));
        }
        return List.copyOf(groups);
    }

    private static RecoveredSinkSet recoveredSinkSetForPartition(SinkPartitionPlan partition) {
        if (partition == null) {
            return RecoveredSinkSet.error("controlled FF sandbox plan lacks sink partition");
        }
        Map<String, String> physicalPins = new LinkedHashMap<>();
        for (String logicalPin : partition.originalSinkPins) {
            SinkSiteEvidence evidence = partition.sinkSiteEvidence.get(logicalPin);
            if (evidence != null) {
                physicalPins.put(logicalPin, evidence.physicalSitePin);
            }
        }
        return RecoveredSinkSet.ok(
            partition.originalSinkPins,
            physicalPins,
            partition.sinkSiteEvidence,
            List.of(),
            partition.atomicSinkGroups
        );
    }

    private static List<String> listOfNonEmpty(String value) {
        if (value == null || value.isEmpty()) {
            return List.of();
        }
        return List.of(value);
    }

    private static List<String> uniqueStrings(Iterable<String> values) {
        if (values == null) {
            return List.of();
        }
        List<String> unique = new ArrayList<>();
        Set<String> seen = new java.util.LinkedHashSet<>();
        for (String value : values) {
            if (value == null || value.isEmpty() || seen.contains(value)) {
                continue;
            }
            seen.add(value);
            unique.add(value);
        }
        return List.copyOf(unique);
    }

    private static void putCrossTacticRankerPolicy(
        Map<String, Object> components,
        ReplicationActionParams actionParams
    ) {
        if (components == null || actionParams == null) {
            return;
        }
        components.put(
            "clustered_sandbox_enabled",
            actionParams.clusteredSandboxEnabled
        );
        components.put(
            "clustered_sandbox_worker_count",
            actionParams.clusteredSandboxWorkerCount
        );
        components.put(
            "clustered_sandbox_global_candidate_cap",
            actionParams.clusteredSandboxGlobalCandidateCap
        );
        components.put(
            "clustered_sandbox_close_relief_ratio",
            actionParams.clusteredSandboxCloseReliefRatio
        );
        components.put(
            "clustered_sandbox_safer_destination_relief_ratio",
            actionParams.clusteredSandboxSaferDestinationReliefRatio
        );
    }

    public static String ffDriverFanoutPlanPreconditionError(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        RecoveredSinkSet recoveredOriginalSinks
    ) {
        return ffDriverFanoutPlanPreconditionError(
            design,
            sourceNet,
            sourceCell,
            recoveredOriginalSinks,
            null
        );
    }

    public static String ffDriverFanoutPlanPreconditionError(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        RecoveredSinkSet recoveredOriginalSinks,
        ReplicationActionParams actionParams
    ) {
        int logicalFanout = recoveredOriginalSinks.logicalPins.size();
        int physicalFanout = sourceNet.getFanOut();
        int sinkPinFanout = sourceNet.getSinkPins() == null ? 0 : sourceNet.getSinkPins().size();
        int observedFanout = Math.max(physicalFanout, sinkPinFanout);
        int greenFanout = actionParams == null
            ? DEFAULT_FF_GREEN_FANOUT_THRESHOLD
            : Math.max(1, actionParams.ffGreenFanoutThreshold);
        int minFanout = actionParams == null
            ? DEFAULT_FF_MODEL_ELIGIBLE_MIN_FANOUT
            : Math.max(DEFAULT_FF_MODEL_ELIGIBLE_MIN_FANOUT, actionParams.ffModelEligibleMinFanout);
        if (
            logicalFanout < minFanout
        ) {
            return "FF-driver fanout below replication threshold: logical_sinks="
                + logicalFanout
                + " physical_fanout="
                + observedFanout
                + " min="
                + minFanout
                + " green_threshold="
                + greenFanout;
        }
        String siteEvidenceError = recoveredOriginalSinks.siteEvidenceError();
        if (siteEvidenceError != null) {
            return siteEvidenceError;
        }
        String dataNetName = connectedNetNameStrict(design, sourceCell.getName(), "D");
        if (dataNetName == null || dataNetName.isEmpty()) {
            return "FF-driver data boundary net evidence is unavailable";
        }
        Net dataNet = design.getNet(dataNetName);
        if (dataNet == null) {
            return "FF-driver data boundary net is unresolved: " + dataNetName;
        }
        if (!dataNet.isStaticNet()
            && !staticLike(dataNetName)
            && !safeVivadoRepairNet(dataNet)) {
            return "FF-driver data boundary net is unsafe for targeted repair: "
                + dataNetName;
        }
        return null;
    }

    public static String controlledFfPlacementTargetError(
        Design design,
        Cell sourceCell,
        PlacementTarget target,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recoveredOriginalSinks,
        List<String> replicaSinkPins
    ) {
        if (target == null) {
            return "controlled FF clone placement target is missing";
        }
        Site targetSite = target.resolveSite(design);
        BEL targetBel = target.resolveBel(design);
        if (targetSite == null || targetBel == null) {
            return "controlled FF clone placement target cannot be resolved: "
                + target.site
                + "/"
                + target.bel;
        }
        if (!isFabricSliceSite(targetSite)) {
            return "controlled FF clone target is not a fabric SLICE site: " + target.site;
        }
        if (!targetBel.isFF()) {
            return "controlled FF clone target BEL is not a flip-flop BEL: " + target.bel;
        }
        boolean onlyUseEmptySites = actionParams != null && actionParams.onlyUseEmptySites;
        String placementLegalityRejection = placementTargetLegalityRejectionReason(
            design,
            sourceCell,
            target,
            onlyUseEmptySites
        );
        if (!placementLegalityRejection.isEmpty()) {
            return "controlled FF clone target BEL/site is not available: "
                + target.site
                + "/"
                + target.bel
                + " "
                + placementLegalityRejection;
        }
        Map<SiteTypeEnum, Set<String>> compatiblePlacements =
            compatiblePlacementsForPhysicalFamily(design, sourceCell);
        Set<String> compatibleBels = compatiblePlacements.get(targetSite.getSiteTypeEnum());
        if (compatibleBels == null || !compatibleBels.contains(target.bel)) {
            return "controlled FF clone target site/BEL is not compatible with source primitive";
        }
        String targetRegion = siteClockRegion(targetSite);
        String sinkRegion = dominantClockRegion(
            replicaSinkPins,
            recoveredOriginalSinks.sinkSiteEvidence
        );
        if (!sinkRegion.isEmpty() && !targetRegion.equals(sinkRegion)) {
            return "controlled FF clone target clock region does not match replica sink cluster";
        }
        return null;
    }

    public static ControlledFfPlanAssessment controlledFfPlanAssessment(
        Design design,
        Cell sourceCell,
        Net sourceNet,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recoveredOriginalSinks,
        SinkPartitionPlan partition,
        List<PlacementTarget> targets
    ) {
        if (targets == null || targets.isEmpty()) {
            return ControlledFfPlanAssessment.rejected(
                "empty_ff_placement_target_unavailable",
                "controlled FF clone requires at least one planned placement target",
                Map.of(
                    "controlled_clone_precondition",
                    "failed",
                    "ff_driver_planner_decision",
                    "lone_ff_clone_physically_invalid"
                )
            );
        }
        if (targets.size() != partition.replicaGroupPinSets.size()) {
            return ControlledFfPlanAssessment.rejected(
                "controlled_ff_clone_precondition_failed",
                "controlled FF clone placement target count does not match replica sink groups",
                Map.of(
                    "controlled_clone_precondition",
                    "failed",
                    "ff_driver_planner_decision",
                    "lone_ff_clone_physically_invalid"
                )
            );
        }
        List<Map<String, Object>> perReplica = new ArrayList<>();
        Map<String, Object> merged = new LinkedHashMap<>();
        double maxDataCost = 0.0;
        double maxControlCost = 0.0;
        for (int index = 0; index < targets.size(); index++) {
            SinkPartitionPlan singleReplicaPartition = partition.singleReplicaView(index);
            ControlledFfPlanAssessment assessment = controlledFfPlanAssessment(
                design,
                sourceCell,
                sourceNet,
                actionParams,
                recoveredOriginalSinks,
                singleReplicaPartition,
                targets.get(index)
            );
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("replica_id", "replica_" + index);
            item.put("target_site", targets.get(index).site);
            item.put("target_bel", targets.get(index).bel);
            item.put("accepted", assessment.accepted);
            item.put("rejection_reason", assessment.rejectionReason);
            item.put("message", assessment.message);
            item.put("data_boundary_route_cost",
                numericComponent(assessment.components, "data_boundary_route_cost"));
            item.put("control_boundary_route_cost",
                numericComponent(assessment.components, "control_boundary_route_cost"));
            perReplica.add(item);
            if (!assessment.accepted) {
                Map<String, Object> rejected = new LinkedHashMap<>(assessment.components);
                rejected.put("replica_index", index);
                rejected.put("replica_boundary_assessments", perReplica);
                return ControlledFfPlanAssessment.rejected(
                    assessment.rejectionReason,
                    "replica_" + index + ": " + assessment.message,
                    rejected
                );
            }
            if (merged.isEmpty()) {
                merged.putAll(assessment.components);
            }
            maxDataCost = Math.max(
                maxDataCost,
                numericComponent(assessment.components, "data_boundary_route_cost")
            );
            maxControlCost = Math.max(
                maxControlCost,
                numericComponent(assessment.components, "control_boundary_route_cost")
            );
        }
        merged.put("selected_replica_count", targets.size());
        merged.put("replica_group_count", partition.replicaGroupPinSets.size());
        merged.put("replica_boundary_assessments", perReplica);
        merged.put("data_boundary_route_cost", roundedScore(maxDataCost));
        merged.put("control_boundary_route_cost", roundedScore(maxControlCost));
        double totalBoundaryRouteCost = (maxDataCost + maxControlCost) * targets.size();
        merged.put(
            "total_boundary_route_cost",
            roundedScore(totalBoundaryRouteCost)
        );
        merged.put(
            "raw_total_boundary_route_cost",
            roundedMetric(totalBoundaryRouteCost)
        );
        merged.put(
            "average_boundary_route_cost_per_replica",
            roundedScore((maxDataCost + maxControlCost) / 2.0)
        );
        merged.put("controlled_clone_precondition", "ok");
        merged.put("boundary_proof_status", "proven");
        String acceptedDecision = targets.size() > 1
            ? "controlled_multi_ff_clone_allowed"
            : "controlled_lone_ff_clone_allowed";
        merged.put("ff_driver_planner_decision", acceptedDecision);
        merged.put("pre_apply_admission", acceptedDecision);
        merged.put("pre_apply_admission_status", "proven");
        return ControlledFfPlanAssessment.accepted(merged);
    }

    public static boolean controlledFfCloneFallbackAllowed(String precondition) {
        if (precondition == null || precondition.isEmpty()) {
            return false;
        }
        if (precondition.startsWith("controlled FF clone D boundary net lacks physical source/sink evidence")) {
            return true;
        }
        if (precondition.startsWith("controlled FF clone D boundary net lacks physical source evidence")
            || precondition.startsWith("controlled FF clone D boundary net lacks physical sink evidence")
            || precondition.startsWith("controlled FF clone D boundary net has route resources but lacks source/sink structure")) {
            return true;
        }
        return !(precondition.startsWith("controlled FF clone boundary net")
            || precondition.startsWith("controlled FF clone D boundary net")
            || precondition.startsWith("controlled FF clone clock boundary net"));
    }

    public static boolean controlledFfPlanFallbackBaselineAllowed(
        ControlledFfPlanAssessment assessment
    ) {
        if (assessment == null || assessment.accepted) {
            return false;
        }
        return assessment.rejectionReason.equals("unproven_d_boundary_physical_evidence");
    }

    public static Map<String, Object> ffDriverFanoutProofData(
        String sourceCellName,
        String primitiveType,
        List<String> replicaCells,
        Map<String, List<String>> sinkRepartition,
        List<Map<String, Object>> cellPropertyPreservation
    ) {
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("original_ff", sourceCellName);
        proof.put("clock_pin", sourceCellName + "/C");
        String resetPin = resetPinForPrimitive(primitiveType);
        List<String> controls = new ArrayList<>();
        controls.add(sourceCellName + "/CE");
        if (resetPin != null) {
            controls.add(sourceCellName + "/" + resetPin);
        }
        proof.put("control_pins", controls);
        proof.put("data_pin", sourceCellName + "/D");
        proof.put("sink_repartition", sinkRepartition);
        proof.put("replica_ffs", replicaCells);
        proof.put("cell_property_preservation", cellPropertyPreservation);
        return proof;
    }

    private static ControlledFfPlanAssessment controlledFfPlanAssessment(
        Design design,
        Cell sourceCell,
        Net sourceNet,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recoveredOriginalSinks,
        SinkPartitionPlan partition,
        PlacementTarget target
    ) {
        Map<String, Object> components = controlledFfBoundaryCostComponents(
            design,
            sourceCell,
            recoveredOriginalSinks,
            partition == null ? List.of() : partition.replicaGroupPins,
            partition == null ? List.of() : partition.originalGroupPins,
            target
        );
        String placementError = controlledFfPlacementTargetError(
            design,
            sourceCell,
            target,
            actionParams,
            recoveredOriginalSinks,
            partition == null ? List.of() : partition.replicaGroupPins
        );
        if (placementError != null) {
            components.put("controlled_clone_precondition", "failed");
            components.put("boundary_proof_status", "not_evaluated");
            components.put("ff_driver_planner_decision", "lone_ff_clone_physically_invalid");
            return ControlledFfPlanAssessment.rejected(
                controlledFfPlanRejectionReason(placementError),
                placementError,
                components
            );
        }
        String boundaryError = controlledFfBoundaryPreconditionError(
            design,
            sourceCell,
            sourceNet,
            target
        );
        if (boundaryError != null) {
            if (FfBoundaryPlanner.controlledFfSpeculativeLocalDAllowed(components, boundaryError)) {
                components.put("controlled_clone_precondition", "speculative");
                components.put("boundary_proof_status", "classified_site_local_try_then_prove");
                components.put("ff_driver_planner_decision", "site_local_d_try_then_prove");
                components.put("pre_apply_admission", "site_local_d_try_then_prove");
                components.put("pre_apply_admission_status", "admitted_speculative");
                components.put("speculative_boundary_reason", boundaryError);
                return ControlledFfPlanAssessment.accepted(components);
            }
            components.put("controlled_clone_precondition", "failed");
            components.put("boundary_proof_status", "failed");
            components.put(
                "ff_driver_planner_decision",
                components.getOrDefault(
                    "data_source_planner_decision",
                    controlledFfDecisionFromReason(controlledFfPlanRejectionReason(boundaryError))
                )
            );
            return ControlledFfPlanAssessment.rejected(
                controlledFfPlanRejectionReason(boundaryError),
                boundaryError,
                components
            );
        }
        components.put("controlled_clone_precondition", "ok");
        components.put("boundary_proof_status", "proven");
        components.put("ff_driver_planner_decision", "controlled_lone_ff_clone_allowed");
        components.put("pre_apply_admission", "controlled_lone_ff_clone_allowed");
        components.put("pre_apply_admission_status", "proven");
        return ControlledFfPlanAssessment.accepted(components);
    }

    private static int defaultPlacementAlternatives(ReplicationActionParams actionParams) {
        return Math.max(
            1,
            Math.min(actionParams.maxCandidateObjects, actionParams.maxSinkGroups)
        );
    }

    private static int placementAlternativesPerPartition(
        ReplicationActionParams actionParams,
        int partitionCount
    ) {
        int defaultAlternatives = defaultPlacementAlternatives(actionParams);
        int partitions = Math.max(1, partitionCount);
        int budgetedAlternatives =
            (int) Math.ceil(actionParams.maxCandidateObjects / (double) partitions);
        return Math.max(1, Math.min(defaultAlternatives, budgetedAlternatives));
    }

    private static double bounded(double value) {
        if (!Double.isFinite(value)) {
            return 0.0;
        }
        return Math.max(0.0, Math.min(1.0, value));
    }

    private static double roundedScore(double value) {
        return Math.round(bounded(value) * 1000000.0) / 1000000.0;
    }

    private static double roundedMetric(double value) {
        if (!Double.isFinite(value)) {
            return 0.0;
        }
        return Math.round(Math.max(0.0, value) * 1000000.0) / 1000000.0;
    }

    private static String optionalStringField(String json, String fieldName) {
        String marker = "\"" + fieldName + "\"";
        int key = json.indexOf(marker);
        if (key < 0) {
            return "";
        }
        int colon = json.indexOf(':', key + marker.length());
        if (colon < 0) {
            return "";
        }
        int index = colon + 1;
        while (index < json.length() && Character.isWhitespace(json.charAt(index))) {
            index++;
        }
        if (index >= json.length() || json.charAt(index) != '"') {
            return "";
        }
        index++;
        StringBuilder value = new StringBuilder();
        boolean escaped = false;
        while (index < json.length()) {
            char ch = json.charAt(index++);
            if (escaped) {
                value.append(ch);
                escaped = false;
                continue;
            }
            if (ch == '\\') {
                escaped = true;
                continue;
            }
            if (ch == '"') {
                return value.toString();
            }
            value.append(ch);
        }
        return "";
    }

    public static final class FfReplicationPlanCandidate {
        public final String sourceCellName;
        public final String sourceNetName;
        public final String driverPin;
        public final SinkPartitionPlan partition;
        public final List<PlacementTarget> placementTargets;
        public final FfCandidateScore score;
        public final boolean fallbackBaselineOnly;
        private final ReplicationActionParams actionParams;

        public FfReplicationPlanCandidate(
            String sourceCellName,
            String sourceNetName,
            String driverPin,
            SinkPartitionPlan partition,
            List<PlacementTarget> placementTargets,
            FfCandidateScore score,
            boolean fallbackBaselineOnly
        ) {
            this(
                sourceCellName,
                sourceNetName,
                driverPin,
                partition,
                placementTargets,
                score,
                fallbackBaselineOnly,
                null
            );
        }

        public FfReplicationPlanCandidate(
            String sourceCellName,
            String sourceNetName,
            String driverPin,
            SinkPartitionPlan partition,
            List<PlacementTarget> placementTargets,
            FfCandidateScore score,
            boolean fallbackBaselineOnly,
            ReplicationActionParams actionParams
        ) {
            this.sourceCellName = sourceCellName;
            this.sourceNetName = sourceNetName;
            this.driverPin = driverPin;
            this.partition = partition;
            this.placementTargets = new ArrayList<>(placementTargets);
            this.score = score;
            this.fallbackBaselineOnly = fallbackBaselineOnly;
            this.actionParams = actionParams;
        }

        public static List<FfReplicationPlanCandidate> structuralRanked(
            List<FfReplicationPlanCandidate> candidates
        ) {
            if (candidates == null || candidates.isEmpty()) {
                return List.of();
            }
            Map<String, FfReplicationPlanCandidate> byId = new LinkedHashMap<>();
            List<ClusteredCandidate> structuralCandidates = new ArrayList<>();
            for (FfReplicationPlanCandidate candidate : candidates) {
                ClusteredCandidate structuralCandidate = candidate.structuralCandidate();
                byId.put(structuralCandidate.candidateId(), candidate);
                structuralCandidates.add(structuralCandidate);
            }
            List<ClusteredCandidate> rankedStructural =
                StructuralRanker.rankForTactic(
                    structuralCandidates,
                    ReplicationTactic.FF_DRIVER_FANOUT_REPLICATION
                );
            List<FfReplicationPlanCandidate> ranked = new ArrayList<>();
            for (ClusteredCandidate structuralCandidate : rankedStructural) {
                FfReplicationPlanCandidate candidate = byId.get(structuralCandidate.candidateId());
                if (candidate != null) {
                    ranked.add(candidate);
                }
            }
            return ranked;
        }

        private void setStructuralRank(int rank, int candidateCount) {
            StructuralRanker.putStructuralRankEvidence(
                score.components,
                structuralCandidate(),
                rank,
                candidateCount
            );
        }

        private void setFinalSelectedRank(int rank) {
            score.components.put("final_selected_rank", rank);
        }

        private String toPlanJson(
            PlanJsonBuilder builder,
            int candidateRank,
            int candidateObjectPoolCount,
            Map<String, Object> ffSearchSummary
        ) {
            Map<String, Object> metadata = new LinkedHashMap<>();
            metadata.put("planner_score", score.score);
            metadata.put("candidate_rank", candidateRank);
            metadata.put("geometry_rank", score.components.get("geometry_rank"));
            metadata.put("final_selected_rank", candidateRank);
            putStructuralMetadata(metadata, score.components);
            metadata.put("candidate_object_pool_count", candidateObjectPoolCount);
            metadata.put("planner_score_components", score.components);
            metadata.put("ff_search_summary", ffSearchSummary);
            metadata.put("fallback_baseline_only", fallbackBaselineOnly);
            List<String> reasonTags = new ArrayList<>(List.of(
                "ff_driver_fanout_candidate",
                "ranked_physical_benefit_candidate",
                "timing_region_balanced_v1",
                "rw_source_identity_revalidated"
            ));
            if (fallbackBaselineOnly) {
                reasonTags.add("fanout_optimization_fallback_baseline_candidate");
            }
            Object admission = score.components.get("pre_apply_admission");
            if ("site_local_d_try_then_prove".equals(admission)) {
                reasonTags.add("site_local_d_try_then_prove");
            }
            return builder.build(
                sourceCellName,
                sourceNetName,
                driverPin,
                placementTargets.size(),
                partition,
                placementTargetMaps(placementTargets),
                Map.of(),
                reasonTags,
                metadata
            );
        }

        private ClusteredCandidate structuralCandidate() {
            String tieBreaker = sourceCellName
                + "|"
                + sourceNetName
                + "|"
                + partition.partitionKey()
                + "|"
                + ReplicationCandidateEnvelope.placementTieBreaker(placementTargets);
            StructuralImpact impact = StructuralImpact
                .builder(structuralImpactClass())
                .criticalPathRank(
                    (int) Math.round(numericComponent(score.components, "critical_path_index"))
                )
                .movedCriticalSinkCount(partition.criticalSinkMovedToReplica() ? 1 : 0)
                .sourceFanoutDrop(partition.replicaGroupPins.size())
                .sourceSpanDrop(StructuralRanker.sourceSpanDropClass(
                    numericComponent(score.components, "predicted_route_span_reduction")
                ))
                .placementQualityClass(StructuralRanker.placementQualityClass(
                    numericComponent(score.components, "placement_quality_score")
                ))
                .boundaryRepairClass(StructuralRanker.boundaryRepairClass(
                    numericComponent(score.components, "average_boundary_route_cost_per_replica")
                ))
                .build();
            return new ClusteredCandidate(
                "ff|" + tieBreaker,
                ReplicationTactic.FF_DRIVER_FANOUT_REPLICATION,
                FunctionalProof.safe(),
                impact,
                EditSize.of(
                    Math.max(1, placementTargets.size()),
                    Math.max(1, placementTargets.size()),
                    partition.replicaGroupPins.size(),
                    partition.replicaGroupPins.size()
                ),
                CandidatePlanFactory.EMPTY,
                tieBreaker,
                Map.of(
                    "sandbox_family_key",
                    "ff|" + sourceNetName + "|" + partition.partitionKey()
                )
            );
        }

        private StructuralImpactClass structuralImpactClass() {
            return StructuralRanker.impactClass(
                partition.criticalSinkMovedToReplica(),
                String.valueOf(score.components.getOrDefault("path_impact_proof_kind", ""))
            );
        }
    }

    private static void putStructuralMetadata(
        Map<String, Object> metadata,
        Map<String, Object> components
    ) {
        metadata.put("structural_rank_policy", components.getOrDefault("structural_rank_policy", ""));
        metadata.put("structural_impact_class", components.getOrDefault("structural_impact_class", ""));
        metadata.put("critical_path_rank", components.getOrDefault("critical_path_rank", 0));
        metadata.put("source_fanout_drop", components.getOrDefault("source_fanout_drop", 0));
        metadata.put("source_span_drop", components.getOrDefault("source_span_drop", 0));
        metadata.put("placement_quality_class", components.getOrDefault("placement_quality_class", 0));
        metadata.put("boundary_repair_class", components.getOrDefault("boundary_repair_class", 0));
        metadata.put("edit_size", components.getOrDefault("edit_size", Map.of()));
        metadata.put("structural_rank", components.getOrDefault("structural_rank", 0));
        metadata.put(
            "tactic_local_structural_rank",
            components.getOrDefault("tactic_local_structural_rank", 0)
        );
    }

    public static final class ControlledFfPlanAssessment {
        public final boolean accepted;
        public final String rejectionReason;
        public final String message;
        public final Map<String, Object> components;

        private ControlledFfPlanAssessment(
            boolean accepted,
            String rejectionReason,
            String message,
            Map<String, Object> components
        ) {
            this.accepted = accepted;
            this.rejectionReason = rejectionReason;
            this.message = message;
            this.components = new LinkedHashMap<>(components);
        }

        public static ControlledFfPlanAssessment accepted(
            Map<String, Object> components
        ) {
            return new ControlledFfPlanAssessment(true, "", "", components);
        }

        public static ControlledFfPlanAssessment rejected(
            String rejectionReason,
            String message,
            Map<String, Object> components
        ) {
            return new ControlledFfPlanAssessment(
                false,
                rejectionReason,
                message,
                components
            );
        }
    }
}
