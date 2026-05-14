package com.fpl26.rw.edit.lut;

import com.fpl26.rw.edit.ReplicationCandidateEnvelope;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.ReplicationActionParams;
import com.fpl26.rw.edit.SinkPartitioning.SinkPartitionPlan;
import com.fpl26.rw.edit.TimingEstimatePruning;
import com.fpl26.rw.edit.TimingEstimateService;
import com.fpl26.rw.edit.lut.LutReplicationScoring.LutCandidateScore;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static com.fpl26.rw.edit.PlacementSearch.placementTargetMaps;
import static com.fpl26.rw.edit.lut.LutReplicationScoring.addRwTimingEstimateEvidence;
import static com.fpl26.rw.edit.lut.LutReplicationScoring.addRwTimingEstimateSkipped;

public final class LutCellReplicationPlanner {
    private LutCellReplicationPlanner() {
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
        List<LutReplicationPlanCandidate> candidates,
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
        List<LutReplicationPlanCandidate> candidates,
        Map<String, Object> searchSummary,
        TimingEstimateService timingEstimateService,
        PlanJsonBuilder builder,
        TimingPrunedCandidateRecorder timingPrunedCandidateRecorder
    ) {
        if (candidates == null || candidates.isEmpty()) {
            return List.of();
        }
        List<LutReplicationPlanCandidate> geometryRanked =
            LutReplicationPlanCandidate.ranked(candidates);
        for (int index = 0; index < geometryRanked.size(); index++) {
            geometryRanked.get(index).setGeometryRank(index + 1);
        }
        List<LutReplicationPlanCandidate> ranked =
            LutReplicationPlanCandidate.timingRankedIfEnabled(geometryRanked);
        for (int index = 0; index < ranked.size(); index++) {
            ranked.get(index).setRwTimingRank(index + 1);
        }
        int rank = 0;
        List<Map<String, Object>> timingPrunedCandidates = new ArrayList<>();
        List<ReplicationCandidateEnvelope> envelopes = new ArrayList<>();
        for (LutReplicationPlanCandidate candidate : ranked) {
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
            envelopes.add(lutEnvelope(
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

    private static ReplicationCandidateEnvelope lutEnvelope(
        LutReplicationPlanCandidate candidate,
        TimingEstimateService timingEstimateService,
        PlanJsonBuilder builder,
        TimingPrunedCandidateRecorder timingPrunedCandidateRecorder,
        int localRankedCandidateCount,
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
        return new ReplicationCandidateEnvelope(
            "lut_cell_replication_v1",
            candidate.sourceCellName,
            candidate.sourceNetName,
            candidate.driverPin,
            candidate.score.score,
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
                components.put("cross_tactic_candidate_ranker", "replication_candidate_envelope_v1");
                components.put("cross_tactic_final_rank", finalRank);
                components.put("cross_tactic_ranked_candidate_count", rankedCandidateCount);
                return candidate.toPlanJson(
                    builder,
                    finalRank,
                    localRankedCandidateCount,
                    searchSummary
                );
            },
            candidate.timingEstimateEnabled() && timingEstimateService != null
                ? candidate.timingEstimateMaxCandidates()
                : 0,
            candidate.timingEstimateEnabled() && timingEstimateService != null
                ? timingRank -> candidate.addTimingEstimateEvidence(timingEstimateService, timingRank)
                : null,
            candidate.timingEstimateEnabled() && timingEstimateService != null
                ? (timingRank, reason) -> candidate.addTimingEstimateSkipped(timingRank, reason)
                : null,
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
            "cross_tactic_incomplete_timing_fallback_penalty",
            actionParams.crossTacticIncompleteTimingFallbackPenalty
        );
        components.put(
            "cross_tactic_model_eligible_rank_penalty",
            actionParams.crossTacticModelEligibleRankPenalty
        );
        components.put(
            "cross_tactic_changed_cell_rank_penalty",
            actionParams.crossTacticChangedCellRankPenalty
        );
        components.put(
            "cross_tactic_changed_net_rank_penalty",
            actionParams.crossTacticChangedNetRankPenalty
        );
    }

    private static Map<String, Object> timingPrunedSearchSummary(
        Map<String, Object> searchSummary,
        List<Map<String, Object>> timingPrunedCandidates
    ) {
        if (timingPrunedCandidates == null || timingPrunedCandidates.isEmpty()) {
            return searchSummary;
        }
        Map<String, Object> summary = new LinkedHashMap<>(
            searchSummary == null ? Map.of() : searchSummary
        );
        summary.put("rw_timing_pruned_candidate_count", timingPrunedCandidates.size());
        summary.put("rw_timing_pruned_candidate_samples", sampleMaps(timingPrunedCandidates, 8));
        return summary;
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

    public static final class LutReplicationPlanCandidate {
        public final String sourceCellName;
        public final String sourceNetName;
        public final String driverPin;
        public final SinkPartitionPlan partition;
        public final List<PlacementTarget> placementTargets;
        public final Map<String, Object> selectedObjectExtras;
        public final List<String> reasonTags;
        public final Map<String, Object> plannerMetadata;
        public final LutCandidateScore score;
        private final Design design;
        private final Cell sourceCell;
        private final Net sourceNet;
        private final ReplicationActionParams actionParams;
        private final RecoveredSinkSet recovered;
        private final String criticalSinkPin;
        private final List<Map<String, Object>> boundaryEvidenceByReplica;

        public LutReplicationPlanCandidate(
            String sourceCellName,
            String sourceNetName,
            String driverPin,
            SinkPartitionPlan partition,
            List<PlacementTarget> placementTargets,
            Map<String, Object> selectedObjectExtras,
            List<String> reasonTags,
            Map<String, Object> plannerMetadata,
            LutCandidateScore score
        ) {
            this(
                sourceCellName,
                sourceNetName,
                driverPin,
                partition,
                placementTargets,
                selectedObjectExtras,
                reasonTags,
                plannerMetadata,
                score,
                null,
                null,
                null,
                null,
                null,
                "",
                List.of()
            );
        }

        public LutReplicationPlanCandidate(
            String sourceCellName,
            String sourceNetName,
            String driverPin,
            SinkPartitionPlan partition,
            List<PlacementTarget> placementTargets,
            Map<String, Object> selectedObjectExtras,
            List<String> reasonTags,
            Map<String, Object> plannerMetadata,
            LutCandidateScore score,
            Design design,
            Cell sourceCell,
            Net sourceNet,
            ReplicationActionParams actionParams,
            RecoveredSinkSet recovered,
            String criticalSinkPin,
            List<Map<String, Object>> boundaryEvidenceByReplica
        ) {
            this.sourceCellName = sourceCellName;
            this.sourceNetName = sourceNetName;
            this.driverPin = driverPin;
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
            this.boundaryEvidenceByReplica = copyMapList(boundaryEvidenceByReplica);
        }

        public static List<LutReplicationPlanCandidate> ranked(
            List<LutReplicationPlanCandidate> candidates
        ) {
            List<LutReplicationPlanCandidate> ranked = new ArrayList<>(candidates);
            ranked.sort(
                Comparator
                    .comparingDouble((LutReplicationPlanCandidate candidate) -> candidate.score.score)
                    .reversed()
                    .thenComparing(
                        candidate -> candidate.partition.criticalSinkMovedToReplica() ? 0 : 1
                    )
                    .thenComparing(
                        Comparator.comparingInt(
                            (LutReplicationPlanCandidate candidate) ->
                                candidate.partition.replicaGroupPins.size()
                        ).reversed()
                    )
                    .thenComparing(
                        Comparator.comparingInt(
                            (LutReplicationPlanCandidate candidate) ->
                                candidate.placementTargets.size()
                        )
                    )
                    .thenComparing(candidate -> candidate.sourceCellName)
                    .thenComparing(candidate -> candidate.sourceNetName)
                    .thenComparing(candidate -> candidate.partition.partitionKey())
            );
            return ranked;
        }

        public static List<LutReplicationPlanCandidate> timingRankedIfEnabled(
            List<LutReplicationPlanCandidate> geometryRanked
        ) {
            if (geometryRanked == null || geometryRanked.isEmpty()) {
                return List.of();
            }
            if (!geometryRanked.get(0).timingEstimateUseForRanking()) {
                return new ArrayList<>(geometryRanked);
            }
            int prefixSize = 0;
            for (LutReplicationPlanCandidate candidate : geometryRanked) {
                if (!candidate.hasTimingEstimateWithinBudget()) {
                    break;
                }
                prefixSize++;
            }
            if (prefixSize <= 1) {
                return new ArrayList<>(geometryRanked);
            }
            List<LutReplicationPlanCandidate> prefix =
                new ArrayList<>(geometryRanked.subList(0, prefixSize));
            List<LutReplicationPlanCandidate> complete = new ArrayList<>();
            List<LutReplicationPlanCandidate> incomplete = new ArrayList<>();
            for (LutReplicationPlanCandidate candidate : prefix) {
                if (candidate.timingEstimateComplete()) {
                    complete.add(candidate);
                } else {
                    incomplete.add(candidate);
                }
            }
            complete.sort(
                Comparator
                    .comparingDouble(
                        LutReplicationPlanCandidate::timingOrderingScoreOrFloor
                    ).reversed()
                    .thenComparingInt(LutReplicationPlanCandidate::geometryRank)
            );
            List<LutReplicationPlanCandidate> ranked = new ArrayList<>(complete);
            ranked.addAll(incomplete);
            ranked.addAll(geometryRanked.subList(prefixSize, geometryRanked.size()));
            return ranked;
        }

        private boolean timingEstimateEnabled() {
            return actionParams != null && actionParams.timingEstimateEnabled;
        }

        private boolean timingEstimateUseForRanking() {
            return actionParams != null
                && actionParams.timingEstimateEnabled
                && actionParams.timingEstimateUseForRanking;
        }

        private int timingEstimateMaxCandidates() {
            return actionParams == null
                ? 0
                : Math.max(0, actionParams.timingEstimateMaxCandidates);
        }

        private void addTimingEstimateEvidence(
            TimingEstimateService timingEstimateService,
            int timingCandidateRank
        ) {
            addRwTimingEstimateEvidence(
                design,
                sourceCell,
                sourceNet,
                actionParams,
                driverPin,
                criticalSinkPin,
                recovered,
                partition,
                placementTargets,
                boundaryEvidenceByReplica,
                score.components,
                timingEstimateService,
                timingCandidateRank
            );
        }

        private void addTimingEstimateSkipped(int timingCandidateRank, String reason) {
            addRwTimingEstimateSkipped(
                actionParams,
                score.components,
                timingCandidateRank,
                reason
            );
        }

        private void setGeometryRank(int rank) {
            score.components.put("geometry_rank", rank);
        }

        private void setRwTimingRank(int rank) {
            score.components.put("rw_timing_rank", rank);
        }

        private void setFinalSelectedRank(int rank) {
            score.components.put("final_selected_rank", rank);
        }

        private int geometryRank() {
            Object value = score.components.get("geometry_rank");
            return value instanceof Number number ? number.intValue() : Integer.MAX_VALUE;
        }

        private boolean hasTimingEstimateWithinBudget() {
            return score.components.containsKey("rw_timing_candidate_rank")
                && !"timing_estimate_max_candidates_exhausted".equals(
                    timingModelStatusReason()
                );
        }

        private boolean timingEstimateComplete() {
            return "complete".equals(String.valueOf(
                score.components.getOrDefault("rw_timing_model_status", "")
            ));
        }

        private String timingModelStatusReason() {
            Object estimate = score.components.get("rw_timing_estimate");
            if (estimate instanceof Map<?, ?> map) {
                Object reason = map.get("model_status_reason");
                return reason == null ? "" : String.valueOf(reason);
            }
            return "";
        }

        private double timingOrderingScoreOrFloor() {
            Object value = score.components.get("rw_timing_candidate_ordering_score");
            return value instanceof Number number ? number.doubleValue() : -Double.MAX_VALUE;
        }

        private boolean timingPruned() {
            return Boolean.TRUE.equals(score.components.get("rw_timing_pruned"));
        }

        private String timingPruningReason() {
            Object value = score.components.get("rw_timing_pruning_reason");
            return value instanceof String reason && !reason.isEmpty()
                ? reason
                : "rw_timing_estimate_strongly_unfavorable";
        }

        private String timingPruningMessage() {
            Object value = score.components.get("rw_timing_pruning_message");
            return value instanceof String message && !message.isEmpty()
                ? message
                : "Approximate RapidWright TimingModel planner evidence pruned this candidate.";
        }

        private Map<String, Object> timingPruningSummary() {
            Map<String, Object> summary = new LinkedHashMap<>();
            summary.put("source_cell", sourceCellName);
            summary.put("source_net", sourceNetName);
            summary.put("rejection_reason", timingPruningReason());
            summary.put("message", timingPruningMessage());
            summary.put("geometry_rank", score.components.get("geometry_rank"));
            summary.put("rw_timing_rank", score.components.get("rw_timing_rank"));
            summary.put("final_selected_rank", score.components.get("final_selected_rank"));
            summary.put("rw_timing_pruning_evidence", timingPruningEvidence());
            return summary;
        }

        private Map<String, Object> timingPruningDiagnosticEvidence() {
            Map<String, Object> evidence = new LinkedHashMap<>();
            evidence.put("candidate_scope", "lut_cell_clone");
            evidence.put("planner_score_components", score.components);
            evidence.put("rw_timing_pruning_evidence", timingPruningEvidence());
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
            rankedSelectedObjectExtras.put("lut_candidate_rank", candidateRank);
            rankedSelectedObjectExtras.put("lut_candidate_score", score.score);
            rankedSelectedObjectExtras.put("geometry_rank", score.components.get("geometry_rank"));
            rankedSelectedObjectExtras.put("rw_timing_rank", score.components.get("rw_timing_rank"));
            rankedSelectedObjectExtras.put("final_selected_rank", candidateRank);
            rankedSelectedObjectExtras.put("lut_ranked_candidate_count", rankedCandidateCount);
            Map<String, Object> rankedPlannerMetadata = new LinkedHashMap<>(plannerMetadata);
            rankedPlannerMetadata.put("planner_score", score.score);
            rankedPlannerMetadata.put("lut_candidate_rank", candidateRank);
            rankedPlannerMetadata.put("geometry_rank", score.components.get("geometry_rank"));
            rankedPlannerMetadata.put("rw_timing_rank", score.components.get("rw_timing_rank"));
            rankedPlannerMetadata.put("final_selected_rank", candidateRank);
            rankedPlannerMetadata.put("lut_ranked_candidate_count", rankedCandidateCount);
            rankedPlannerMetadata.put("lut_candidate_score_components", score.components);
            rankedPlannerMetadata.put("planner_score_components", score.components);
            rankedPlannerMetadata.put("lut_candidate_search", "ranked_controlled_lut_clone_v1");
            if (searchSummary != null && !searchSummary.isEmpty()) {
                Map<String, Object> summary = new LinkedHashMap<>(searchSummary);
                summary.put("accepted_plan_candidate_count", rankedCandidateCount);
                summary.put("ranked_plan_candidate_count", rankedCandidateCount);
                summary.put("selected_plan_candidate_rank", candidateRank);
                rankedPlannerMetadata.put("lut_search_summary", summary);
            }
            List<String> rankedReasonTags = new ArrayList<>(reasonTags);
            addUnique(rankedReasonTags, "ranked_lut_candidate_search_v1");
            addUnique(rankedReasonTags, "ranked_physical_benefit_candidate");
            return builder.build(
                sourceCellName,
                sourceNetName,
                driverPin,
                placementTargets.size(),
                partition,
                placementTargetMaps(placementTargets),
                rankedSelectedObjectExtras,
                rankedReasonTags,
                rankedPlannerMetadata
            );
        }
    }

    private static List<Map<String, Object>> copyMapList(List<Map<String, Object>> maps) {
        if (maps == null || maps.isEmpty()) {
            return List.of();
        }
        List<Map<String, Object>> copy = new ArrayList<>();
        for (Map<String, Object> map : maps) {
            if (map != null) {
                copy.add(new LinkedHashMap<>(map));
            }
        }
        return copy;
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
