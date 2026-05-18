package com.fpl26.rw.edit.shortcone;

import com.fpl26.rw.edit.CandidatePlanFactory;
import com.fpl26.rw.edit.ClusteredCandidate;
import com.fpl26.rw.edit.EditSize;
import com.fpl26.rw.edit.FunctionalProof;
import com.fpl26.rw.edit.ReplicationCandidateEnvelope;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.ReplicationActionParams;
import com.fpl26.rw.edit.ReplicationTactic;
import com.fpl26.rw.edit.SinkPartitioning.SinkPartitionPlan;
import com.fpl26.rw.edit.StructuralImpact;
import com.fpl26.rw.edit.StructuralImpactClass;
import com.fpl26.rw.edit.StructuralRanker;
import com.fpl26.rw.edit.TimingEstimatePruning;
import com.fpl26.rw.edit.TimingEstimateService;
import com.fpl26.rw.edit.shortcone.ShortConeBoundaryPlanner.ShortConeBoundaryPlan;
import com.fpl26.rw.edit.shortcone.ShortConeReplicationScoring.ShortConeCandidateScore;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static com.fpl26.rw.edit.PlacementSearch.placementTargetMaps;

public final class ShortConeReplicationPlanner {
    private ShortConeReplicationPlanner() {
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

    @FunctionalInterface
    public interface TimingPrunedCandidateRecorder {
        void record(
            String reason,
            String message,
            String sourceCellName,
            String sourceNetName,
            Map<String, Object> extraEvidence
        );
    }

    public static String selectPlanJson(
        List<ShortConeReplicationPlanCandidate> candidates,
        Collection<String> suppressedScopes,
        Map<String, Object> searchSummary,
        TimingEstimateService timingEstimateService,
        PlanJsonBuilder builder,
        TimingPrunedCandidateRecorder timingPrunedCandidateRecorder
    ) {
        return ReplicationCandidateEnvelope.selectPlanJson(
            candidateEnvelopes(
                candidates,
                searchSummary,
                timingEstimateService,
                builder,
                timingPrunedCandidateRecorder
            ),
            suppressedScopes,
            null
        );
    }

    public static List<ReplicationCandidateEnvelope> candidateEnvelopes(
        List<ShortConeReplicationPlanCandidate> candidates,
        Map<String, Object> searchSummary,
        TimingEstimateService timingEstimateService,
        PlanJsonBuilder builder,
        TimingPrunedCandidateRecorder timingPrunedCandidateRecorder
    ) {
        if (candidates == null || candidates.isEmpty()) {
            return List.of();
        }
        List<ShortConeReplicationPlanCandidate> ranked =
            ShortConeReplicationPlanCandidate.structuralRanked(candidates);
        recordTimingSearchCounters(searchSummary, 0, ranked.size());
        for (int index = 0; index < ranked.size(); index++) {
            ranked.get(index).setStructuralRank(index + 1, ranked.size());
        }
        int rank = 0;
        List<Map<String, Object>> timingPrunedCandidates = new ArrayList<>();
        List<ReplicationCandidateEnvelope> envelopes = new ArrayList<>();
        for (ShortConeReplicationPlanCandidate candidate : ranked) {
            rank++;
            candidate.setFinalSelectedRank(rank);
            if (candidate.timingPruned()) {
                timingPrunedCandidates.add(candidate.timingPruningSummary());
                if (timingPrunedCandidateRecorder != null) {
                    timingPrunedCandidateRecorder.record(
                        candidate.timingPruningReason(),
                        candidate.timingPruningMessage(),
                        candidate.sourceCellName,
                        candidate.sourceNetName,
                        candidate.timingPruningDiagnosticEvidence()
                    );
                }
                continue;
            }
            envelopes.add(shortConeEnvelope(
                candidate,
                timingEstimateService,
                builder,
                timingPrunedCandidateRecorder,
                ranked.size(),
                timingPrunedSearchSummary(searchSummary, timingPrunedCandidates)
            ));
        }
        return envelopes;
    }

    private static ReplicationCandidateEnvelope shortConeEnvelope(
        ShortConeReplicationPlanCandidate candidate,
        TimingEstimateService timingEstimateService,
        PlanJsonBuilder builder,
        TimingPrunedCandidateRecorder timingPrunedCandidateRecorder,
        int localRankedCandidateCount,
        Map<String, Object> searchSummary
    ) {
        Map<String, Object> components = candidate.score.components;
        putCrossTacticRankerPolicy(components, candidate.actionParams);
        int changedCells = Math.max(1, candidate.placementTargets.size());
        int replicaCount = candidate.partition.replicaGroupPinSets.size();
        int coneCellCount = candidate.cone == null ? 1 : Math.max(1, candidate.cone.cellCount());
        int changedNets = Math.max(replicaCount, changedCells);
        String tieBreaker = candidate.sourceCellName
            + "|"
            + candidate.sourceNetName
            + "|"
            + candidate.partition.partitionKey()
            + "|"
            + coneCellCount
            + "|"
            + ReplicationCandidateEnvelope.placementTieBreaker(candidate.placementTargets);
        return new ReplicationCandidateEnvelope(
            "short_cone_replication_v1",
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
            replicaCount,
            changedCells,
            changedNets,
            ReplicationCandidateEnvelope.stringComponent(
                components,
                "rw_timing_model_status"
            ),
            ReplicationCandidateEnvelope.doubleComponent(
                components,
                "rw_timing_candidate_ordering_score",
                -Double.MAX_VALUE
            ),
            ReplicationCandidateEnvelope.optionalDoubleComponent(
                components,
                "rw_timing_effective_benefit_ps"
            ),
            candidate.timingPruned(),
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
                    localRankedCandidateCount,
                    searchSummary
                );
            },
            0,
            null,
            null,
            timingPrunedCandidateRecorder == null
                ? null
                : () -> timingPrunedCandidateRecorder.record(
                    candidate.timingPruningReason(),
                    candidate.timingPruningMessage(),
                    candidate.sourceCellName,
                    candidate.sourceNetName,
                    candidate.timingPruningDiagnosticEvidence()
                )
        );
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

    private static Map<String, Object> timingPrunedSearchSummary(
        Map<String, Object> searchSummary,
        List<Map<String, Object>> timingPrunedCandidates
    ) {
        Map<String, Object> summary = new LinkedHashMap<>(
            searchSummary == null ? Map.of() : searchSummary
        );
        int prunedCount = timingPrunedCandidates == null ? 0 : timingPrunedCandidates.size();
        summary.put("timing_pruned_candidates", prunedCount);
        summary.put("timing_pruned_candidate_count", prunedCount);
        summary.put("short_cone_timing_pruned_candidate_count", prunedCount);
        summary.put("rw_timing_pruned_candidate_count", prunedCount);
        if (prunedCount > 0) {
            summary.put("rw_timing_pruned_candidate_samples", sampleMaps(timingPrunedCandidates, 8));
            summary.put("short_cone_timing_pruned_candidate_samples", sampleMaps(timingPrunedCandidates, 8));
        }
        return summary;
    }

    private static void recordTimingSearchCounters(
        Map<String, Object> searchSummary,
        int timingEstimatesRequested,
        int rankedCandidateCount
    ) {
        if (searchSummary == null) {
            return;
        }
        searchSummary.put("timing_estimates_evaluated", timingEstimatesRequested);
        searchSummary.put("short_cone_timing_estimates_evaluated", timingEstimatesRequested);
        searchSummary.put("ranked_candidate_count_before_timing", rankedCandidateCount);
    }

    private static List<Map<String, Object>> sampleMaps(
        List<Map<String, Object>> values,
        int maxItems
    ) {
        List<Map<String, Object>> sample = new ArrayList<>();
        if (values == null || maxItems <= 0) {
            return sample;
        }
        for (Map<String, Object> value : values) {
            if (value != null) {
                sample.add(value);
            }
            if (sample.size() >= maxItems) {
                break;
            }
        }
        return sample;
    }

    public static final class ShortConeReplicationPlanCandidate {
        public final String sourceCellName;
        public final String sourceNetName;
        public final String driverPin;
        public final ShortConeModel cone;
        public final SinkPartitionPlan partition;
        public final List<PlacementTarget> placementTargets;
        public final Map<String, Object> selectedObjectExtras;
        public final List<String> reasonTags;
        public final Map<String, Object> plannerMetadata;
        public final ShortConeCandidateScore score;
        private final Design design;
        private final Cell sourceCell;
        private final Net sourceNet;
        private final ReplicationActionParams actionParams;
        private final RecoveredSinkSet recovered;
        private final String criticalSinkPin;
        private final ShortConeBoundaryPlan boundaryPlan;

        public ShortConeReplicationPlanCandidate(
            String sourceCellName,
            String sourceNetName,
            String driverPin,
            ShortConeModel cone,
            SinkPartitionPlan partition,
            List<PlacementTarget> placementTargets,
            Map<String, Object> selectedObjectExtras,
            List<String> reasonTags,
            Map<String, Object> plannerMetadata,
            ShortConeCandidateScore score,
            Design design,
            Cell sourceCell,
            Net sourceNet,
            ReplicationActionParams actionParams,
            RecoveredSinkSet recovered,
            String criticalSinkPin,
            ShortConeBoundaryPlan boundaryPlan
        ) {
            this.sourceCellName = sourceCellName;
            this.sourceNetName = sourceNetName;
            this.driverPin = driverPin;
            this.cone = cone;
            this.partition = partition;
            this.placementTargets = new ArrayList<>(placementTargets);
            this.selectedObjectExtras = new LinkedHashMap<>(selectedObjectExtras);
            this.reasonTags = new ArrayList<>(reasonTags);
            this.plannerMetadata = new LinkedHashMap<>(plannerMetadata);
            this.score = score;
            this.design = design;
            this.sourceCell = sourceCell;
            this.sourceNet = sourceNet;
            this.actionParams = actionParams;
            this.recovered = recovered;
            this.criticalSinkPin = criticalSinkPin == null ? "" : criticalSinkPin;
            this.boundaryPlan = boundaryPlan;
        }

        public static List<ShortConeReplicationPlanCandidate> ranked(
            List<ShortConeReplicationPlanCandidate> candidates
        ) {
            return structuralRanked(candidates);
        }

        public static List<ShortConeReplicationPlanCandidate> structuralRanked(
            List<ShortConeReplicationPlanCandidate> candidates
        ) {
            if (candidates == null || candidates.isEmpty()) {
                return List.of();
            }
            Map<String, ShortConeReplicationPlanCandidate> byId = new LinkedHashMap<>();
            List<ClusteredCandidate> structuralCandidates = new ArrayList<>();
            for (ShortConeReplicationPlanCandidate candidate : candidates) {
                ClusteredCandidate structuralCandidate = candidate.structuralCandidate();
                byId.put(structuralCandidate.candidateId(), candidate);
                structuralCandidates.add(structuralCandidate);
            }
            List<ClusteredCandidate> rankedStructural =
                StructuralRanker.rankForTactic(
                    structuralCandidates,
                    ReplicationTactic.SHORT_CONE_REPLICATION
                );
            List<ShortConeReplicationPlanCandidate> ranked = new ArrayList<>();
            for (ClusteredCandidate structuralCandidate : rankedStructural) {
                ShortConeReplicationPlanCandidate candidate = byId.get(
                    structuralCandidate.candidateId()
                );
                if (candidate != null) {
                    ranked.add(candidate);
                }
            }
            return ranked;
        }

        private void setGeometryRank(int rank) {
            score.components.put("geometry_rank", rank);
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

        private int geometryRank() {
            Object value = score.components.get("geometry_rank");
            return value instanceof Number number ? number.intValue() : Integer.MAX_VALUE;
        }

        private boolean timingPruned() {
            return Boolean.TRUE.equals(score.components.get("rw_timing_pruned"));
        }

        private String timingPruningReason() {
            Object alias = score.components.get("short_cone_timing_pruning_reason");
            if (alias instanceof String reason && !reason.isEmpty()) {
                return reason;
            }
            Object value = score.components.get("rw_timing_pruning_reason");
            return value instanceof String reason && !reason.isEmpty()
                ? reason
                : "rw_timing_estimate_strongly_unfavorable";
        }

        private String timingPruningMessage() {
            Object value = score.components.get("rw_timing_pruning_message");
            return value instanceof String message && !message.isEmpty()
                ? message
                : "Approximate RapidWright TimingModel planner evidence pruned this short-cone candidate.";
        }

        private Map<String, Object> timingPruningSummary() {
            Map<String, Object> summary = new LinkedHashMap<>();
            summary.put("source_cell", sourceCellName);
            summary.put("source_net", sourceNetName);
            summary.put("rejection_reason", timingPruningReason());
            summary.put("message", timingPruningMessage());
            summary.put("geometry_rank", score.components.get("geometry_rank"));
            summary.put(
                "tactic_local_structural_rank",
                score.components.get("tactic_local_structural_rank")
            );
            summary.put("final_selected_rank", score.components.get("final_selected_rank"));
            summary.put("short_cone_candidate_score_components", score.components);
            summary.put("short_cone_timing_estimate", score.components.getOrDefault(
                "short_cone_timing_estimate",
                Map.of()
            ));
            summary.put("rw_timing_pruning_evidence", timingPruningEvidence());
            summary.put("short_cone_timing_pruning_evidence", score.components.getOrDefault(
                "short_cone_timing_pruning_evidence",
                timingPruningEvidence()
            ));
            return summary;
        }

        private Map<String, Object> timingPruningDiagnosticEvidence() {
            Map<String, Object> evidence = new LinkedHashMap<>();
            evidence.put("candidate_scope", "short_cone_clone");
            evidence.put("planner_score_components", score.components);
            evidence.put("short_cone_candidate_score_components", score.components);
            evidence.put("short_cone_timing_estimate", score.components.getOrDefault(
                "short_cone_timing_estimate",
                Map.of()
            ));
            evidence.put("rw_timing_pruning_evidence", timingPruningEvidence());
            evidence.put("short_cone_timing_pruning_evidence", score.components.getOrDefault(
                "short_cone_timing_pruning_evidence",
                timingPruningEvidence()
            ));
            return evidence;
        }

        private Map<String, Object> timingPruningEvidence() {
            Object value = score.components.get("rw_timing_pruning_evidence");
            if (value instanceof Map<?, ?> map && !map.isEmpty()) {
                Map<String, Object> evidence = new LinkedHashMap<>();
                for (Map.Entry<?, ?> entry : map.entrySet()) {
                    evidence.put(String.valueOf(entry.getKey()), entry.getValue());
                }
                return evidence;
            }
            return TimingEstimatePruning.pruningEvidence(score.components);
        }

        private String toPlanJson(
            PlanJsonBuilder builder,
            int candidateRank,
            int rankedCandidateCount,
            Map<String, Object> searchSummary
        ) {
            Map<String, Object> rankedSelectedObjectExtras =
                new LinkedHashMap<>(selectedObjectExtras);
            rankedSelectedObjectExtras.put("short_cone_candidate_rank", candidateRank);
            rankedSelectedObjectExtras.put("short_cone_candidate_score", score.score);
            putStructuralMetadata(rankedSelectedObjectExtras, score.components);
            rankedSelectedObjectExtras.put("final_selected_rank", candidateRank);
            rankedSelectedObjectExtras.put("short_cone_ranked_candidate_count", rankedCandidateCount);
            rankedSelectedObjectExtras.put("short_cone_candidate_score_components", score.components);
            rankedSelectedObjectExtras.put("planner_score_components", score.components);
            rankedSelectedObjectExtras.put(
                "short_cone_boundary_evidence",
                score.components.getOrDefault("short_cone_boundary_evidence", Map.of())
            );
            if (score.components.containsKey("rw_timing_estimate")) {
                rankedSelectedObjectExtras.put(
                    "rw_timing_estimate",
                    score.components.get("rw_timing_estimate")
                );
                rankedSelectedObjectExtras.put(
                    "short_cone_timing_estimate",
                    score.components.get("short_cone_timing_estimate")
                );
            }
            Map<String, Object> rankedPlannerMetadata = new LinkedHashMap<>(plannerMetadata);
            rankedPlannerMetadata.put("planner_score", score.score);
            rankedPlannerMetadata.put("short_cone_candidate_rank", candidateRank);
            putStructuralMetadata(rankedPlannerMetadata, score.components);
            rankedPlannerMetadata.put("final_selected_rank", candidateRank);
            rankedPlannerMetadata.put("short_cone_ranked_candidate_count", rankedCandidateCount);
            rankedPlannerMetadata.put("short_cone_candidate_score_components", score.components);
            rankedPlannerMetadata.put("planner_score_components", score.components);
            rankedPlannerMetadata.put("short_cone_candidate_search", "ranked_short_cone_replication_v1");
            rankedPlannerMetadata.put(
                "short_cone_boundary_evidence",
                score.components.getOrDefault("short_cone_boundary_evidence", Map.of())
            );
            if (score.components.containsKey("short_cone_timing_estimate")) {
                rankedPlannerMetadata.put(
                    "short_cone_timing_estimate",
                    score.components.get("short_cone_timing_estimate")
                );
            }
            if (searchSummary != null && !searchSummary.isEmpty()) {
                Map<String, Object> summary = new LinkedHashMap<>(searchSummary);
                summary.put("accepted_plan_candidate_count", rankedCandidateCount);
                summary.put("ranked_plan_candidate_count", rankedCandidateCount);
                summary.put("selected_plan_candidate_rank", candidateRank);
                score.components.put("short_cone_search_summary", summary);
                rankedPlannerMetadata.put("short_cone_search_summary", summary);
                rankedSelectedObjectExtras.put("short_cone_search_summary", summary);
            }
            List<String> rankedReasonTags = new ArrayList<>(reasonTags);
            addUnique(rankedReasonTags, "ranked_short_cone_candidate_search_v1");
            addUnique(rankedReasonTags, "ranked_topology_benefit_candidate");
            return builder.build(
                sourceCellName,
                sourceNetName,
                driverPin,
                partition.replicaGroupPinSets.size(),
                partition,
                placementTargetMaps(placementTargets),
                rankedSelectedObjectExtras,
                rankedReasonTags,
                rankedPlannerMetadata
            );
        }

        private ClusteredCandidate structuralCandidate() {
            int coneCellCount = cone == null ? 1 : Math.max(1, cone.cellCount());
            String tieBreaker = sourceCellName
                + "|"
                + sourceNetName
                + "|"
                + partition.partitionKey()
                + "|"
                + coneCellCount
                + "|"
                + ReplicationCandidateEnvelope.placementTieBreaker(placementTargets);
            StructuralImpact impact = StructuralImpact
                .builder(structuralImpactClass())
                .criticalPathRank(
                    (int) Math.round(doubleComponent(score.components, "critical_path_index"))
                )
                .movedCriticalSinkCount(partition.criticalSinkMovedToReplica() ? 1 : 0)
                .sourceFanoutDrop(partition.replicaGroupPins.size())
                .sourceSpanDrop(StructuralRanker.sourceSpanDropClass(
                    doubleComponent(score.components, "output_route_span_reduction")
                ))
                .placementQualityClass(StructuralRanker.placementQualityClass(
                    doubleComponent(score.components, "placement_quality_score")
                ))
                .boundaryRepairClass(StructuralRanker.boundaryRepairClass(
                    doubleComponent(score.components, "total_short_cone_boundary_cost")
                ))
                .build();
            int replicaCount = partition.replicaGroupPinSets.size();
            int changedCells = Math.max(1, placementTargets.size());
            return new ClusteredCandidate(
                "short_cone|" + tieBreaker,
                ReplicationTactic.SHORT_CONE_REPLICATION,
                FunctionalProof.safe(),
                impact,
                EditSize.of(
                    Math.max(changedCells, replicaCount * coneCellCount),
                    Math.max(replicaCount, changedCells),
                    partition.replicaGroupPins.size(),
                    partition.replicaGroupPins.size()
                ),
                CandidatePlanFactory.EMPTY,
                tieBreaker,
                Map.of()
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

    private static double doubleComponent(Map<String, Object> components, String key) {
        Object value = components == null ? null : components.get(key);
        return value instanceof Number number ? number.doubleValue() : 0.0;
    }

    private static void addUnique(List<String> values, String value) {
        if (value != null && !value.isEmpty() && !values.contains(value)) {
            values.add(value);
        }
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
}
