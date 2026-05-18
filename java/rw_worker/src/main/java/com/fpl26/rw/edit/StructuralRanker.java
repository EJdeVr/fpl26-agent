package com.fpl26.rw.edit;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

public final class StructuralRanker {
    public static final String POLICY = "structural_rank_v1";
    private static final int MAX_LOGGED_TIE_BREAKER_CHARS = 256;

    private StructuralRanker() {
    }

    public static List<ClusteredCandidate> rankForTactic(
        Collection<ClusteredCandidate> candidates,
        ReplicationTactic tactic
    ) {
        List<ClusteredCandidate> ranked = rankableCandidates(candidates);
        ranked.removeIf(candidate -> candidate.tactic() != tactic);
        ranked.sort(comparatorFor(tactic));
        return ranked;
    }

    public static List<ClusteredCandidate> rankGlobally(
        Collection<ClusteredCandidate> candidates
    ) {
        List<ClusteredCandidate> ranked = rankableCandidates(candidates);
        ranked.sort(StructuralRanker::compareGlobal);
        return ranked;
    }

    public static Comparator<ClusteredCandidate> comparatorFor(ReplicationTactic tactic) {
        if (tactic == null) {
            throw new IllegalArgumentException("replication tactic is required");
        }
        if (tactic == ReplicationTactic.EQUIVALENT_DRIVER_REWIRE) {
            return StructuralRanker::compareEquivalentDriver;
        }
        return StructuralRanker::compareCloneReplication;
    }

    public static int compareDestinationBurden(
        ClusteredCandidate left,
        ClusteredCandidate right
    ) {
        int comparison = compareAsc(
            left.impact().destinationCriticalTouchCount(),
            right.impact().destinationCriticalTouchCount()
        );
        if (comparison != 0) {
            return comparison;
        }
        comparison = compareAsc(
            left.impact().destinationFanoutAfter(),
            right.impact().destinationFanoutAfter()
        );
        if (comparison != 0) {
            return comparison;
        }
        comparison = compareAsc(
            left.impact().destinationFanoutGrowth(),
            right.impact().destinationFanoutGrowth()
        );
        if (comparison != 0) {
            return comparison;
        }
        comparison = compareAsc(
            left.impact().destinationSpanGrowth(),
            right.impact().destinationSpanGrowth()
        );
        if (comparison != 0) {
            return comparison;
        }
        return compareAsc(
            left.impact().movedOutsideDestinationFootprintCount(),
            right.impact().movedOutsideDestinationFootprintCount()
        );
    }

    public static StructuralImpactClass impactClass(
        boolean criticalSinkMoved,
        String pathImpactProofKind
    ) {
        if (criticalSinkMoved) {
            return StructuralImpactClass.DIRECT_CRITICAL_SINK_MOVE;
        }
        String normalized = pathImpactProofKind == null ? "" : pathImpactProofKind.trim();
        if (!normalized.isEmpty()
            && !"none".equals(normalized)
            && !"missing".equals(normalized)) {
            return StructuralImpactClass.CRITICAL_BRANCH_LOAD_RELIEF;
        }
        return StructuralImpactClass.SOURCE_RELIEF_ONLY;
    }

    public static int sourceSpanDropClass(double spanDrop) {
        if (!Double.isFinite(spanDrop) || spanDrop <= 0.0) {
            return 0;
        }
        return (int) Math.round(spanDrop * 1000.0);
    }

    public static int placementQualityClass(double normalizedQuality) {
        if (!Double.isFinite(normalizedQuality)) {
            return Integer.MAX_VALUE;
        }
        double clamped = Math.max(0.0, Math.min(1.0, normalizedQuality));
        return (int) Math.round((1.0 - clamped) * 1000000.0);
    }

    public static int boundaryRepairClass(double boundaryCost) {
        if (!Double.isFinite(boundaryCost)) {
            return Integer.MAX_VALUE;
        }
        return Math.max(0, (int) Math.round(Math.max(0.0, boundaryCost) * 1000.0));
    }

    public static void putStructuralRankEvidence(
        Map<String, Object> components,
        ClusteredCandidate candidate,
        int rank,
        int candidateCount
    ) {
        if (components == null || candidate == null) {
            return;
        }
        StructuralImpact impact = candidate.impact();
        components.put("structural_rank_policy", POLICY);
        components.put("structural_impact_class", impact.impactClass().evidenceValue());
        components.put("critical_path_rank", impact.criticalPathRank());
        components.put("moved_critical_sink_count", impact.movedCriticalSinkCount());
        components.put("source_fanout_drop", impact.sourceFanoutDrop());
        components.put("source_span_drop", impact.sourceSpanDrop());
        components.put("destination_fanout_before", impact.destinationFanoutBefore());
        components.put("destination_fanout_after", impact.destinationFanoutAfter());
        components.put("destination_fanout_growth", impact.destinationFanoutGrowth());
        components.put("destination_span_before", impact.destinationSpanBefore());
        components.put("destination_span_after", impact.destinationSpanAfter());
        components.put("destination_span_growth", impact.destinationSpanGrowth());
        components.put(
            "destination_critical_touch_count",
            impact.destinationCriticalTouchCount()
        );
        components.put(
            "moved_outside_destination_footprint_count",
            impact.movedOutsideDestinationFootprintCount()
        );
        components.put("placement_quality_class", impact.placementQualityClass());
        components.put("boundary_repair_class", impact.boundaryRepairClass());
        components.put("edit_size", candidate.editSize().toMap());
        components.put("structural_rank", Math.max(1, rank));
        components.put("tactic_local_structural_rank", Math.max(1, rank));
        components.put("structural_ranked_candidate_count", Math.max(0, candidateCount));
        components.put("structural_rank_tie_breaker", loggedTieBreaker(candidate.deterministicKey()));
        components.put("structural_rank_summary", structuralRankSummary(candidate));
    }

    private static List<ClusteredCandidate> rankableCandidates(
        Collection<ClusteredCandidate> candidates
    ) {
        List<ClusteredCandidate> ranked = new ArrayList<>();
        if (candidates == null) {
            return ranked;
        }
        for (ClusteredCandidate candidate : candidates) {
            if (candidate != null && candidate.rankable()) {
                ranked.add(candidate);
            }
        }
        return ranked;
    }

    private static Map<String, Object> structuralRankSummary(ClusteredCandidate candidate) {
        Map<String, Object> summary = new LinkedHashMap<>();
        summary.put("candidate_id", loggedTieBreaker(candidate.candidateId()));
        summary.put("replication_type", candidate.tactic().replicationType());
        summary.put("structural_impact", candidate.impact().toMap());
        summary.put("edit_size", candidate.editSize().toMap());
        summary.put("deterministic_key", loggedTieBreaker(candidate.deterministicKey()));
        return summary;
    }

    private static String loggedTieBreaker(String deterministicKey) {
        if (deterministicKey == null) {
            return "";
        }
        if (deterministicKey.length() <= MAX_LOGGED_TIE_BREAKER_CHARS) {
            return deterministicKey;
        }
        return "sha256:" + sha256Hex(deterministicKey)
            + ":length=" + deterministicKey.length();
    }

    private static String sha256Hex(String value) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] bytes = digest.digest(value.getBytes(StandardCharsets.UTF_8));
            StringBuilder builder = new StringBuilder(bytes.length * 2);
            for (byte item : bytes) {
                builder.append(String.format("%02x", item & 0xff));
            }
            return builder.toString();
        } catch (NoSuchAlgorithmException exc) {
            throw new IllegalStateException("SHA-256 digest unavailable", exc);
        }
    }

    private static int compareCloneReplication(
        ClusteredCandidate left,
        ClusteredCandidate right
    ) {
        int comparison = compareCommonRelief(left, right);
        if (comparison != 0) {
            return comparison;
        }
        comparison = compareAsc(
            left.impact().placementQualityClass(),
            right.impact().placementQualityClass()
        );
        if (comparison != 0) {
            return comparison;
        }
        comparison = compareAsc(
            left.impact().boundaryRepairClass(),
            right.impact().boundaryRepairClass()
        );
        if (comparison != 0) {
            return comparison;
        }
        return compareDeterministic(left, right);
    }

    private static int compareEquivalentDriver(
        ClusteredCandidate left,
        ClusteredCandidate right
    ) {
        int comparison = compareCommonRelief(left, right);
        if (comparison != 0) {
            return comparison;
        }
        comparison = compareDestinationBurden(left, right);
        if (comparison != 0) {
            return comparison;
        }
        return compareDeterministic(left, right);
    }

    private static int compareGlobal(ClusteredCandidate left, ClusteredCandidate right) {
        int comparison = compareDesc(
            left.impact().impactClass().rankPriority(),
            right.impact().impactClass().rankPriority()
        );
        if (comparison != 0) {
            return comparison;
        }
        comparison = compareDesc(
            left.impact().movedCriticalSinkCount(),
            right.impact().movedCriticalSinkCount()
        );
        if (comparison != 0) {
            return comparison;
        }
        comparison = compareCriticalPathRank(left, right);
        if (comparison != 0) {
            return comparison;
        }
        comparison = compareDesc(
            left.impact().sourceFanoutDrop(),
            right.impact().sourceFanoutDrop()
        );
        if (comparison != 0) {
            return comparison;
        }
        if (left.tactic() == ReplicationTactic.EQUIVALENT_DRIVER_REWIRE
            || right.tactic() == ReplicationTactic.EQUIVALENT_DRIVER_REWIRE) {
            comparison = compareDestinationBurden(left, right);
            if (comparison != 0) {
                return comparison;
            }
        } else {
            comparison = compareAsc(
                left.impact().placementQualityClass(),
                right.impact().placementQualityClass()
            );
            if (comparison != 0) {
                return comparison;
            }
            comparison = compareAsc(
                left.impact().boundaryRepairClass(),
                right.impact().boundaryRepairClass()
            );
            if (comparison != 0) {
                return comparison;
            }
        }
        comparison = compareAsc(
            left.editSize().totalChangedObjects(),
            right.editSize().totalChangedObjects()
        );
        if (comparison != 0) {
            return comparison;
        }
        comparison = compareDesc(left.impact().sourceSpanDrop(), right.impact().sourceSpanDrop());
        if (comparison != 0) {
            return comparison;
        }
        comparison = compareAsc(
            left.tactic().conservativeTieBreakerOrder(),
            right.tactic().conservativeTieBreakerOrder()
        );
        if (comparison != 0) {
            return comparison;
        }
        return compareDeterministic(left, right);
    }

    private static int compareCommonRelief(ClusteredCandidate left, ClusteredCandidate right) {
        int comparison = compareDesc(
            left.impact().impactClass().rankPriority(),
            right.impact().impactClass().rankPriority()
        );
        if (comparison != 0) {
            return comparison;
        }
        comparison = compareDesc(
            left.impact().movedCriticalSinkCount(),
            right.impact().movedCriticalSinkCount()
        );
        if (comparison != 0) {
            return comparison;
        }
        comparison = compareCriticalPathRank(left, right);
        if (comparison != 0) {
            return comparison;
        }
        comparison = compareDesc(
            left.impact().sourceFanoutDrop(),
            right.impact().sourceFanoutDrop()
        );
        if (comparison != 0) {
            return comparison;
        }
        return compareDesc(left.impact().sourceSpanDrop(), right.impact().sourceSpanDrop());
    }

    private static int compareDeterministic(ClusteredCandidate left, ClusteredCandidate right) {
        int comparison = compareAsc(
            left.editSize().totalChangedObjects(),
            right.editSize().totalChangedObjects()
        );
        if (comparison != 0) {
            return comparison;
        }
        comparison = left.deterministicKey().compareTo(right.deterministicKey());
        if (comparison != 0) {
            return comparison;
        }
        return left.candidateId().compareTo(right.candidateId());
    }

    private static int compareDesc(int left, int right) {
        return Integer.compare(right, left);
    }

    private static int compareAsc(int left, int right) {
        return Integer.compare(left, right);
    }

    private static int compareCriticalPathRank(
        ClusteredCandidate left,
        ClusteredCandidate right
    ) {
        return compareAsc(
            positiveRankOrMax(left.impact().criticalPathRank()),
            positiveRankOrMax(right.impact().criticalPathRank())
        );
    }

    private static int positiveRankOrMax(int value) {
        return value > 0 ? value : Integer.MAX_VALUE;
    }
}
