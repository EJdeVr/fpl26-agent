package com.fpl26.rw.edit.ff;

import com.fpl26.rw.context.WorkerTimingContext;
import com.fpl26.rw.edit.CandidatePlanFactory;
import com.fpl26.rw.edit.BoundaryEvidence.BoundaryNetEvidence;
import com.fpl26.rw.edit.ClusteredCandidate;
import com.fpl26.rw.edit.EditSize;
import com.fpl26.rw.edit.FunctionalProof;
import com.fpl26.rw.edit.PlacementSearch.FfPlacementTargetIndex;
import com.fpl26.rw.edit.PlacementSearch.SiteCentroid;
import com.fpl26.rw.edit.PlacementSearch.SitePoint;
import com.fpl26.rw.edit.ReplicationModels.PinNetEvidence;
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
import com.fpl26.rw.sandbox.BurdenProbePath;
import com.fpl26.rw.sandbox.ControlledFfCloneOp;
import com.fpl26.rw.sandbox.NetRemap;
import com.fpl26.rw.sandbox.PathPinRemap;
import com.fpl26.rw.sandbox.RouteRepairScopeSpec;
import com.fpl26.rw.sandbox.SandboxAffectedBranchKind;
import com.fpl26.rw.sandbox.SandboxAffectedBranchSeed;
import com.fpl26.rw.sandbox.SandboxEditPlan;
import com.fpl26.rw.sandbox.SandboxTimingIntent;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.device.BEL;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.SiteTypeEnum;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static com.fpl26.rw.edit.BoundaryEvidence.boundaryNetEvidenceWithoutTarget;
import static com.fpl26.rw.edit.NetSafety.safeVivadoRepairNet;
import static com.fpl26.rw.edit.NetSafety.staticLike;
import static com.fpl26.rw.edit.PlacementSearch.belLocalPlacementQualityScore;
import static com.fpl26.rw.edit.PlacementSearch.centroidPoint;
import static com.fpl26.rw.edit.PlacementSearch.compatiblePlacementsForPhysicalFamily;
import static com.fpl26.rw.edit.PlacementSearch.dominantClockRegion;
import static com.fpl26.rw.edit.PlacementSearch.findFlipFlopPlacementTargetAlternatives;
import static com.fpl26.rw.edit.PlacementSearch.isFabricSliceSite;
import static com.fpl26.rw.edit.PlacementSearch.meanDistance;
import static com.fpl26.rw.edit.PlacementSearch.placementTargetLegalityRejectionReason;
import static com.fpl26.rw.edit.PlacementSearch.placementTargetMaps;
import static com.fpl26.rw.edit.PlacementSearch.siteClockRegion;
import static com.fpl26.rw.edit.PlacementSearch.sinkBoundingSpan;
import static com.fpl26.rw.edit.PlacementSearch.totalDistance;
import static com.fpl26.rw.edit.PostMutationEvidence.connectedNetNameStrict;
import static com.fpl26.rw.edit.PostMutationEvidence.pinNetEvidence;
import static com.fpl26.rw.edit.ff.FfBoundaryPlanner.boundaryNetForFfPin;
import static com.fpl26.rw.edit.ff.FfBoundaryPlanner.controlledFfBoundaryCostComponents;
import static com.fpl26.rw.edit.ff.FfBoundaryPlanner.controlledFfBoundaryPreconditionError;
import static com.fpl26.rw.edit.ff.FfBoundaryPlanner.dataSourceTopologyEvidence;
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
    private static final String FF_PARTITION_ORDERING_POLICY = "cheap_fmax_impact_v1";
    private static final String FF_PLACEMENT_ORDERING_POLICY =
        "cheap_quality_before_assessment_v1";
    private static final String FF_STREAMING_POLICY = "best_first_value_threshold_v1";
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

        default Map<String, Object> planningRootEvidence() {
            return Map.of();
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

        void recordControlledFfExactDuplicatePlanDeduped(Map<String, Object> evidence);

        void recordControlledFfPartitionFrontier(
            int rawPartitionCount,
            int orientedPartitionCount,
            int boundedPartitionCount
        );

        void recordControlledFfFeasibility(Map<String, Object> evidence);

        void recordControlledFfPlacementFrontier(
            SinkPartitionPlan partition,
            int generatedPlacementCount,
            int validPlacementCount,
            int keptPlacementCount,
            int capPerPartition,
            List<Map<String, Object>> keptPlacementEvidence,
            List<Map<String, Object>> droppedPlacementEvidence
        );

        void recordControlledFfStreaming(Map<String, Object> evidence);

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

    private static final class ControlledFfPlacementCandidate {
        private final List<PlacementTarget> targets;
        private final FfCandidateScore score;

        private ControlledFfPlacementCandidate(
            List<PlacementTarget> targets,
            FfCandidateScore score
        ) {
            this.targets = targets == null ? List.of() : List.copyOf(targets);
            this.score = score;
        }
    }

    private static final class PlacementFrontierSelection {
        private final List<ControlledFfPlacementCandidate> kept;
        private final Map<ControlledFfPlacementCandidate, String> selectionReasons;
        private final List<Map<String, Object>> droppedEvidence;

        private PlacementFrontierSelection(
            List<ControlledFfPlacementCandidate> kept,
            Map<ControlledFfPlacementCandidate, String> selectionReasons,
            List<Map<String, Object>> droppedEvidence
        ) {
            this.kept = kept == null ? List.of() : List.copyOf(kept);
            this.selectionReasons = selectionReasons == null
                ? Map.of()
                : Map.copyOf(selectionReasons);
            this.droppedEvidence = droppedEvidence == null
                ? List.of()
                : copyMapList(droppedEvidence);
        }

        private List<ControlledFfPlacementCandidate> kept() {
            return kept;
        }

        private List<Map<String, Object>> keptEvidence() {
            List<Map<String, Object>> evidence = new ArrayList<>();
            for (ControlledFfPlacementCandidate candidate : kept) {
                evidence.add(placementFrontierEvidence(
                    candidate,
                    "kept",
                    selectionReason(candidate)
                ));
            }
            return evidence;
        }

        private List<Map<String, Object>> droppedEvidence() {
            return droppedEvidence;
        }

        private String selectionReason(ControlledFfPlacementCandidate candidate) {
            String reason = selectionReasons.get(candidate);
            return reason == null || reason.isEmpty() ? "nondominated" : reason;
        }
    }

    private static final class FfFeasibility {
        private final boolean accepted;
        private final String reason;
        private final String message;
        private final Map<String, Object> evidence;

        private FfFeasibility(
            boolean accepted,
            String reason,
            String message,
            Map<String, Object> evidence
        ) {
            this.accepted = accepted;
            this.reason = safeString(reason);
            this.message = safeString(message);
            this.evidence = evidence == null
                ? Map.of()
                : new LinkedHashMap<>(evidence);
        }

        private static FfFeasibility accepted(Map<String, Object> evidence) {
            return new FfFeasibility(true, "", "", evidence);
        }

        private static FfFeasibility rejected(
            String reason,
            String message,
            Map<String, Object> evidence
        ) {
            return new FfFeasibility(false, reason, message, evidence);
        }

        private Map<String, Object> toMap() {
            Map<String, Object> result = new LinkedHashMap<>(evidence);
            result.put("status", accepted ? "accepted" : "rejected");
            result.put("reason", reason);
            result.put("message", message);
            return result;
        }
    }

    public static final class FfPlanningCache {
        private final Map<String, FfFeasibility> feasibilityByKey = new LinkedHashMap<>();
        private final Map<String, FfPlacementTargetIndex> placementIndexByKey =
            new LinkedHashMap<>();
        private final Map<String, List<List<PlacementTarget>>> placementAlternativesByKey =
            new LinkedHashMap<>();
        private final Map<String, ControlledFfPlanAssessment> assessmentByKey =
            new LinkedHashMap<>();
        private int sourceFeasibilityHits = 0;
        private int sourceFeasibilityMisses = 0;
        private int movableSinkClassificationHits = 0;
        private int movableSinkClassificationMisses = 0;
        private int partitionFeasibilityHits = 0;
        private int partitionFeasibilityMisses = 0;
        private int sourceSiteBelCheckHits = 0;
        private int sourceSiteBelCheckMisses = 0;
        private int placementIndexHits = 0;
        private int placementIndexMisses = 0;
        private int placementAlternativeHits = 0;
        private int placementAlternativeMisses = 0;
        private int planAssessmentHits = 0;
        private int planAssessmentMisses = 0;

        private FfFeasibility feasibility(
            Design design,
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered,
            CriticalNetEvidenceView evidence,
            List<SinkPartitionPlan> partitions,
            FfSourceClassEvidence ffSourceClass,
            ReplicationActionParams actionParams
        ) {
            String key = feasibilityKey(sourceNet, sourceCell, recovered, evidence, partitions);
            FfFeasibility cached = feasibilityByKey.get(key);
            if (cached != null) {
                sourceFeasibilityHits++;
                movableSinkClassificationHits++;
                partitionFeasibilityHits++;
                sourceSiteBelCheckHits++;
                return cached;
            }
            sourceFeasibilityMisses++;
            movableSinkClassificationMisses++;
            partitionFeasibilityMisses++;
            sourceSiteBelCheckMisses++;
            FfFeasibility computed = assessFfFeasibility(
                design,
                sourceNet,
                sourceCell,
                recovered,
                evidence,
                partitions,
                ffSourceClass,
                actionParams
            );
            feasibilityByKey.put(key, computed);
            return computed;
        }

        private FfPlacementTargetIndex placementIndex(
            Design design,
            Cell sourceCell,
            boolean onlyUseEmptySites
        ) {
            String key = placementIndexKey(sourceCell, onlyUseEmptySites);
            FfPlacementTargetIndex cached = placementIndexByKey.get(key);
            if (cached != null) {
                placementIndexHits++;
                return cached;
            }
            placementIndexMisses++;
            FfPlacementTargetIndex computed = FfPlacementTargetIndex.forSource(
                design,
                sourceCell,
                onlyUseEmptySites
            );
            placementIndexByKey.put(key, computed);
            return computed;
        }

        private List<List<PlacementTarget>> placementAlternatives(
            Design design,
            Cell sourceCell,
            ReplicationActionParams actionParams,
            SinkPartitionPlan partition,
            RecoveredSinkSet recovered,
            FfPlacementTargetIndex placementIndex,
            FfPlacementTargetIndex emptySitePlacementIndex,
            int maxAlternatives
        ) {
            String key = placementAlternativesKey(
                sourceCell,
                actionParams,
                partition,
                maxAlternatives
            );
            List<List<PlacementTarget>> cached = placementAlternativesByKey.get(key);
            if (cached != null) {
                placementAlternativeHits++;
                return copyPlacementAlternatives(cached);
            }
            placementAlternativeMisses++;
            List<List<PlacementTarget>> computed = ffPlacementFrontierTargetAlternatives(
                design,
                sourceCell,
                actionParams,
                partition,
                recovered,
                placementIndex,
                emptySitePlacementIndex,
                maxAlternatives
            );
            placementAlternativesByKey.put(key, copyPlacementAlternatives(computed));
            return computed;
        }

        private ControlledFfPlanAssessment assessment(
            Design design,
            Cell sourceCell,
            Net sourceNet,
            ReplicationActionParams actionParams,
            RecoveredSinkSet recovered,
            SinkPartitionPlan partition,
            List<PlacementTarget> targets
        ) {
            String key = assessmentKey(sourceCell, sourceNet, partition, targets);
            ControlledFfPlanAssessment cached = assessmentByKey.get(key);
            if (cached != null) {
                planAssessmentHits++;
                return cached.copy();
            }
            planAssessmentMisses++;
            ControlledFfPlanAssessment computed = controlledFfPlanAssessment(
                design,
                sourceCell,
                sourceNet,
                actionParams,
                recovered,
                partition,
                targets
            );
            assessmentByKey.put(key, computed.copy());
            return computed;
        }

        public Map<String, Object> toMap() {
            Map<String, Object> cache = new LinkedHashMap<>();
            cache.put("source_feasibility_hits", sourceFeasibilityHits);
            cache.put("source_feasibility_misses", sourceFeasibilityMisses);
            cache.put("movable_sink_classification_hits", movableSinkClassificationHits);
            cache.put("movable_sink_classification_misses", movableSinkClassificationMisses);
            cache.put("partition_feasibility_hits", partitionFeasibilityHits);
            cache.put("partition_feasibility_misses", partitionFeasibilityMisses);
            cache.put("source_site_bel_check_hits", sourceSiteBelCheckHits);
            cache.put("source_site_bel_check_misses", sourceSiteBelCheckMisses);
            cache.put("placement_index_hits", placementIndexHits);
            cache.put("placement_index_misses", placementIndexMisses);
            cache.put("placement_alternative_hits", placementAlternativeHits);
            cache.put("placement_alternative_misses", placementAlternativeMisses);
            cache.put("plan_assessment_hits", planAssessmentHits);
            cache.put("plan_assessment_misses", planAssessmentMisses);
            cache.put("source_feasibility_key_count", feasibilityByKey.size());
            cache.put("placement_index_key_count", placementIndexByKey.size());
            cache.put("placement_alternative_key_count", placementAlternativesByKey.size());
            cache.put("plan_assessment_key_count", assessmentByKey.size());
            return cache;
        }

        private static String feasibilityKey(
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered,
            CriticalNetEvidenceView evidence,
            List<SinkPartitionPlan> partitions
        ) {
            return sourceKey(sourceCell, sourceNet)
                + "|critical="
                + (evidence == null ? "" : safeString(evidence.sinkPinName()))
                + "|sinks="
                + stableStrings(recovered == null ? List.of() : recovered.logicalPins)
                + "|partitions="
                + partitionKeys(partitions);
        }

        private static String placementIndexKey(Cell sourceCell, boolean onlyUseEmptySites) {
            return cellKey(sourceCell) + "|empty=" + onlyUseEmptySites;
        }

        private static String placementAlternativesKey(
            Cell sourceCell,
            ReplicationActionParams actionParams,
            SinkPartitionPlan partition,
            int maxAlternatives
        ) {
            return cellKey(sourceCell)
                + "|partition="
                + (partition == null ? "" : partition.partitionKey())
                + "|only_empty="
                + (actionParams != null && actionParams.onlyUseEmptySites)
                + "|max="
                + Math.max(0, maxAlternatives);
        }

        private static String assessmentKey(
            Cell sourceCell,
            Net sourceNet,
            SinkPartitionPlan partition,
            List<PlacementTarget> targets
        ) {
            return sourceKey(sourceCell, sourceNet)
                + "|partition="
                + (partition == null ? "" : partition.partitionKey())
                + "|placements="
                + ReplicationCandidateEnvelope.placementTieBreaker(targets);
        }

        private static String sourceKey(Cell sourceCell, Net sourceNet) {
            return cellKey(sourceCell)
                + "|"
                + (sourceNet == null ? "" : safeString(sourceNet.getName()));
        }

        private static String cellKey(Cell sourceCell) {
            return sourceCell == null ? "" : safeString(sourceCell.getName());
        }

        private static String partitionKeys(List<SinkPartitionPlan> partitions) {
            List<String> keys = new ArrayList<>();
            if (partitions != null) {
                for (SinkPartitionPlan partition : partitions) {
                    if (partition != null) {
                        keys.add(partition.partitionKey());
                    }
                }
            }
            keys.sort(String::compareTo);
            return String.join(",", keys);
        }

        private static String stableStrings(List<String> values) {
            List<String> clean = new ArrayList<>();
            if (values != null) {
                for (String value : values) {
                    if (value != null && !value.isEmpty()) {
                        clean.add(value);
                    }
                }
            }
            clean.sort(String::compareTo);
            return String.join(",", clean);
        }

        private static List<List<PlacementTarget>> copyPlacementAlternatives(
            List<List<PlacementTarget>> alternatives
        ) {
            if (alternatives == null || alternatives.isEmpty()) {
                return List.of();
            }
            List<List<PlacementTarget>> copy = new ArrayList<>();
            for (List<PlacementTarget> alternative : alternatives) {
                copy.add(alternative == null ? List.of() : List.copyOf(alternative));
            }
            return List.copyOf(copy);
        }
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
        List<FfReplicationPlanCandidate> ffCandidates,
        FfPlanningCache planningCache
    ) {
        FfPlanningCache cache = planningCache == null
            ? new FfPlanningCache()
            : planningCache;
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
        int rawPartitionCount = ffPartitions.size();
        ffPartitions = orientFfPartitionsForCriticalSink(ffPartitions);
        int orientedPartitionCount = ffPartitions.size();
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
        ffPartitions = rankFfPartitionsForAssessment(
            sourceNet,
            sourceCell,
            recovered,
            evidence,
            ffPartitions
        );
        diagnostics.recordControlledFfPartitionFrontier(
            rawPartitionCount,
            orientedPartitionCount,
            ffPartitions.size()
        );
        FfFeasibility ffFeasibility = cache.feasibility(
            design,
            sourceNet,
            sourceCell,
            recovered,
            evidence,
            ffPartitions,
            ffSourceClass,
            actionParams
        );
        Map<String, Object> ffFeasibilityEvidence = ffFeasibility.toMap();
        diagnostics.recordControlledFfFeasibility(ffFeasibilityEvidence);
        if (!ffFeasibility.accepted) {
            diagnostics.reject(
                ffFeasibility.reason,
                ffFeasibility.message,
                evidence,
                sourceNet,
                sourceCell,
                recovered,
                Map.of("ff_feasibility", ffFeasibilityEvidence)
            );
            return true;
        }
        FfPlacementTargetIndex ffPlacementIndex = cache.placementIndex(
            design,
            sourceCell,
            actionParams.onlyUseEmptySites
        );
        diagnostics.recordPlacementIndexAccess(ffPlacementIndex, sourceCell);
        FfPlacementTargetIndex emptySitePlacementIndex = null;
        if (!actionParams.onlyUseEmptySites) {
            emptySitePlacementIndex = cache.placementIndex(
                design,
                sourceCell,
                true
            );
            diagnostics.recordPlacementIndexAccess(emptySitePlacementIndex, sourceCell);
        }
        int acceptedControlledBeforeSource = ffCandidates.size();
        Set<String> retainedExactPlanKeys = ffExactPlanKeys(ffCandidates);
        FfReplicationPlanCandidate fallbackBaselineCandidate = null;
        int placementAlternativesPerPartition =
            placementAlternativesPerPartition(actionParams, ffPartitions.size());
        int placementFrontierCapPerPartition =
            placementFrontierCapPerPartition(actionParams);
        int placementFrontierSearchAlternativesPerPartition =
            placementFrontierSearchAlternativesPerPartition(
                actionParams,
                placementAlternativesPerPartition,
                placementFrontierCapPerPartition
            );
        for (SinkPartitionPlan ffPartition : ffPartitions) {
            long placementSearchStarted = System.nanoTime();
            List<List<PlacementTarget>> targetAlternatives =
                cache.placementAlternatives(
                    design,
                    sourceCell,
                    actionParams,
                    ffPartition,
                    recovered,
                    ffPlacementIndex,
                    emptySitePlacementIndex,
                    placementFrontierSearchAlternativesPerPartition
                );
            diagnostics.recordPlacementAlternativeSearch(
                placementSearchStarted,
                targetAlternatives.size()
            );
            diagnostics.recordControlledFfSinkPartitionEvaluated(
                targetAlternatives.size()
            );
            int partitionRank = ffPartitionRank(ffPartition, ffPartitions);
            Map<String, Object> partitionOrderingEvidence =
                ffPartitionOrderingEvidence(
                    sourceNet,
                    sourceCell,
                    recovered,
                    evidence,
                    ffPartition,
                    partitionRank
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
                    partitionOrderingEvidence
                );
                continue;
            }
            List<ControlledFfPlacementCandidate> validPlacementCandidates =
                new ArrayList<>();
            int placementPreAssessmentRank = 0;
            boolean streamingStopped = false;
            String streamingStopReason = "";
            double streamingStopThreshold = Double.NaN;
            double streamingStopNextScore = Double.NaN;
            for (List<PlacementTarget> targets : targetAlternatives) {
                placementPreAssessmentRank++;
                Map<String, Object> placementOrderingEvidence =
                    ffPlacementOrderingEvidence(
                        design,
                        sourceCell,
                        recovered,
                        ffPartition,
                        targets,
                        placementPreAssessmentRank
                    );
                diagnostics.recordControlledFfCandidateEvaluated();
                long assessmentStarted = System.nanoTime();
                ControlledFfPlanAssessment assessment =
                    cache.assessment(
                        design,
                        sourceCell,
                        sourceNet,
                        actionParams,
                        recovered,
                        ffPartition,
                        targets
                    );
                diagnostics.recordControlledFfAssessment(assessmentStarted);
                assessment.components.putAll(partitionOrderingEvidence);
                assessment.components.putAll(placementOrderingEvidence);
                putPlanningRootEvidence(assessment.components, evidence);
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
                String productionApplyMethod = ffProductionApplyMethodContract(
                    assessment.components
                );
                String exactPlanKey = ffExactPlanKey(
                    sourceCell.getName(),
                    sourceNet.getName(),
                    evidence.sourcePinName(),
                    ffPartition,
                    targets,
                    productionApplyMethod
                );
                assessment.components.put("ff_exact_plan_key", exactPlanKey);
                assessment.components.put(
                    "ff_exact_plan_dedupe_policy",
                    "source_partition_replica_placement_apply_method_v1"
                );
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
                score.components.put("ff_exact_plan_key", exactPlanKey);
                score.components.put(
                    "ff_exact_plan_dedupe_policy",
                    "source_partition_replica_placement_apply_method_v1"
                );
                if (!retainedExactPlanKeys.add(exactPlanKey)) {
                    Map<String, Object> duplicateEvidence = new LinkedHashMap<>(
                        score.components
                    );
                    duplicateEvidence.put(
                        "ff_exact_duplicate_plan_deduped",
                        true
                    );
                    duplicateEvidence.put(
                        "ff_exact_duplicate_plan_dedupe_reason",
                        "same_source_partition_replica_placement_apply_method"
                    );
                    diagnostics.recordControlledFfExactDuplicatePlanDeduped(
                        duplicateEvidence
                    );
                    continue;
                }
                validPlacementCandidates.add(new ControlledFfPlacementCandidate(
                    targets,
                    score
                ));
                FfStreamingDecision streamingDecision = ffStreamingStopDecision(
                    design,
                    sourceCell,
                    recovered,
                    ffPartition,
                    validPlacementCandidates,
                    placementFrontierCapPerPartition,
                    targetAlternatives,
                    placementPreAssessmentRank
                );
                if (streamingDecision.stop()) {
                    streamingStopped = true;
                    streamingStopReason = streamingDecision.reason();
                    streamingStopThreshold = streamingDecision.threshold();
                    streamingStopNextScore = streamingDecision.nextScore();
                    break;
                }
            }
            diagnostics.recordControlledFfStreaming(ffStreamingEvidence(
                ffPartition,
                partitionRank,
                targetAlternatives.size(),
                placementPreAssessmentRank,
                validPlacementCandidates.size(),
                placementFrontierCapPerPartition,
                streamingStopped,
                streamingStopReason,
                streamingStopThreshold,
                streamingStopNextScore
            ));
            PlacementFrontierSelection frontierSelection =
                selectControlledFfPlacementFrontier(
                    validPlacementCandidates,
                    placementFrontierCapPerPartition
                );
            diagnostics.recordControlledFfPlacementFrontier(
                ffPartition,
                targetAlternatives.size(),
                validPlacementCandidates.size(),
                frontierSelection.kept().size(),
                placementFrontierCapPerPartition,
                frontierSelection.keptEvidence(),
                frontierSelection.droppedEvidence()
            );
            int frontierRank = 0;
            for (ControlledFfPlacementCandidate frontierCandidate : frontierSelection.kept()) {
                frontierRank++;
                frontierCandidate.score.components.put(
                    "ff_placement_frontier_policy",
                    "nondominated_existing_metrics_v1"
                );
                frontierCandidate.score.components.put(
                    "ff_placement_frontier_rank",
                    frontierRank
                );
                frontierCandidate.score.components.put(
                    "ff_placement_frontier_selection_reason",
                    frontierSelection.selectionReason(frontierCandidate)
                );
                frontierCandidate.score.components.put(
                    "ff_placement_frontier_generated_count",
                    targetAlternatives.size()
                );
                frontierCandidate.score.components.put(
                    "ff_placement_frontier_valid_count",
                    validPlacementCandidates.size()
                );
                frontierCandidate.score.components.put(
                    "ff_placement_frontier_kept_count",
                    frontierSelection.kept().size()
                );
                frontierCandidate.score.components.put(
                    "ff_placement_frontier_cap_per_partition",
                    placementFrontierCapPerPartition
                );
                ffCandidates.add(new FfReplicationPlanCandidate(
                    sourceCell.getName(),
                    sourceNet.getName(),
                    evidence.sourcePinName(),
                    ffPartition,
                    frontierCandidate.targets,
                    frontierCandidate.score,
                    false,
                    actionParams
                ));
                diagnostics.recordControlledFfCandidateAccepted(
                    frontierCandidate.score.components
                );
            }
        }
        if (
            ffCandidates.size() == acceptedControlledBeforeSource
                && fallbackBaselineCandidate != null
                && retainedExactPlanKeys.add(ffExactPlanKey(fallbackBaselineCandidate))
        ) {
            ffCandidates.add(fallbackBaselineCandidate);
            diagnostics.recordFanoutOptimizationFallbackCandidateAccepted();
        }
        return true;
    }

    private static FfFeasibility assessFfFeasibility(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        RecoveredSinkSet recovered,
        CriticalNetEvidenceView evidence,
        List<SinkPartitionPlan> partitions,
        FfSourceClassEvidence ffSourceClass,
        ReplicationActionParams actionParams
    ) {
        Map<String, Object> result = new LinkedHashMap<>();
        String sourceNetName = sourceNet == null ? "" : safeString(sourceNet.getName());
        String sourceCellName = sourceCell == null ? "" : safeString(sourceCell.getName());
        String criticalSinkPin = evidence == null ? "" : safeString(evidence.sinkPinName());
        int totalSinkCount = recovered == null ? 0 : recovered.logicalPins.size();
        int movableDataSinkCount = 0;
        if (recovered != null) {
            for (String logicalPin : recovered.logicalPins) {
                if (!FfSourceClassifier.isControlLogicalSinkPin(logicalPin)) {
                    movableDataSinkCount++;
                }
            }
        }
        boolean criticalSinkControlLike =
            !criticalSinkPin.isEmpty()
                && FfSourceClassifier.isControlLogicalSinkPin(criticalSinkPin);
        boolean criticalSinkRecovered =
            recovered != null && recovered.logicalPins.contains(criticalSinkPin);
        boolean criticalSinkMovable = false;
        boolean anyDataReplicaSink = false;
        int partitionsMovingCriticalSink = 0;
        if (partitions != null) {
            for (SinkPartitionPlan partition : partitions) {
                if (partition == null) {
                    continue;
                }
                if (
                    !criticalSinkPin.isEmpty()
                        && partition.replicaGroupPins.contains(criticalSinkPin)
                        && !criticalSinkControlLike
                ) {
                    criticalSinkMovable = true;
                    partitionsMovingCriticalSink++;
                }
                for (String pin : partition.replicaGroupPins) {
                    if (!FfSourceClassifier.isControlLogicalSinkPin(pin)) {
                        anyDataReplicaSink = true;
                        break;
                    }
                }
            }
        }
        result.put("source_cell", sourceCellName);
        result.put("source_net", sourceNetName);
        result.put("source_supported_ff", isSupportedFlipFlop(sourceCell));
        result.put("source_net_clock", sourceNet != null && sourceNet.isClockNet());
        result.put("source_net_static", sourceNet != null && sourceNet.isStaticNet());
        result.put("source_net_static_like", staticLike(sourceNetName));
        result.put("source_cell_site", sourceCell == null ? "" : safeString(sourceCell.getSiteName()));
        result.put("source_cell_bel", sourceCell == null ? "" : safeString(sourceCell.getBELName()));
        result.put("sink_count", totalSinkCount);
        result.put("movable_data_sink_count", movableDataSinkCount);
        result.put("critical_sink_pin", criticalSinkPin);
        result.put("critical_sink_control_like", criticalSinkControlLike);
        result.put("critical_sink_recovered", criticalSinkRecovered);
        result.put("critical_sink_movable", criticalSinkMovable);
        result.put("partitions_moving_critical_sink", partitionsMovingCriticalSink);
        result.put("partition_count", partitions == null ? 0 : partitions.size());
        result.put("any_data_replica_sink", anyDataReplicaSink);
        result.put(
            "ff_source_classification",
            ffSourceClass == null ? "" : safeString(ffSourceClass.classification)
        );
        result.put(
            "ff_source_name_only_suspicion",
            ffSourceClass != null && ffSourceClass.isNameOnlySuspicion()
        );
        if (!isSupportedFlipFlop(sourceCell)) {
            return FfFeasibility.rejected(
                "ff_feasibility_unsupported_source",
                "FF feasibility requires a supported FF source",
                result
            );
        }
        if (sourceNet == null || sourceNet.isClockNet() || sourceNet.isStaticNet() || staticLike(sourceNetName)) {
            return FfFeasibility.rejected(
                "ff_feasibility_source_net_not_data_like",
                "FF feasibility rejected source net that is missing, clock, or static-like",
                result
            );
        }
        if (ffSourceClass != null && ffSourceClass.isStructuralHardReject()) {
            return FfFeasibility.rejected(
                "ff_feasibility_source_class_hard_reject",
                ffSourceClass.message,
                result
            );
        }
        if (movableDataSinkCount <= 0) {
            return FfFeasibility.rejected(
                "ff_feasibility_no_movable_data_sink",
                "FF feasibility found no movable data-like sinks",
                result
            );
        }
        if (criticalSinkControlLike) {
            return FfFeasibility.rejected(
                "ff_feasibility_critical_sink_not_data_like",
                "FF feasibility rejected control-like critical sink",
                result
            );
        }
        if (!anyDataReplicaSink) {
            return FfFeasibility.rejected(
                "ff_feasibility_no_data_replica_partition",
                "FF feasibility found no partition that moves a data-like sink",
                result
            );
        }
        Map<SiteTypeEnum, Set<String>> compatiblePlacements =
            compatiblePlacementsForPhysicalFamily(design, sourceCell);
        int compatibleBelCount = 0;
        for (Set<String> bels : compatiblePlacements.values()) {
            compatibleBelCount += bels == null ? 0 : bels.size();
        }
        result.put("compatible_site_type_count", compatiblePlacements.size());
        result.put("compatible_bel_count", compatibleBelCount);
        if (compatibleBelCount <= 0) {
            return FfFeasibility.rejected(
                "ff_feasibility_no_compatible_ff_placement_region",
                "FF feasibility found no compatible FF site/BEL family for the source",
                result
            );
        }
        PinNetEvidence dataPinEvidence = pinNetEvidence(design, sourceCellName, "D");
        Net dataNet = boundaryNetForFfPin(design, sourceCell, "D");
        BoundaryNetEvidence dataBoundary = boundaryNetEvidenceWithoutTarget(
            design,
            sourceCell,
            "D",
            dataPinEvidence,
            dataNet
        );
        Map<String, Object> dataSourceEvidence =
            dataSourceTopologyEvidence(design, sourceCell, dataNet, dataBoundary);
        result.put("data_boundary_net", dataBoundary.netName);
        result.put("data_boundary_classification", dataBoundary.classification);
        result.put("data_boundary_failure_reason", dataBoundary.failureReason);
        result.put("data_boundary_resolved_net", dataBoundary.resolvedNet);
        result.put("data_boundary_static_net", dataBoundary.staticNet);
        result.put("data_boundary_clock_net", dataBoundary.clockNet);
        result.put("data_boundary_control_like_net", dataBoundary.controlLikeNet);
        result.put("data_boundary_fixed_route", dataBoundary.fixedRoute);
        result.put("data_boundary_has_physical_source", dataBoundary.hasPhysicalSource);
        result.put("data_boundary_has_physical_sinks", dataBoundary.hasPhysicalSinks);
        result.put("data_boundary_has_pips", dataBoundary.hasPips);
        result.put("data_boundary_pip_count", dataBoundary.pipCount);
        result.put("data_boundary_physical_sink_count", dataBoundary.physicalSinkCount);
        result.put("data_boundary_site_local_only", dataBoundary.siteLocalOnly);
        result.put(
            "data_boundary_inter_site_route_evidence",
            dataBoundary.interSiteRouteEvidence
        );
        result.put(
            "data_source_classification",
            safeString(String.valueOf(dataSourceEvidence.getOrDefault("classification", "")))
        );
        result.put(
            "data_source_planner_decision",
            safeString(String.valueOf(dataSourceEvidence.getOrDefault("planner_decision", "")))
        );
        result.put("data_source_topology_evidence", dataSourceEvidence);
        if (!dataBoundary.resolvedNet) {
            return FfFeasibility.rejected(
                "ff_feasibility_unresolved_d_boundary",
                "FF feasibility could not resolve the source FF D boundary net",
                result
            );
        }
        if (
            dataBoundary.fixedRoute
                || dataBoundary.staticNet
                || dataBoundary.staticLikeNet
                || dataBoundary.clockNet
                || dataBoundary.clockLikeNet
                || dataBoundary.controlLikeNet
        ) {
            return FfFeasibility.rejected(
                "ff_feasibility_unsafe_d_boundary",
                "FF feasibility rejected unsafe source FF D boundary",
                result
            );
        }
        boolean localLutTryThenProve =
            "local_lut_source".equals(dataSourceEvidence.get("classification"))
                && "compound_ff_clone_required".equals(
                    dataSourceEvidence.get("planner_decision")
                );
        boolean siteLocalOrUnroutedBoundary =
            dataBoundary.siteLocalOnly
                || "site_local_or_unrouted_boundary".equals(dataBoundary.classification)
                || "site_local_boundary_net".equals(dataBoundary.classification);
        result.put("data_boundary_local_lut_try_then_prove_allowed", localLutTryThenProve);
        if (siteLocalOrUnroutedBoundary && !localLutTryThenProve) {
            return FfFeasibility.rejected(
                "ff_feasibility_site_local_or_unrouted_d_boundary_not_cloneable",
                "FF feasibility rejected site-local/unrouted D boundary before placement enumeration",
                result
            );
        }
        result.put("accepted_reason", "cheap_ff_feasibility_passed");
        return FfFeasibility.accepted(result);
    }

    private static void putPlanningRootEvidence(
        Map<String, Object> components,
        CriticalNetEvidenceView evidence
    ) {
        if (components == null || evidence == null) {
            return;
        }
        Map<String, Object> planningRootEvidence = evidence.planningRootEvidence();
        if (planningRootEvidence == null || planningRootEvidence.isEmpty()) {
            return;
        }
        components.putAll(planningRootEvidence);
    }

    private static List<SinkPartitionPlan> rankFfPartitionsForAssessment(
        Net sourceNet,
        Cell sourceCell,
        RecoveredSinkSet recovered,
        CriticalNetEvidenceView evidence,
        List<SinkPartitionPlan> partitions
    ) {
        if (partitions == null || partitions.isEmpty()) {
            return List.of();
        }
        List<SinkPartitionPlan> ranked = new ArrayList<>(partitions);
        ranked.sort(
            Comparator
                .comparingDouble((SinkPartitionPlan partition) ->
                    ffPartitionOrderingScore(
                        sourceNet,
                        sourceCell,
                        recovered,
                        evidence,
                        partition
                    )
                )
                .reversed()
                .thenComparing(SinkPartitionPlan::partitionKey)
        );
        return List.copyOf(ranked);
    }

    private static int ffPartitionRank(
        SinkPartitionPlan partition,
        List<SinkPartitionPlan> rankedPartitions
    ) {
        if (partition == null || rankedPartitions == null) {
            return 0;
        }
        String key = partition.partitionKey();
        for (int index = 0; index < rankedPartitions.size(); index++) {
            SinkPartitionPlan candidate = rankedPartitions.get(index);
            if (candidate != null && candidate.partitionKey().equals(key)) {
                return index + 1;
            }
        }
        return 0;
    }

    private static Map<String, Object> ffPartitionOrderingEvidence(
        Net sourceNet,
        Cell sourceCell,
        RecoveredSinkSet recovered,
        CriticalNetEvidenceView evidence,
        SinkPartitionPlan partition,
        int rank
    ) {
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("ff_partition_ordering_policy", FF_PARTITION_ORDERING_POLICY);
        result.put("ff_partition_rank", Math.max(0, rank));
        result.put(
            "ff_partition_ordering_score",
            roundedSignedMetric(
                ffPartitionOrderingScore(
                    sourceNet,
                    sourceCell,
                    recovered,
                    evidence,
                    partition
                )
            )
        );
        result.put(
            "ff_partition_moves_critical_sink",
            partition != null && partition.criticalSinkMovedToReplica()
        );
        result.put(
            "ff_partition_true_worst_context",
            evidence != null && evidence.criticalPathSlackDeficitPs() <= 0.001
        );
        result.put(
            "ff_partition_path_index_one_context",
            evidence != null && evidence.criticalPathIndex() == 1
        );
        result.put(
            "ff_partition_best_slack_deficit_ps",
            evidence == null
                ? 0.0
                : roundedMetric(Math.max(0.0, evidence.criticalPathSlackDeficitPs()))
        );
        result.put(
            "ff_partition_moved_sink_count",
            partition == null ? 0 : partition.replicaGroupPins.size()
        );
        result.put(
            "ff_partition_original_sink_count",
            partition == null ? 0 : partition.originalGroupPins.size()
        );
        result.put(
            "ff_partition_replica_count",
            partition == null ? 0 : partition.replicaGroupPinSets.size()
        );
        result.put(
            "ff_partition_fanout_relief_score",
            roundedScore(ffPartitionFanoutReliefScore(partition, recovered))
        );
        result.put(
            "ff_partition_sink_spread_score",
            roundedScore(ffPartitionSinkSpreadScore(partition, recovered))
        );
        result.put(
            "ff_partition_data_sink_safety_score",
            roundedScore(ffPartitionDataSinkSafetyScore(partition))
        );
        result.put(
            "ff_partition_boundary_burden_score",
            roundedScore(ffPartitionBoundaryBurdenScore(partition))
        );
        return result;
    }

    private static double ffPartitionOrderingScore(
        Net sourceNet,
        Cell sourceCell,
        RecoveredSinkSet recovered,
        CriticalNetEvidenceView evidence,
        SinkPartitionPlan partition
    ) {
        if (partition == null || recovered == null) {
            return 0.0;
        }
        double slackDeficitPs = evidence == null
            ? 0.0
            : Math.max(0.0, evidence.criticalPathSlackDeficitPs());
        double criticalityScore = 1.0 / (1.0 + (slackDeficitPs / 100.0));
        boolean trueWorst =
            evidence != null && evidence.criticalPathSlackDeficitPs() <= 0.001;
        boolean pathIndexOne = evidence != null && evidence.criticalPathIndex() == 1;
        double fanoutRelief = ffPartitionFanoutReliefScore(partition, recovered);
        double sinkSpread = ffPartitionSinkSpreadScore(partition, recovered);
        double balance = ffPartitionBalanceScore(partition, recovered);
        double dataSafety = ffPartitionDataSinkSafetyScore(partition);
        double boundaryBurden = ffPartitionBoundaryBurdenScore(partition);
        double sourceFanoutScore = sourceNet == null
            ? 0.0
            : bounded(
                Math.log1p(Math.max(sourceNet.getFanOut(), recovered.logicalPins.size()))
                    / Math.log1p(Math.max(2, recovered.logicalPins.size()))
            );
        double supportedSourceBonus = isSupportedFlipFlop(sourceCell) ? 1.0 : 0.0;
        return (
            (partition.criticalSinkMovedToReplica() ? 1000.0 : 0.0)
                + (trueWorst ? 350.0 : 0.0)
                + (pathIndexOne ? 150.0 : 0.0)
                + (criticalityScore * 120.0)
                + (fanoutRelief * 90.0)
                + (sinkSpread * 70.0)
                + (balance * 35.0)
                + (dataSafety * 30.0)
                + (sourceFanoutScore * 20.0)
                + (supportedSourceBonus * 10.0)
                + (boundaryBurden * 15.0)
        );
    }

    private static double ffPartitionFanoutReliefScore(
        SinkPartitionPlan partition,
        RecoveredSinkSet recovered
    ) {
        if (partition == null || recovered == null || recovered.logicalPins.isEmpty()) {
            return 0.0;
        }
        return bounded(
            partition.replicaGroupPins.size()
                / (double) Math.max(1, recovered.logicalPins.size())
        );
    }

    private static double ffPartitionSinkSpreadScore(
        SinkPartitionPlan partition,
        RecoveredSinkSet recovered
    ) {
        if (partition == null || recovered == null || recovered.sinkSiteEvidence.isEmpty()) {
            return 0.0;
        }
        SiteCentroid originalCentroid = centroidPoint(
            partition.originalGroupPins,
            recovered.sinkSiteEvidence
        );
        SiteCentroid replicaCentroid = centroidPoint(
            partition.replicaGroupPins,
            recovered.sinkSiteEvidence
        );
        if (!originalCentroid.hasValue() || !replicaCentroid.hasValue()) {
            return 0.0;
        }
        double span = Math.max(1.0, sinkBoundingSpan(recovered.sinkSiteEvidence.values()));
        return bounded(originalCentroid.distanceTo(replicaCentroid) / span);
    }

    private static double ffPartitionBalanceScore(
        SinkPartitionPlan partition,
        RecoveredSinkSet recovered
    ) {
        if (partition == null || recovered == null || recovered.logicalPins.isEmpty()) {
            return 0.0;
        }
        int smallerGroup = Math.min(
            partition.originalGroupPins.size(),
            partition.replicaGroupPins.size()
        );
        return bounded((2.0 * smallerGroup) / Math.max(1, recovered.logicalPins.size()));
    }

    private static double ffPartitionDataSinkSafetyScore(SinkPartitionPlan partition) {
        if (partition == null || partition.replicaGroupPins.isEmpty()) {
            return 0.0;
        }
        int controlPins = 0;
        for (String pin : partition.replicaGroupPins) {
            if (FfSourceClassifier.isControlLogicalSinkPin(pin)) {
                controlPins++;
            }
        }
        return 1.0
            - bounded(controlPins / (double) Math.max(1, partition.replicaGroupPins.size()));
    }

    private static double ffPartitionBoundaryBurdenScore(SinkPartitionPlan partition) {
        if (partition == null || partition.replicaGroupPinSets.isEmpty()) {
            return 0.0;
        }
        return 1.0 / (double) Math.max(1, partition.replicaGroupPinSets.size());
    }

    private static List<List<PlacementTarget>> ffPlacementFrontierTargetAlternatives(
        Design design,
        Cell sourceCell,
        ReplicationActionParams actionParams,
        SinkPartitionPlan ffPartition,
        RecoveredSinkSet recovered,
        FfPlacementTargetIndex primaryPlacementIndex,
        FfPlacementTargetIndex emptySitePlacementIndex,
        int maxAlternatives
    ) {
        if (actionParams == null || ffPartition == null || recovered == null) {
            return List.of();
        }
        List<List<PlacementTarget>> alternatives = new ArrayList<>(
            findFlipFlopPlacementTargetAlternatives(
                design,
                sourceCell,
                actionParams.placementSearchRadiusTiles,
                actionParams.onlyUseEmptySites,
                ffPartition.replicaGroupPinSets,
                recovered.sinkSiteEvidence,
                primaryPlacementIndex,
                maxAlternatives
            )
        );
        if (actionParams.onlyUseEmptySites || emptySitePlacementIndex == null) {
            return orderFfPlacementAlternativesForAssessment(
                design,
                sourceCell,
                recovered,
                ffPartition,
                alternatives
            );
        }

        /*
         * When occupied-site FF clones are allowed, the nearest occupied sites
         * can crowd out empty-site alternatives before the nondominated frontier
         * sees them. Empty and occupied legal targets are different physical
         * placement classes, so feed both bounded streams into the same frontier
         * instead of asking one local distance order to decide too early.
         */
        alternatives.addAll(
            findFlipFlopPlacementTargetAlternatives(
                design,
                sourceCell,
                actionParams.placementSearchRadiusTiles,
                true,
                ffPartition.replicaGroupPinSets,
                recovered.sinkSiteEvidence,
                emptySitePlacementIndex,
                maxAlternatives
            )
        );
        return orderFfPlacementAlternativesForAssessment(
            design,
            sourceCell,
            recovered,
            ffPartition,
            uniquePlacementTargetAlternatives(alternatives)
        );
    }

    private static List<List<PlacementTarget>> orderFfPlacementAlternativesForAssessment(
        Design design,
        Cell sourceCell,
        RecoveredSinkSet recovered,
        SinkPartitionPlan partition,
        List<List<PlacementTarget>> alternatives
    ) {
        if (alternatives == null || alternatives.isEmpty()) {
            return List.of();
        }
        List<List<PlacementTarget>> ordered = new ArrayList<>();
        for (List<PlacementTarget> alternative : alternatives) {
            if (alternative != null && !alternative.isEmpty()) {
                ordered.add(List.copyOf(alternative));
            }
        }
        ordered.sort(
            Comparator
                .comparingDouble((List<PlacementTarget> targets) ->
                    ffPlacementOrderingScore(design, sourceCell, recovered, partition, targets)
                )
                .reversed()
                .thenComparing(FfDriverFanoutReplication::placementAlternativeKey)
        );
        return List.copyOf(ordered);
    }

    private static Map<String, Object> ffPlacementOrderingEvidence(
        Design design,
        Cell sourceCell,
        RecoveredSinkSet recovered,
        SinkPartitionPlan partition,
        List<PlacementTarget> targets,
        int rank
    ) {
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("ff_placement_ordering_policy", FF_PLACEMENT_ORDERING_POLICY);
        result.put("ff_placement_pre_assessment_rank", Math.max(0, rank));
        result.put("ff_placement_pre_assessment_key", placementAlternativeKey(targets));
        result.put(
            "ff_placement_pre_assessment_score",
            roundedSignedMetric(
                ffPlacementOrderingScore(design, sourceCell, recovered, partition, targets)
            )
        );
        result.put(
            "ff_placement_pre_assessment_quality",
            roundedScore(ffPlacementQualityScore(design, recovered, partition, targets))
        );
        result.put(
            "ff_placement_pre_assessment_route_reduction",
            roundedScore(
                ffPlacementRouteReductionScore(
                    design,
                    sourceCell,
                    recovered,
                    partition,
                    targets
                )
            )
        );
        result.put(
            "ff_placement_pre_assessment_critical_distance_reduction",
            roundedSignedMetric(
                ffPlacementCriticalSinkDistanceReduction(
                    design,
                    sourceCell,
                    recovered,
                    partition,
                    targets
                )
            )
        );
        result.put(
            "ff_placement_pre_assessment_boundary_risk",
            roundedScore(ffPlacementBoundaryRisk(targets))
        );
        return result;
    }

    private static double ffPlacementOrderingScore(
        Design design,
        Cell sourceCell,
        RecoveredSinkSet recovered,
        SinkPartitionPlan partition,
        List<PlacementTarget> targets
    ) {
        double placementQuality = ffPlacementQualityScore(
            design,
            recovered,
            partition,
            targets
        );
        double routeReduction = ffPlacementRouteReductionScore(
            design,
            sourceCell,
            recovered,
            partition,
            targets
        );
        double criticalDistance = ffPlacementCriticalSinkDistanceReduction(
            design,
            sourceCell,
            recovered,
            partition,
            targets
        );
        double boundaryRisk = ffPlacementBoundaryRisk(targets);
        return (
            (criticalDistance * 500.0)
                + (routeReduction * 300.0)
                + (placementQuality * 160.0)
                + ((1.0 - boundaryRisk) * 80.0)
        );
    }

    private static double ffPlacementQualityScore(
        Design design,
        RecoveredSinkSet recovered,
        SinkPartitionPlan partition,
        List<PlacementTarget> targets
    ) {
        if (
            design == null
                || recovered == null
                || partition == null
                || targets == null
                || targets.isEmpty()
        ) {
            return 0.0;
        }
        double span = Math.max(1.0, sinkBoundingSpan(recovered.sinkSiteEvidence.values()));
        double weightedScore = 0.0;
        int weightedCount = 0;
        for (int index = 0; index < targets.size(); index++) {
            PlacementTarget target = targets.get(index);
            List<String> pins = index < partition.replicaGroupPinSets.size()
                ? partition.replicaGroupPinSets.get(index)
                : partition.replicaGroupPins;
            SiteCentroid centroid = centroidPoint(pins, recovered.sinkSiteEvidence);
            SitePoint targetPoint = SitePoint.fromTarget(design, target);
            String targetRegion = target == null || target.resolveSite(design) == null
                ? ""
                : siteClockRegion(target.resolveSite(design));
            String replicaRegion = dominantClockRegion(pins, recovered.sinkSiteEvidence);
            double regionScore =
                !targetRegion.isEmpty() && targetRegion.equals(replicaRegion) ? 1.0 : 0.0;
            double distanceScore = 0.0;
            if (targetPoint.hasValue() && centroid.hasValue()) {
                distanceScore =
                    1.0 - bounded(centroid.distanceTo(targetPoint) / Math.max(1.0, span));
            }
            double belLocalScore = belLocalPlacementQualityScore(target);
            double score = bounded(
                (0.58 * regionScore)
                    + (0.30 * distanceScore)
                    + (0.12 * belLocalScore)
            );
            int pinCount = Math.max(1, pins.size());
            weightedScore += score * pinCount;
            weightedCount += pinCount;
        }
        return weightedCount <= 0 ? 0.0 : bounded(weightedScore / weightedCount);
    }

    private static double ffPlacementRouteReductionScore(
        Design design,
        Cell sourceCell,
        RecoveredSinkSet recovered,
        SinkPartitionPlan partition,
        List<PlacementTarget> targets
    ) {
        if (
            sourceCell == null
                || recovered == null
                || partition == null
                || targets == null
                || targets.isEmpty()
        ) {
            return 0.0;
        }
        SitePoint sourcePoint = SitePoint.fromCell(sourceCell);
        if (!sourcePoint.hasValue()) {
            return 0.0;
        }
        double before = meanDistance(
            sourcePoint,
            partition.originalSinkPins,
            recovered.sinkSiteEvidence
        );
        double afterOriginal = totalDistance(
            sourcePoint,
            partition.originalGroupPins,
            recovered.sinkSiteEvidence
        );
        double afterReplica = 0.0;
        for (int index = 0; index < partition.replicaGroupPinSets.size(); index++) {
            if (index >= targets.size()) {
                return 0.0;
            }
            SitePoint targetPoint = SitePoint.fromTarget(design, targets.get(index));
            if (!targetPoint.hasValue()) {
                return 0.0;
            }
            afterReplica += totalDistance(
                targetPoint,
                partition.replicaGroupPinSets.get(index),
                recovered.sinkSiteEvidence
            );
        }
        double after = (afterOriginal + afterReplica)
            / Math.max(1, partition.originalSinkPins.size());
        return before <= 0.0 ? 0.0 : bounded((before - after) / before);
    }

    private static double ffPlacementCriticalSinkDistanceReduction(
        Design design,
        Cell sourceCell,
        RecoveredSinkSet recovered,
        SinkPartitionPlan partition,
        List<PlacementTarget> targets
    ) {
        if (
            sourceCell == null
                || recovered == null
                || partition == null
                || targets == null
                || targets.isEmpty()
        ) {
            return 0.0;
        }
        SitePoint sourcePoint = SitePoint.fromCell(sourceCell);
        SitePoint criticalSinkPoint = SitePoint.fromEvidence(
            recovered.sinkSiteEvidence.get(partition.criticalSinkPin)
        );
        if (!sourcePoint.hasValue() || !criticalSinkPoint.hasValue()) {
            return 0.0;
        }
        SitePoint targetPoint = null;
        for (int index = 0; index < partition.replicaGroupPinSets.size(); index++) {
            if (
                partition.replicaGroupPinSets.get(index).contains(partition.criticalSinkPin)
                    && index < targets.size()
            ) {
                targetPoint = SitePoint.fromTarget(design, targets.get(index));
                break;
            }
        }
        if (targetPoint == null || !targetPoint.hasValue()) {
            return 0.0;
        }
        double before = sourcePoint.distanceTo(criticalSinkPoint);
        return before <= 0.0
            ? 0.0
            : (before - targetPoint.distanceTo(criticalSinkPoint)) / before;
    }

    private static double ffPlacementBoundaryRisk(List<PlacementTarget> targets) {
        if (targets == null || targets.isEmpty()) {
            return 1.0;
        }
        double total = 0.0;
        int count = 0;
        for (PlacementTarget target : targets) {
            if (target == null) {
                continue;
            }
            Map<String, Object> evidence = target.belLocalPlacementQualityEvidence;
            double outputCost = numericComponent(evidence, "output_site_wire_pin_mapping_cost");
            double controlCost = numericComponent(evidence, "ff_control_set_control_pin_cost");
            double boundaryCost = numericComponent(evidence, "boundary_input_route_cost");
            total += bounded((outputCost + controlCost + boundaryCost) / 3.0);
            count++;
        }
        return count <= 0 ? 1.0 : bounded(total / count);
    }

    private static String placementAlternativeKey(List<PlacementTarget> targets) {
        if (targets == null || targets.isEmpty()) {
            return "";
        }
        List<String> keys = new ArrayList<>();
        for (PlacementTarget target : targets) {
            keys.add(target == null ? "" : target.placementKey());
        }
        return String.join("+", keys);
    }

    private static FfStreamingDecision ffStreamingStopDecision(
        Design design,
        Cell sourceCell,
        RecoveredSinkSet recovered,
        SinkPartitionPlan partition,
        List<ControlledFfPlacementCandidate> validPlacementCandidates,
        int frontierCapPerPartition,
        List<List<PlacementTarget>> orderedAlternatives,
        int assessedAlternativeCount
    ) {
        if (
            validPlacementCandidates == null
                || orderedAlternatives == null
                || validPlacementCandidates.isEmpty()
        ) {
            return FfStreamingDecision.keepGoing();
        }
        int cap = Math.max(1, frontierCapPerPartition);
        if (validPlacementCandidates.size() < cap) {
            return FfStreamingDecision.keepGoing();
        }
        if (assessedAlternativeCount >= orderedAlternatives.size()) {
            return FfStreamingDecision.keepGoing();
        }
        PlacementFrontierSelection currentFrontier =
            selectControlledFfPlacementFrontier(validPlacementCandidates, cap);
        if (currentFrontier.kept().size() < cap) {
            return FfStreamingDecision.keepGoing();
        }
        double threshold = Double.POSITIVE_INFINITY;
        for (ControlledFfPlacementCandidate candidate : currentFrontier.kept()) {
            threshold = Math.min(
                threshold,
                frontierMetric(candidate, "ff_placement_pre_assessment_score")
            );
        }
        if (!Double.isFinite(threshold)) {
            return FfStreamingDecision.keepGoing();
        }
        List<PlacementTarget> nextTargets = orderedAlternatives.get(assessedAlternativeCount);
        double nextScore = ffPlacementOrderingScore(
            design,
            sourceCell,
            recovered,
            partition,
            nextTargets
        );
        if (nextScore < threshold) {
            return new FfStreamingDecision(
                true,
                "remaining_alternatives_below_candidate_pool_threshold",
                threshold,
                nextScore
            );
        }
        return FfStreamingDecision.keepGoing();
    }

    private static Map<String, Object> ffStreamingEvidence(
        SinkPartitionPlan partition,
        int partitionRank,
        int generatedAlternativeCount,
        int assessedAlternativeCount,
        int retainedCandidateCount,
        int frontierCapPerPartition,
        boolean stopped,
        String stopReason,
        double threshold,
        double nextScore
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("ff_streaming_policy", FF_STREAMING_POLICY);
        evidence.put("ff_partition_rank", Math.max(0, partitionRank));
        evidence.put("partition_key", partition == null ? "" : partition.partitionKey());
        evidence.put("ff_streaming_generated_alternative_count", Math.max(0, generatedAlternativeCount));
        evidence.put("ff_streaming_assessed_alternative_count", Math.max(0, assessedAlternativeCount));
        evidence.put("ff_streaming_skipped_alternative_count", Math.max(
            0,
            generatedAlternativeCount - assessedAlternativeCount
        ));
        evidence.put("ff_streaming_retained_candidate_count", Math.max(0, retainedCandidateCount));
        evidence.put("ff_streaming_frontier_cap_per_partition", Math.max(1, frontierCapPerPartition));
        evidence.put("ff_streaming_stopped", stopped);
        evidence.put("ff_streaming_stop_reason", stopped ? safeString(stopReason) : "");
        evidence.put(
            "ff_streaming_threshold_score",
            Double.isFinite(threshold) ? roundedSignedMetric(threshold) : null
        );
        evidence.put(
            "ff_streaming_next_unassessed_score",
            Double.isFinite(nextScore) ? roundedSignedMetric(nextScore) : null
        );
        return evidence;
    }

    private static Set<String> ffExactPlanKeys(List<FfReplicationPlanCandidate> candidates) {
        Set<String> keys = new LinkedHashSet<>();
        if (candidates == null || candidates.isEmpty()) {
            return keys;
        }
        for (FfReplicationPlanCandidate candidate : candidates) {
            String key = ffExactPlanKey(candidate);
            if (!key.isEmpty()) {
                keys.add(key);
            }
        }
        return keys;
    }

    private static String ffExactPlanKey(FfReplicationPlanCandidate candidate) {
        if (candidate == null) {
            return "";
        }
        return ffExactPlanKey(
            candidate.sourceCellName,
            candidate.sourceNetName,
            candidate.driverPin,
            candidate.partition,
            candidate.placementTargets,
            ffProductionApplyMethodContract(candidate)
        );
    }

    private static String ffExactPlanKey(
        String sourceCellName,
        String sourceNetName,
        String driverPin,
        SinkPartitionPlan partition,
        List<PlacementTarget> placementTargets,
        String productionApplyMethod
    ) {
        return safeString(sourceCellName)
            + "|"
            + safeString(sourceNetName)
            + "|"
            + safeString(driverPin)
            + "|"
            + (partition == null ? "" : partition.partitionKey())
            + "|replicas="
            + Math.max(0, placementTargets == null ? 0 : placementTargets.size())
            + "|placements="
            + ReplicationCandidateEnvelope.placementTieBreaker(placementTargets)
            + "|apply="
            + safeString(productionApplyMethod);
    }

    private record FfStreamingDecision(
        boolean stop,
        String reason,
        double threshold,
        double nextScore
    ) {
        private static FfStreamingDecision keepGoing() {
            return new FfStreamingDecision(false, "", Double.NaN, Double.NaN);
        }
    }

    private static List<List<PlacementTarget>> uniquePlacementTargetAlternatives(
        List<List<PlacementTarget>> alternatives
    ) {
        if (alternatives == null || alternatives.isEmpty()) {
            return List.of();
        }
        List<List<PlacementTarget>> unique = new ArrayList<>();
        Set<String> seen = new LinkedHashSet<>();
        for (List<PlacementTarget> alternative : alternatives) {
            if (alternative == null || alternative.isEmpty()) {
                continue;
            }
            List<String> keys = new ArrayList<>();
            for (PlacementTarget target : alternative) {
                if (target == null) {
                    continue;
                }
                keys.add(target.placementKey());
            }
            if (keys.isEmpty()) {
                continue;
            }
            String key = String.join("|", keys);
            if (seen.add(key)) {
                unique.add(List.copyOf(alternative));
            }
        }
        return List.copyOf(unique);
    }

    private static List<SinkPartitionPlan> orientFfPartitionsForCriticalSink(
        List<SinkPartitionPlan> partitions
    ) {
        if (partitions == null || partitions.isEmpty()) {
            return List.of();
        }
        List<SinkPartitionPlan> orientedPartitions = new ArrayList<>();
        Set<String> seen = new LinkedHashSet<>();
        for (SinkPartitionPlan partition : partitions) {
            if (partition == null) {
                continue;
            }
            SinkPartitionPlan oriented = partition.orientCriticalSinkToSingleReplica();
            if (seen.add(oriented.partitionKey())) {
                orientedPartitions.add(oriented);
            }
        }
        return List.copyOf(orientedPartitions);
    }

    /*
     * FF placement search intentionally keeps a tiny nondominated frontier for
     * each oriented sink partition. The simple structural rank can order clear
     * winners, but it cannot prove that "closer to the critical sink" dominates
     * a lower-boundary-cost placement. We therefore only drop a placement when
     * another valid placement is at least as good on all existing FF placement
     * axes and better on one, then cap the survivors deterministically.
     */
    private static PlacementFrontierSelection selectControlledFfPlacementFrontier(
        List<ControlledFfPlacementCandidate> candidates,
        int capPerPartition
    ) {
        if (candidates == null || candidates.isEmpty()) {
            return new PlacementFrontierSelection(List.of(), Map.of(), List.of());
        }
        List<Map<String, Object>> dropped = new ArrayList<>();
        List<ControlledFfPlacementCandidate> siteUniqueCandidates =
            uniquePlacementCandidatesBySite(candidates, dropped);
        List<ControlledFfPlacementCandidate> nondominated = new ArrayList<>();
        for (ControlledFfPlacementCandidate candidate : siteUniqueCandidates) {
            ControlledFfPlacementCandidate dominator = null;
            for (ControlledFfPlacementCandidate other : siteUniqueCandidates) {
                if (other == candidate) {
                    continue;
                }
                if (dominatesPlacement(other, candidate)) {
                    dominator = other;
                    break;
                }
            }
            if (dominator == null) {
                nondominated.add(candidate);
            } else {
                Map<String, Object> row = placementFrontierEvidence(
                    candidate,
                    "dropped",
                    "dominated"
                );
                row.put("dominated_by", placementFrontierPlacementKey(dominator));
                dropped.add(row);
            }
        }
        int cap = Math.max(1, capPerPartition);
        if (nondominated.size() <= cap) {
            Map<ControlledFfPlacementCandidate, String> reasons = new LinkedHashMap<>();
            for (ControlledFfPlacementCandidate candidate : nondominated) {
                reasons.put(candidate, "nondominated");
            }
            return new PlacementFrontierSelection(nondominated, reasons, dropped);
        }

        Map<ControlledFfPlacementCandidate, String> selected = new LinkedHashMap<>();
        addBestFrontierCandidate(
            selected,
            nondominated,
            cap,
            "best_structural_score",
            Comparator
                .comparingDouble(FfDriverFanoutReplication::frontierScore)
                .reversed()
                .thenComparing(FfDriverFanoutReplication::placementFrontierPlacementKey)
        );
        addBestFrontierCandidate(
            selected,
            nondominated,
            cap,
            "lowest_boundary_route_cost",
            Comparator
                .comparingDouble(FfDriverFanoutReplication::frontierBoundaryCost)
                .thenComparing(FfDriverFanoutReplication::placementFrontierPlacementKey)
        );
        addBestFrontierCandidate(
            selected,
            nondominated,
            cap,
            "best_critical_sink_distance_reduction",
            Comparator
                .comparingDouble(FfDriverFanoutReplication::frontierCriticalDistance)
                .reversed()
                .thenComparing(FfDriverFanoutReplication::placementFrontierPlacementKey)
        );
        addBestFrontierCandidate(
            selected,
            nondominated,
            cap,
            "best_route_span_reduction",
            Comparator
                .comparingDouble(FfDriverFanoutReplication::frontierRouteReduction)
                .reversed()
                .thenComparing(FfDriverFanoutReplication::placementFrontierPlacementKey)
        );
        addBestFrontierCandidate(
            selected,
            nondominated,
            cap,
            "best_placement_quality",
            Comparator
                .comparingDouble(FfDriverFanoutReplication::frontierPlacementQuality)
                .reversed()
                .thenComparing(FfDriverFanoutReplication::placementFrontierPlacementKey)
        );
        List<ControlledFfPlacementCandidate> ranked = new ArrayList<>(nondominated);
        ranked.sort(frontierFallbackComparator());
        for (ControlledFfPlacementCandidate candidate : ranked) {
            if (selected.size() >= cap) {
                break;
            }
            selected.putIfAbsent(candidate, "frontier_score_fill");
        }
        for (ControlledFfPlacementCandidate candidate : nondominated) {
            if (selected.containsKey(candidate)) {
                continue;
            }
            dropped.add(placementFrontierEvidence(candidate, "dropped", "cap"));
        }
        return new PlacementFrontierSelection(
            new ArrayList<>(selected.keySet()),
            selected,
            dropped
        );
    }

    private static List<ControlledFfPlacementCandidate> uniquePlacementCandidatesBySite(
        List<ControlledFfPlacementCandidate> candidates,
        List<Map<String, Object>> droppedEvidence
    ) {
        if (candidates == null || candidates.isEmpty()) {
            return List.of();
        }
        Comparator<ControlledFfPlacementCandidate> comparator = frontierFallbackComparator();
        Map<String, ControlledFfPlacementCandidate> bestBySite = new LinkedHashMap<>();
        for (ControlledFfPlacementCandidate candidate : candidates) {
            String siteKey = placementFrontierSiteKey(candidate);
            ControlledFfPlacementCandidate existing = bestBySite.get(siteKey);
            if (existing == null) {
                bestBySite.put(siteKey, candidate);
                continue;
            }
            if (comparator.compare(candidate, existing) < 0) {
                if (droppedEvidence != null) {
                    droppedEvidence.add(placementFrontierEvidence(
                        existing,
                        "dropped",
                        "same_site_lower_ranked_bel"
                    ));
                }
                bestBySite.put(siteKey, candidate);
            } else if (droppedEvidence != null) {
                droppedEvidence.add(placementFrontierEvidence(
                    candidate,
                    "dropped",
                    "same_site_lower_ranked_bel"
                ));
            }
        }
        return List.copyOf(bestBySite.values());
    }

    private static int placementFrontierCapPerPartition(
        ReplicationActionParams actionParams
    ) {
        if (actionParams == null) {
            return 1;
        }
        return Math.max(
            1,
            Math.min(
                Math.max(1, actionParams.ffPlacementFrontierCapPerPartition),
                Math.max(1, actionParams.maxCandidateObjects)
            )
        );
    }

    private static int placementFrontierSearchAlternativesPerPartition(
        ReplicationActionParams actionParams,
        int legacyAlternativesPerPartition,
        int frontierCapPerPartition
    ) {
        if (actionParams == null) {
            return Math.max(1, legacyAlternativesPerPartition);
        }
        return Math.max(
            Math.max(1, legacyAlternativesPerPartition),
            Math.max(
                Math.max(1, frontierCapPerPartition),
                Math.max(1, actionParams.maxCandidateObjects)
            )
        );
    }

    private static void addBestFrontierCandidate(
        Map<ControlledFfPlacementCandidate, String> selected,
        List<ControlledFfPlacementCandidate> candidates,
        int cap,
        String reason,
        Comparator<ControlledFfPlacementCandidate> comparator
    ) {
        if (selected.size() >= cap || candidates == null || candidates.isEmpty()) {
            return;
        }
        ControlledFfPlacementCandidate best = candidates.stream()
            .min(comparator)
            .orElse(null);
        if (best != null) {
            selected.putIfAbsent(best, reason);
        }
    }

    private static Comparator<ControlledFfPlacementCandidate> frontierFallbackComparator() {
        return Comparator
            .comparingDouble(FfDriverFanoutReplication::frontierScore)
            .reversed()
            .thenComparingDouble(FfDriverFanoutReplication::frontierBoundaryCost)
            .thenComparing(
                Comparator
                    .comparingDouble(FfDriverFanoutReplication::frontierCriticalDistance)
                    .reversed()
            )
            .thenComparing(
                Comparator
                    .comparingDouble(FfDriverFanoutReplication::frontierRouteReduction)
                    .reversed()
            )
            .thenComparing(
                Comparator
                    .comparingDouble(FfDriverFanoutReplication::frontierPlacementQuality)
                    .reversed()
            )
            .thenComparing(FfDriverFanoutReplication::placementFrontierPlacementKey);
    }

    private static boolean dominatesPlacement(
        ControlledFfPlacementCandidate left,
        ControlledFfPlacementCandidate right
    ) {
        double epsilon = 1.0e-9;
        boolean atLeastAll =
            frontierCriticalDistance(left) + epsilon >= frontierCriticalDistance(right)
                && frontierRouteReduction(left) + epsilon >= frontierRouteReduction(right)
                && frontierPlacementQuality(left) + epsilon >= frontierPlacementQuality(right)
                && frontierBoundaryCost(left) <= frontierBoundaryCost(right) + epsilon;
        boolean strictlyBetter =
            frontierCriticalDistance(left) > frontierCriticalDistance(right) + epsilon
                || frontierRouteReduction(left) > frontierRouteReduction(right) + epsilon
                || frontierPlacementQuality(left) > frontierPlacementQuality(right) + epsilon
                || frontierBoundaryCost(left) + epsilon < frontierBoundaryCost(right);
        return atLeastAll && strictlyBetter;
    }

    private static Map<String, Object> placementFrontierEvidence(
        ControlledFfPlacementCandidate candidate,
        String status,
        String reason
    ) {
        Map<String, Object> row = new LinkedHashMap<>();
        row.put("status", status == null ? "" : status);
        row.put("reason", reason == null ? "" : reason);
        row.put("placement_key", placementFrontierPlacementKey(candidate));
        row.put(
            "ff_partition_rank",
            (int) frontierMetric(candidate, "ff_partition_rank")
        );
        row.put(
            "ff_placement_pre_assessment_rank",
            (int) frontierMetric(candidate, "ff_placement_pre_assessment_rank")
        );
        PlacementTarget target = firstPlacementTarget(candidate);
        row.put("site", target == null ? "" : target.site);
        row.put("bel", target == null ? "" : target.bel);
        row.put(
            "critical_sink_distance_reduction",
            roundedSignedMetric(frontierCriticalDistance(candidate))
        );
        row.put(
            "predicted_route_span_reduction",
            roundedScore(frontierRouteReduction(candidate))
        );
        row.put("placement_quality", roundedScore(frontierPlacementQuality(candidate)));
        row.put("boundary_route_cost", roundedScore(frontierBoundaryCost(candidate)));
        row.put("structural_score", roundedSignedMetric(frontierScore(candidate)));
        return row;
    }

    private static String placementFrontierPlacementKey(
        ControlledFfPlacementCandidate candidate
    ) {
        if (candidate == null || candidate.targets == null || candidate.targets.isEmpty()) {
            return "";
        }
        List<String> keys = new ArrayList<>();
        for (PlacementTarget target : candidate.targets) {
            keys.add(target == null ? "" : target.placementKey());
        }
        return String.join("+", keys);
    }

    private static String placementFrontierSiteKey(
        ControlledFfPlacementCandidate candidate
    ) {
        if (candidate == null || candidate.targets == null || candidate.targets.isEmpty()) {
            return "";
        }
        List<String> sites = new ArrayList<>();
        for (PlacementTarget target : candidate.targets) {
            if (target == null || target.site == null || target.site.isEmpty()) {
                sites.add(target == null ? "" : target.placementKey());
            } else {
                sites.add(target.site);
            }
        }
        return String.join("+", sites);
    }

    private static PlacementTarget firstPlacementTarget(
        ControlledFfPlacementCandidate candidate
    ) {
        if (candidate == null || candidate.targets == null || candidate.targets.isEmpty()) {
            return null;
        }
        return candidate.targets.get(0);
    }

    private static double frontierScore(ControlledFfPlacementCandidate candidate) {
        return candidate == null || candidate.score == null ? 0.0 : candidate.score.score;
    }

    private static double frontierCriticalDistance(
        ControlledFfPlacementCandidate candidate
    ) {
        return frontierMetric(candidate, "critical_sink_driver_distance_reduction_signed");
    }

    private static double frontierRouteReduction(ControlledFfPlacementCandidate candidate) {
        return frontierMetric(candidate, "predicted_route_span_reduction");
    }

    private static double frontierPlacementQuality(ControlledFfPlacementCandidate candidate) {
        return frontierMetric(candidate, "placement_quality_score");
    }

    private static double frontierBoundaryCost(ControlledFfPlacementCandidate candidate) {
        return frontierMetric(candidate, "average_boundary_route_cost_per_replica");
    }

    private static double frontierMetric(
        ControlledFfPlacementCandidate candidate,
        String key
    ) {
        if (candidate == null || candidate.score == null || candidate.score.components == null) {
            return 0.0;
        }
        return numericComponent(candidate.score.components, key);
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
        List<String> sourceNets = uniqueStrings(listOfNonEmpty(candidate.sourceNetName));
        List<String> boundaryNetNames = controlledFfSandboxBoundaryNetNames(candidate.placementTargets);
        List<String> affectedNets = uniqueStrings(concatStrings(sourceNets, boundaryNetNames));
        List<String> movedSinkPins = uniqueStrings(candidate.partition.replicaGroupPins);
        List<BurdenProbePath> burdenProbePaths = burdenProbePathsForOriginalGroup(candidate);
        List<SandboxAffectedBranchSeed> affectedBranchSeeds = controlledFfAffectedBranchSeeds(
            candidateId,
            candidate,
            affectedNets
        );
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
                boundaryNetNames,
                burdenProbePaths,
                uniqueStrings(candidate.partition.originalGroupPins),
                List.<PathPinRemap>of(),
                List.<NetRemap>of()
            ),
            affectedBranchSeeds,
            Math.max(1, candidate.placementTargets.size()),
            Math.max(1, affectedNets.size()),
            movedSinkPins.size(),
            proofManifestId
        );
    }

    private static List<SandboxAffectedBranchSeed> controlledFfAffectedBranchSeeds(
        String candidateId,
        FfReplicationPlanCandidate candidate,
        List<String> affectedNets
    ) {
        if (candidate == null || candidate.partition == null) {
            return List.of();
        }
        List<SandboxAffectedBranchSeed> seeds = new ArrayList<>();
        Set<String> seedKeys = new LinkedHashSet<>();
        for (String sinkPin : candidate.partition.originalGroupPins) {
            addFfSeed(
                seeds,
                seedKeys,
                SandboxAffectedBranchKind.FF_ORIGINAL_Q_RETAINED_SINK,
                "ff|original_retained|" + candidate.sourceNetName + "|" + sinkPin,
                "original_q",
                candidate.driverPin,
                sinkPin,
                candidate.sourceNetName,
                "",
                "",
                candidateId,
                "semantic"
            );
        }
        for (int index = 0; index < candidate.partition.replicaGroupPinSets.size(); index++) {
            String replicaCell = controlledFfReplicaCellName(candidate.sourceCellName, index);
            String replicaQPin = replicaCell + "/Q";
            String replicaNet = controlledFfReplicaQNetName(candidate.sourceCellName, index);
            for (String sinkPin : candidate.partition.replicaGroupPinSets.get(index)) {
                String priority = sinkPin != null && sinkPin.equals(candidate.partition.criticalSinkPin)
                    ? "critical"
                    : "semantic";
                addFfSeed(
                    seeds,
                    seedKeys,
                    SandboxAffectedBranchKind.FF_CLONE_Q_MOVED_SINK,
                    "ff|clone_moved|replica_" + index + "|" + replicaNet + "|" + sinkPin,
                    "clone_q",
                    replicaQPin,
                    sinkPin,
                    replicaNet,
                    candidate.driverPin,
                    candidate.sourceNetName,
                    candidateId,
                    priority
                );
                addFfSeed(
                    seeds,
                    seedKeys,
                    SandboxAffectedBranchKind.FF_ORIGINAL_Q_MOVED_SINK_NOOP_COUNTERPART,
                    "ff|original_moved_noop|replica_" + index + "|" + candidate.sourceNetName + "|" + sinkPin,
                    "original_q",
                    candidate.driverPin,
                    sinkPin,
                    candidate.sourceNetName,
                    replicaQPin,
                    replicaNet,
                    candidateId,
                    priority.equals("critical") ? "critical_noop_counterpart" : "noop_counterpart"
                );
            }
        }
        addControlledFfBoundarySeeds(seeds, seedKeys, candidateId, candidate);
        return List.copyOf(seeds);
    }

    private static void addControlledFfBoundarySeeds(
        List<SandboxAffectedBranchSeed> seeds,
        Set<String> seedKeys,
        String candidateId,
        FfReplicationPlanCandidate candidate
    ) {
        for (int index = 0; index < candidate.placementTargets.size(); index++) {
            PlacementTarget target = candidate.placementTargets.get(index);
            String replicaCell = controlledFfReplicaCellName(candidate.sourceCellName, index);
            if (target == null || target.belLocalPlacementQualityEvidence == null) {
                continue;
            }
            addControlledFfBoundarySeedsFromEvidence(
                seeds,
                seedKeys,
                candidateId,
                candidate.sourceCellName,
                replicaCell,
                "replica_" + index,
                target.belLocalPlacementQualityEvidence
            );
        }
    }

    private static void addControlledFfBoundarySeedsFromEvidence(
        List<SandboxAffectedBranchSeed> seeds,
        Set<String> seedKeys,
        String candidateId,
        String sourceCellName,
        String replicaCell,
        String replicaId,
        Object evidence
    ) {
        if (evidence instanceof Map<?, ?> map) {
            Object rows = map.get("required_site_wire_evidence");
            if (rows instanceof List<?> list) {
                addControlledFfBoundaryRows(seeds, seedKeys, candidateId, sourceCellName, replicaCell, replicaId, list);
            }
            for (Object child : map.values()) {
                addControlledFfBoundarySeedsFromEvidence(
                    seeds,
                    seedKeys,
                    candidateId,
                    sourceCellName,
                    replicaCell,
                    replicaId,
                    child
                );
            }
        } else if (evidence instanceof List<?> list) {
            addControlledFfBoundaryRows(seeds, seedKeys, candidateId, sourceCellName, replicaCell, replicaId, list);
            for (Object child : list) {
                addControlledFfBoundarySeedsFromEvidence(
                    seeds,
                    seedKeys,
                    candidateId,
                    sourceCellName,
                    replicaCell,
                    replicaId,
                    child
                );
            }
        }
    }

    private static void addControlledFfBoundaryRows(
        List<SandboxAffectedBranchSeed> seeds,
        Set<String> seedKeys,
        String candidateId,
        String sourceCellName,
        String replicaCell,
        String replicaId,
        List<?> rows
    ) {
        for (Object rowObject : rows) {
            if (!(rowObject instanceof Map<?, ?> row)) {
                continue;
            }
            String logicalPin = valueString(row.get("logical_pin"));
            String boundaryNet = valueString(row.get("source_boundary_net"));
            String scope = valueString(row.get("scope"));
            if (
                logicalPin.isEmpty()
                    || boundaryNet.isEmpty()
                    || "Q".equals(logicalPin)
                    || "output".equals(scope)
            ) {
                continue;
            }
            addFfSeed(
                seeds,
                seedKeys,
                SandboxAffectedBranchKind.FF_BOUNDARY_INPUT_TO_CLONE,
                "ff|boundary|" + replicaId + "|" + boundaryNet + "|" + replicaCell + "/" + logicalPin,
                "boundary_net",
                sourceCellName + "/" + logicalPin,
                replicaCell + "/" + logicalPin,
                boundaryNet,
                "",
                "",
                candidateId,
                "boundary"
            );
        }
    }

    private static void addFfSeed(
        List<SandboxAffectedBranchSeed> seeds,
        Set<String> seedKeys,
        SandboxAffectedBranchKind kind,
        String seedKey,
        String sourcePinRole,
        String sourcePinName,
        String sinkPinName,
        String netName,
        String noopCounterpartPinName,
        String noopCounterpartNetName,
        String candidateId,
        String priorityClass
    ) {
        if (seeds == null || seedKeys == null || kind == null) {
            return;
        }
        SandboxAffectedBranchSeed seed = new SandboxAffectedBranchSeed(
            kind,
            seedKey,
            sourcePinRole,
            sourcePinName,
            sinkPinName,
            netName,
            noopCounterpartPinName,
            noopCounterpartNetName,
            candidateId,
            "ff",
            priorityClass
        );
        if (seedKeys.add(seed.stableKey())) {
            seeds.add(seed);
        }
    }

    private static String controlledFfReplicaCellName(String sourceCellName, int index) {
        return sourceCellName + "_controlled_clone_" + Math.max(0, index);
    }

    private static String controlledFfReplicaQNetName(String sourceCellName, int index) {
        return sourceCellName + "_controlled_q" + (index <= 0 ? "" : "_" + index);
    }

    private static String valueString(Object value) {
        return value == null ? "" : String.valueOf(value);
    }

    private static List<String> controlledFfSandboxBoundaryNetNames(
        List<PlacementTarget> placementTargets
    ) {
        LinkedHashSet<String> netNames = new LinkedHashSet<>();
        if (placementTargets == null) {
            return List.of();
        }
        for (PlacementTarget target : placementTargets) {
            if (target == null || target.belLocalPlacementQualityEvidence == null) {
                continue;
            }
            collectBoundaryNetNamesFromEvidence(
                target.belLocalPlacementQualityEvidence.get("required_site_wire_evidence"),
                netNames
            );
            collectBoundaryNetNamesFromEvidence(
                target.belLocalPlacementQualityEvidence.get("ff_control_set_evidence"),
                netNames
            );
        }
        return List.copyOf(netNames);
    }

    private static void collectBoundaryNetNamesFromEvidence(
        Object evidence,
        Set<String> netNames
    ) {
        if (!(evidence instanceof List<?> rows) || netNames == null) {
            return;
        }
        for (Object rowObject : rows) {
            if (!(rowObject instanceof Map<?, ?> row)) {
                continue;
            }
            Object value = row.get("source_boundary_net");
            String netName = value == null ? "" : String.valueOf(value);
            if (!netName.isEmpty()) {
                netNames.add(netName);
            }
        }
    }

    private static List<BurdenProbePath> burdenProbePathsForOriginalGroup(
        FfReplicationPlanCandidate candidate
    ) {
        if (
            candidate == null
                || candidate.sourceNetName == null
                || candidate.sourceNetName.isEmpty()
                || candidate.driverPin == null
                || candidate.driverPin.isEmpty()
                || candidate.partition == null
                || candidate.partition.originalGroupPins == null
        ) {
            return List.of();
        }
        List<BurdenProbePath> paths = new ArrayList<>();
        for (String sinkPin : candidate.partition.originalGroupPins) {
            if (sinkPin != null && !sinkPin.isEmpty()) {
                paths.add(
                    new BurdenProbePath(
                        candidate.sourceNetName,
                        candidate.driverPin,
                        sinkPin,
                        "retained_original_sink"
                    )
                );
            }
        }
        return List.copyOf(paths);
    }

    private static List<String> concatStrings(
        Iterable<String> first,
        Iterable<String> second
    ) {
        List<String> values = new ArrayList<>();
        appendStrings(values, first);
        appendStrings(values, second);
        return values;
    }

    private static void appendStrings(List<String> target, Iterable<String> values) {
        if (target == null || values == null) {
            return;
        }
        for (String value : values) {
            if (value != null && !value.isEmpty()) {
                target.add(value);
            }
        }
    }

    private static String ffProductionApplyMethodContract(FfReplicationPlanCandidate candidate) {
        if (ffControlledPreApplyAdmission(candidate)) {
            return "controlled_ff_clone_v1";
        }
        if (candidate == null || candidate.actionParams == null) {
            return "fanout_optimization_cut_fanout_v1";
        }
        return "fanout_optimization_cut_fanout_v1";
    }

    private static String ffProductionApplyMethodContract(Map<String, Object> components) {
        if (ffControlledPreApplyAdmission(components)) {
            return "controlled_ff_clone_v1";
        }
        return "fanout_optimization_cut_fanout_v1";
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

    private static boolean ffControlledPreApplyAdmission(Map<String, Object> components) {
        if (components == null) {
            return false;
        }
        String admission = String.valueOf(
            components.getOrDefault("pre_apply_admission", "")
        );
        String status = String.valueOf(
            components.getOrDefault("pre_apply_admission_status", "")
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
            "clustered_sandbox_probe_budget",
            actionParams.clusteredSandboxProbeBudget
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

    private static double roundedSignedMetric(double value) {
        if (!Double.isFinite(value)) {
            return 0.0;
        }
        return Math.round(value * 1000000.0) / 1000000.0;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    private static List<Map<String, Object>> copyMapList(
        List<Map<String, Object>> rows
    ) {
        if (rows == null || rows.isEmpty()) {
            return List.of();
        }
        List<Map<String, Object>> copy = new ArrayList<>();
        for (Map<String, Object> row : rows) {
            copy.add(row == null ? Map.of() : new LinkedHashMap<>(row));
        }
        return List.copyOf(copy);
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

        private ControlledFfPlanAssessment copy() {
            return new ControlledFfPlanAssessment(
                accepted,
                rejectionReason,
                message,
                components == null ? Map.of() : new LinkedHashMap<>(components)
            );
        }
    }
}
