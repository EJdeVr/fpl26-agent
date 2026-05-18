package com.fpl26.rw.edit;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.List;

public final class StructuralRanker {
    public static final String POLICY = "structural_rank_v1";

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
            left.impact().destinationFanoutGrowth(),
            right.impact().destinationFanoutGrowth()
        );
        if (comparison != 0) {
            return comparison;
        }
        return compareAsc(
            left.impact().destinationSpanGrowth(),
            right.impact().destinationSpanGrowth()
        );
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
        int comparison = compareCommonRelief(left, right);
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
}
