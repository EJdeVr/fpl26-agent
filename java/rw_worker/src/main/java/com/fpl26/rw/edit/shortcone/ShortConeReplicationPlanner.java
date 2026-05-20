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
import com.fpl26.rw.edit.ClusteredSandboxEditPlanFactory;
import com.fpl26.rw.edit.SinkPartitioning.SinkPartitionPlan;
import com.fpl26.rw.edit.StructuralImpact;
import com.fpl26.rw.edit.StructuralImpactClass;
import com.fpl26.rw.edit.StructuralRanker;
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

    public static String selectPlanJson(
        List<ShortConeReplicationPlanCandidate> candidates,
        Collection<String> suppressedScopes,
        Map<String, Object> searchSummary,
        PlanJsonBuilder builder
    ) {
        return ReplicationCandidateEnvelope.selectPlanJson(
            candidateEnvelopes(
                candidates,
                searchSummary,
                builder
            ),
            suppressedScopes,
            null
        );
    }

    public static List<ReplicationCandidateEnvelope> candidateEnvelopes(
        List<ShortConeReplicationPlanCandidate> candidates,
        Map<String, Object> searchSummary,
        PlanJsonBuilder builder
    ) {
        if (candidates == null || candidates.isEmpty()) {
            return List.of();
        }
        List<ShortConeReplicationPlanCandidate> ranked =
            ShortConeReplicationPlanCandidate.structuralRanked(candidates);
        for (int index = 0; index < ranked.size(); index++) {
            ranked.get(index).setStructuralRank(index + 1, ranked.size());
        }
        int rank = 0;
        List<ReplicationCandidateEnvelope> envelopes = new ArrayList<>();
        for (ShortConeReplicationPlanCandidate candidate : ranked) {
            rank++;
            candidate.setFinalSelectedRank(rank);
            envelopes.add(shortConeEnvelope(
                candidate,
                builder,
                ranked.size(),
                searchSummary
            ));
        }
        return envelopes;
    }

    private static ReplicationCandidateEnvelope shortConeEnvelope(
        ShortConeReplicationPlanCandidate candidate,
        PlanJsonBuilder builder,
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
        components.put(
            "sandbox_family_key",
            "short_cone|"
                + candidate.sourceNetName
                + "|"
                + candidate.partition.partitionKey()
                + "|"
                + coneCellCount
        );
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
                ""
            ),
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
                    localRankedCandidateCount,
                    searchSummary
                );
            },
            (finalRank, rankedCandidateCount, timingContext) ->
                ClusteredSandboxEditPlanFactory.fromClusteredPlanFields(
                    "short_cone|" + tieBreaker,
                    timingContext,
                    "short_cone_replication_v1",
                    "short_cone",
                    candidate.sourceCellName,
                    candidate.sourceNetName,
                    candidate.driverPin,
                    replicaCount,
                    candidate.partition,
                    placementTargetMaps(candidate.placementTargets),
                    candidate.selectedObjectExtras,
                    candidate.actionParams.toMap(),
                    tieBreaker
                ),
            0,
            null,
            null,
            null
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
            "clustered_sandbox_design_cache_memory_mb",
            actionParams.clusteredSandboxDesignCacheMemoryMb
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
        private final ReplicationActionParams actionParams;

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
            this.actionParams = actionParams;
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
                Map.of(
                    "sandbox_family_key",
                    "short_cone|"
                        + sourceNetName
                        + "|"
                        + partition.partitionKey()
                        + "|"
                        + coneCellCount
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
