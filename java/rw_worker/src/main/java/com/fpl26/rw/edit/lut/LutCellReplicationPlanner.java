package com.fpl26.rw.edit.lut;

import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.SinkPartitioning.SinkPartitionPlan;
import com.fpl26.rw.edit.lut.LutReplicationScoring.LutCandidateScore;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static com.fpl26.rw.edit.PlacementSearch.placementTargetMaps;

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

    public static String selectPlanJson(
        List<LutReplicationPlanCandidate> candidates,
        Collection<String> suppressedScopes,
        Map<String, Object> searchSummary,
        PlanJsonBuilder builder
    ) {
        if (candidates == null || candidates.isEmpty()) {
            return "";
        }
        List<LutReplicationPlanCandidate> ranked = LutReplicationPlanCandidate.ranked(candidates);
        int rank = 0;
        for (LutReplicationPlanCandidate candidate : ranked) {
            rank++;
            String planJson = candidate.toPlanJson(builder, rank, ranked.size(), searchSummary);
            String scopeDigest = optionalStringField(planJson, "scope_digest");
            if (suppressedScopes != null && suppressedScopes.contains(scopeDigest)) {
                continue;
            }
            return planJson;
        }
        return "";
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
            this.sourceCellName = sourceCellName;
            this.sourceNetName = sourceNetName;
            this.driverPin = driverPin;
            this.partition = partition;
            this.placementTargets = new ArrayList<>(placementTargets);
            this.selectedObjectExtras = new LinkedHashMap<>(selectedObjectExtras);
            this.reasonTags = new ArrayList<>(reasonTags);
            this.plannerMetadata = new LinkedHashMap<>(plannerMetadata);
            this.score = score;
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
            rankedSelectedObjectExtras.put("lut_ranked_candidate_count", rankedCandidateCount);
            Map<String, Object> rankedPlannerMetadata = new LinkedHashMap<>(plannerMetadata);
            rankedPlannerMetadata.put("planner_score", score.score);
            rankedPlannerMetadata.put("lut_candidate_rank", candidateRank);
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
