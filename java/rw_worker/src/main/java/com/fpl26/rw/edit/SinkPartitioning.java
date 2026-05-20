package com.fpl26.rw.edit;

import com.fpl26.rw.edit.PlacementSearch.SiteCentroid;
import com.fpl26.rw.edit.PlacementSearch.SitePoint;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.SinkSiteEvidence;
import com.xilinx.rapidwright.design.Cell;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static com.fpl26.rw.edit.PlacementSearch.centroidPoint;

public final class SinkPartitioning {
    private SinkPartitioning() {
    }

    public static final class SinkPartitionPlan {
        public final List<String> originalSinkPins;
        public final List<String> originalGroupPins;
        public final List<String> replicaGroupPins;
        public final List<List<String>> replicaGroupPinSets;
        public final Map<String, SinkSiteEvidence> sinkSiteEvidence;
        public final List<Map<String, Object>> atomicSinkGroups;
        public final String criticalSinkPin;
        public final String clusterPolicy;
        private final boolean criticalSinkOrientationSwapped;

        private SinkPartitionPlan(
            List<String> originalSinkPins,
            List<String> originalGroupPins,
            List<List<String>> replicaGroupPinSets,
            Map<String, SinkSiteEvidence> sinkSiteEvidence,
            List<Map<String, Object>> atomicSinkGroups,
            String criticalSinkPin,
            String clusterPolicy
        ) {
            this(
                originalSinkPins,
                originalGroupPins,
                replicaGroupPinSets,
                sinkSiteEvidence,
                atomicSinkGroups,
                criticalSinkPin,
                clusterPolicy,
                false
            );
        }

        private SinkPartitionPlan(
            List<String> originalSinkPins,
            List<String> originalGroupPins,
            List<List<String>> replicaGroupPinSets,
            Map<String, SinkSiteEvidence> sinkSiteEvidence,
            List<Map<String, Object>> atomicSinkGroups,
            String criticalSinkPin,
            String clusterPolicy,
            boolean criticalSinkOrientationSwapped
        ) {
            this.originalSinkPins = originalSinkPins;
            this.originalGroupPins = originalGroupPins;
            this.replicaGroupPinSets = copyReplicaGroupPinSets(replicaGroupPinSets);
            this.replicaGroupPins = flattenReplicaGroupPinSets(this.replicaGroupPinSets);
            this.sinkSiteEvidence = new LinkedHashMap<>(sinkSiteEvidence);
            this.atomicSinkGroups = copyMapList(atomicSinkGroups);
            this.criticalSinkPin = criticalSinkPin;
            this.clusterPolicy = clusterPolicy;
            this.criticalSinkOrientationSwapped = criticalSinkOrientationSwapped;
        }

        public static SinkPartitionPlan timingRegionBalanced(
            RecoveredSinkSet recovered,
            String requestedCriticalSinkPin,
            String clusterPolicy
        ) {
            List<String> all = uniqueStrings(recovered.logicalPins);
            String selected = all.contains(requestedCriticalSinkPin)
                ? requestedCriticalSinkPin
                : all.get(all.size() - 1);
            SinkSiteEvidence selectedEvidence = recovered.sinkSiteEvidence.get(selected);
            String selectedRegion = selectedEvidence == null ? "" : selectedEvidence.clockRegion;
            List<String> original = new ArrayList<>();
            List<String> replica = new ArrayList<>();
            for (String pin : all) {
                SinkSiteEvidence evidence = recovered.sinkSiteEvidence.get(pin);
                boolean sameRegion = selectedRegion != null
                    && !selectedRegion.isEmpty()
                    && evidence != null
                    && selectedRegion.equals(evidence.clockRegion);
                if (pin.equals(selected) || sameRegion) {
                    replica.add(pin);
                } else {
                    original.add(pin);
                }
            }
            if (original.isEmpty() && !replica.isEmpty()) {
                int fallbackIndex = 0;
                for (int index = 0; index < replica.size(); index++) {
                    if (!replica.get(index).equals(selected)) {
                        fallbackIndex = index;
                        break;
                    }
                }
                original.add(replica.remove(fallbackIndex));
            }
            if (replica.isEmpty() && !original.isEmpty()) {
                replica.add(selected);
                original.remove(selected);
            }
            return new SinkPartitionPlan(
                all,
                original,
                List.of(replica),
                recovered.sinkSiteEvidence,
                recovered.atomicSinkGroups,
                selected,
                clusterPolicy
            );
        }

        public static List<SinkPartitionPlan> candidatePartitions(
            RecoveredSinkSet recovered,
            String requestedCriticalSinkPin,
            String clusterPolicy,
            int maxReplicaCount,
            int maxPartitions
        ) {
            return candidatePartitions(
                recovered,
                requestedCriticalSinkPin,
                clusterPolicy,
                maxReplicaCount,
                maxPartitions,
                null
            );
        }

        public static List<SinkPartitionPlan> candidatePartitions(
            RecoveredSinkSet recovered,
            String requestedCriticalSinkPin,
            String clusterPolicy,
            int maxReplicaCount,
            int maxPartitions,
            Cell sourceCell
        ) {
            if (maxPartitions <= 0) {
                return List.of();
            }
            int replicaLimit = Math.max(1, maxReplicaCount);
            List<SinkPartitionPlan> candidates = new ArrayList<>();
            addUniquePartition(
                candidates,
                timingRegionBalanced(recovered, requestedCriticalSinkPin, clusterPolicy),
                maxPartitions
            );
            for (SinkPartitionPlan regionPartition : clockRegionReplicaPartitions(
                recovered,
                requestedCriticalSinkPin,
                clusterPolicy,
                replicaLimit,
                sourceCell
            )) {
                addUniquePartition(candidates, regionPartition, maxPartitions);
                if (candidates.size() >= maxPartitions) {
                    return candidates;
                }
            }
            List<String> all = uniqueStrings(recovered.logicalPins);
            if (all.size() < 2 || candidates.size() >= maxPartitions) {
                return candidates;
            }
            String selected = all.contains(requestedCriticalSinkPin)
                ? requestedCriticalSinkPin
                : all.get(all.size() - 1);
            SinkSiteEvidence selectedEvidence = recovered.sinkSiteEvidence.get(selected);
            List<String> byDistance = new ArrayList<>();
            for (String pin : all) {
                if (!pin.equals(selected)) {
                    byDistance.add(pin);
                }
            }
            byDistance.sort((left, right) -> {
                double leftDistance = sinkDistanceFrom(selectedEvidence, recovered.sinkSiteEvidence.get(left));
                double rightDistance = sinkDistanceFrom(selectedEvidence, recovered.sinkSiteEvidence.get(right));
                int distanceCompare = Double.compare(leftDistance, rightDistance);
                return distanceCompare != 0 ? distanceCompare : left.compareTo(right);
            });
            int maxNearestReplicaSize = Math.min(
                all.size() - 1,
                Math.max(1, recovered.logicalPins.size() / Math.max(1, replicaLimit))
            );
            for (int desiredSize = 1; desiredSize <= maxNearestReplicaSize; desiredSize++) {
                if (candidates.size() >= maxPartitions) {
                    break;
                }
                int replicaSize = desiredSize;
                if (replicaSize < 1) {
                    continue;
                }
                List<String> replica = new ArrayList<>();
                replica.add(selected);
                for (String pin : byDistance) {
                    if (replica.size() >= replicaSize) {
                        break;
                    }
                    replica.add(pin);
                }
                List<String> original = new ArrayList<>();
                for (String pin : all) {
                    if (!replica.contains(pin)) {
                        original.add(pin);
                    }
                }
                if (original.isEmpty() || replica.isEmpty()) {
                    continue;
                }
                addUniquePartition(
                    candidates,
                    new SinkPartitionPlan(
                        all,
                        original,
                        List.of(replica),
                        recovered.sinkSiteEvidence,
                        recovered.atomicSinkGroups,
                        selected,
                        clusterPolicy
                    ),
                    maxPartitions
                );
            }
            return candidates;
        }

        public static List<SinkPartitionPlan> ffCandidatePartitions(
            RecoveredSinkSet recovered,
            String requestedCriticalSinkPin,
            String clusterPolicy,
            int maxReplicaCount,
            int maxPartitions
        ) {
            return candidatePartitions(
                recovered,
                requestedCriticalSinkPin,
                clusterPolicy,
                maxReplicaCount,
                maxPartitions,
                null
            );
        }

        public static List<SinkPartitionPlan> ffCandidatePartitions(
            RecoveredSinkSet recovered,
            String requestedCriticalSinkPin,
            String clusterPolicy,
            int maxReplicaCount,
            int maxPartitions,
            Cell sourceCell
        ) {
            return candidatePartitions(
                recovered,
                requestedCriticalSinkPin,
                clusterPolicy,
                maxReplicaCount,
                maxPartitions,
                sourceCell
            );
        }

        private static List<SinkPartitionPlan> clockRegionReplicaPartitions(
            RecoveredSinkSet recovered,
            String requestedCriticalSinkPin,
            String clusterPolicy,
            int maxReplicaCount,
            Cell sourceCell
        ) {
            List<String> all = uniqueStrings(recovered.logicalPins);
            if (all.size() < 2 || maxReplicaCount <= 0) {
                return List.of();
            }
            Map<String, List<String>> pinsByRegion = new LinkedHashMap<>();
            for (String pin : all) {
                SinkSiteEvidence evidence = recovered.sinkSiteEvidence.get(pin);
                String key = sinkClusterKey(evidence);
                pinsByRegion.computeIfAbsent(key, ignored -> new ArrayList<>()).add(pin);
            }
            if (pinsByRegion.size() < 2) {
                return List.of();
            }
            SitePoint sourcePoint = SitePoint.fromCell(sourceCell);
            String originalKey = closestClusterKeyToSource(pinsByRegion, recovered, sourcePoint);
            String selected = all.contains(requestedCriticalSinkPin)
                ? requestedCriticalSinkPin
                : all.get(all.size() - 1);
            List<Map.Entry<String, List<String>>> replicaEntries = new ArrayList<>();
            for (Map.Entry<String, List<String>> entry : pinsByRegion.entrySet()) {
                if (!entry.getKey().equals(originalKey)) {
                    replicaEntries.add(entry);
                }
            }
            replicaEntries.sort((left, right) -> {
                boolean leftCritical = left.getValue().contains(selected);
                boolean rightCritical = right.getValue().contains(selected);
                if (leftCritical != rightCritical) {
                    return leftCritical ? -1 : 1;
                }
                double leftDistance = clusterDistanceFromSource(left.getValue(), recovered, sourcePoint);
                double rightDistance = clusterDistanceFromSource(right.getValue(), recovered, sourcePoint);
                int distanceCompare = Double.compare(rightDistance, leftDistance);
                if (distanceCompare != 0) {
                    return distanceCompare;
                }
                int sizeCompare = Integer.compare(right.getValue().size(), left.getValue().size());
                return sizeCompare != 0 ? sizeCompare : left.getKey().compareTo(right.getKey());
            });
            List<SinkPartitionPlan> partitions = new ArrayList<>();
            int replicaLimit = Math.min(maxReplicaCount, replicaEntries.size());
            for (int replicaCount = 1; replicaCount <= replicaLimit; replicaCount++) {
                List<List<String>> replicaGroups = new ArrayList<>();
                Set<String> moved = new LinkedHashSet<>();
                for (int index = 0; index < replicaCount; index++) {
                    List<String> group = uniqueStrings(replicaEntries.get(index).getValue());
                    replicaGroups.add(group);
                    moved.addAll(group);
                }
                List<String> original = new ArrayList<>();
                for (String pin : all) {
                    if (!moved.contains(pin)) {
                        original.add(pin);
                    }
                }
                if (original.isEmpty() || replicaGroups.isEmpty()) {
                    continue;
                }
                partitions.add(new SinkPartitionPlan(
                    all,
                    original,
                    replicaGroups,
                    recovered.sinkSiteEvidence,
                    recovered.atomicSinkGroups,
                    selected,
                    clusterPolicy
                ));
            }
            return partitions;
        }

        private static String sinkClusterKey(SinkSiteEvidence evidence) {
            if (evidence == null) {
                return "unknown";
            }
            if (evidence.clockRegion != null && !evidence.clockRegion.isEmpty()) {
                return "clock_region:" + evidence.clockRegion;
            }
            if (evidence.siteName != null && !evidence.siteName.isEmpty()) {
                return "site:" + evidence.siteName;
            }
            return "unknown";
        }

        private static String closestClusterKeyToSource(
            Map<String, List<String>> pinsByRegion,
            RecoveredSinkSet recovered,
            SitePoint sourcePoint
        ) {
            String bestKey = "";
            double bestDistance = Double.POSITIVE_INFINITY;
            int bestSize = -1;
            for (Map.Entry<String, List<String>> entry : pinsByRegion.entrySet()) {
                double distance = clusterDistanceFromSource(entry.getValue(), recovered, sourcePoint);
                int size = entry.getValue().size();
                if (distance < bestDistance
                    || (distance == bestDistance && size > bestSize)
                    || bestKey.isEmpty()) {
                    bestKey = entry.getKey();
                    bestDistance = distance;
                    bestSize = size;
                }
            }
            return bestKey;
        }

        private static double clusterDistanceFromSource(
            List<String> pins,
            RecoveredSinkSet recovered,
            SitePoint sourcePoint
        ) {
            if (!sourcePoint.hasValue()) {
                return 0.0;
            }
            SiteCentroid centroid = centroidPoint(pins, recovered.sinkSiteEvidence);
            return centroid.hasValue()
                ? sourcePoint.distanceTo(centroid.x, centroid.y)
                : 0.0;
        }

        private static double sinkDistanceFrom(
            SinkSiteEvidence selected,
            SinkSiteEvidence candidate
        ) {
            if (selected == null || candidate == null
                || !selected.hasCoordinates() || !candidate.hasCoordinates()) {
                return Double.POSITIVE_INFINITY;
            }
            return Math.abs(selected.siteX - candidate.siteX)
                + Math.abs(selected.siteY - candidate.siteY);
        }

        private static void addUniquePartition(
            List<SinkPartitionPlan> candidates,
            SinkPartitionPlan candidate,
            int maxPartitions
        ) {
            if (candidate == null || candidates.size() >= maxPartitions) {
                return;
            }
            if (candidate.atomicPartitionError() != null) {
                return;
            }
            String candidateKey = candidate.partitionKey();
            for (SinkPartitionPlan existing : candidates) {
                if (existing.partitionKey().equals(candidateKey)) {
                    return;
                }
            }
            candidates.add(candidate);
        }

        public String partitionKey() {
            List<String> groups = new ArrayList<>();
            groups.add("original=" + String.join("|", originalGroupPins));
            for (int index = 0; index < replicaGroupPinSets.size(); index++) {
                groups.add("replica_" + index + "=" + String.join("|", replicaGroupPinSets.get(index)));
            }
            return String.join(";", groups);
        }

        public List<Map<String, Object>> sinkClusters() {
            List<Map<String, Object>> clusters = new ArrayList<>();
            clusters.add(sinkCluster("original", originalGroupPins));
            for (int index = 0; index < replicaGroupPinSets.size(); index++) {
                clusters.add(sinkCluster("replica_" + index, replicaGroupPinSets.get(index)));
            }
            return clusters;
        }

        public Map<String, List<String>> sinkPartitionMap() {
            Map<String, List<String>> partition = new LinkedHashMap<>();
            partition.put("original", originalGroupPins);
            for (int index = 0; index < replicaGroupPinSets.size(); index++) {
                partition.put("replica_" + index, replicaGroupPinSets.get(index));
            }
            return partition;
        }

        public SinkPartitionPlan singleReplicaView(int replicaIndex) {
            List<String> group = replicaIndex >= 0 && replicaIndex < replicaGroupPinSets.size()
                ? replicaGroupPinSets.get(replicaIndex)
                : List.of();
            List<String> original = new ArrayList<>();
            for (String pin : originalSinkPins) {
                if (!group.contains(pin)) {
                    original.add(pin);
                }
            }
            return new SinkPartitionPlan(
                originalSinkPins,
                original,
                List.of(group),
                sinkSiteEvidence,
                atomicSinkGroups,
                criticalSinkPin,
                clusterPolicy
            );
        }

        /*
         * FF load-relief partitions are generated as structural splits first.
         * For a large-fanout FF, the scoring gate is intentionally strict: the
         * timing-critical sink should be on the moved replica side unless a
         * separate load-only proof exists. When a single-replica split has the
         * critical group on the original side, the mirror split is the same
         * structural partition with the useful orientation. Keep this operation
         * here so atomic sink grouping and partition identity stay centralized.
         */
        public SinkPartitionPlan orientCriticalSinkToSingleReplica() {
            if (
                criticalSinkPin == null
                    || criticalSinkPin.isEmpty()
                    || criticalSinkMovedToReplica()
                    || !originalGroupPins.contains(criticalSinkPin)
                    || replicaGroupPinSets.size() != 1
                    || replicaGroupPinSets.get(0).isEmpty()
            ) {
                return this;
            }
            SinkPartitionPlan oriented = new SinkPartitionPlan(
                originalSinkPins,
                replicaGroupPinSets.get(0),
                List.of(originalGroupPins),
                sinkSiteEvidence,
                atomicSinkGroups,
                criticalSinkPin,
                clusterPolicy,
                true
            );
            return oriented.atomicPartitionError() == null ? oriented : this;
        }

        public boolean criticalSinkOrientationSwapped() {
            return criticalSinkOrientationSwapped;
        }

        public int maxReplicaGroupSize() {
            int max = 0;
            for (List<String> group : replicaGroupPinSets) {
                max = Math.max(max, group.size());
            }
            return max;
        }

        public boolean criticalSinkMovedToReplica() {
            return criticalSinkReplicaIndex() >= 0;
        }

        public int criticalSinkReplicaIndex() {
            for (int index = 0; index < replicaGroupPinSets.size(); index++) {
                if (replicaGroupPinSets.get(index).contains(criticalSinkPin)) {
                    return index;
                }
            }
            return -1;
        }

        public int criticalSinkReplicaGroupSize() {
            int index = criticalSinkReplicaIndex();
            return index >= 0 && index < replicaGroupPinSets.size()
                ? replicaGroupPinSets.get(index).size()
                : 0;
        }

        public String atomicPartitionError() {
            if (atomicSinkGroups.isEmpty()) {
                return null;
            }
            Map<String, String> destinationByPin = new LinkedHashMap<>();
            for (String pin : originalGroupPins) {
                destinationByPin.put(pin, "original");
            }
            for (int index = 0; index < replicaGroupPinSets.size(); index++) {
                for (String pin : replicaGroupPinSets.get(index)) {
                    destinationByPin.put(pin, "replica_" + index);
                }
            }
            for (Map<String, Object> atomicGroup : atomicSinkGroups) {
                List<String> pins = logicalPinsFromAtomicGroup(atomicGroup);
                if (pins.size() < 2) {
                    continue;
                }
                Set<String> destinations = new LinkedHashSet<>();
                for (String pin : pins) {
                    String destination = destinationByPin.get(pin);
                    if (destination != null) {
                        destinations.add(destination);
                    }
                }
                if (destinations.size() > 1) {
                    return "pre_apply_shared_site_wire_partition_split: atomic sink group "
                        + atomicGroup.getOrDefault("atomic_group_id", "")
                        + " spans destinations "
                        + destinations;
                }
            }
            return null;
        }

        private static List<List<String>> copyReplicaGroupPinSets(
            List<List<String>> groups
        ) {
            List<List<String>> copy = new ArrayList<>();
            if (groups == null) {
                return copy;
            }
            for (List<String> group : groups) {
                List<String> unique = uniqueStrings(group);
                if (!unique.isEmpty()) {
                    copy.add(unique);
                }
            }
            return copy;
        }

        private static List<String> flattenReplicaGroupPinSets(
            List<List<String>> groups
        ) {
            List<String> pins = new ArrayList<>();
            for (List<String> group : groups) {
                pins.addAll(group);
            }
            return uniqueStrings(pins);
        }

        private static List<Map<String, Object>> copyMapList(
            List<Map<String, Object>> maps
        ) {
            List<Map<String, Object>> copy = new ArrayList<>();
            if (maps == null) {
                return copy;
            }
            for (Map<String, Object> map : maps) {
                copy.add(new LinkedHashMap<>(map));
            }
            return copy;
        }

        private static List<String> logicalPinsFromAtomicGroup(Map<String, Object> group) {
            Object pins = group.get("logical_pins");
            if (!(pins instanceof List<?> pinList)) {
                return List.of();
            }
            List<String> logicalPins = new ArrayList<>();
            for (Object pin : pinList) {
                if (pin instanceof String logicalPin) {
                    logicalPins.add(logicalPin);
                }
            }
            return uniqueStrings(logicalPins);
        }

        private Map<String, Object> sinkCluster(String groupId, List<String> pins) {
            Map<String, Object> cluster = new LinkedHashMap<>();
            cluster.put("cluster_id", groupId);
            cluster.put("sink_pins", pins);
            cluster.put("centroid", centroid(pins));
            cluster.put("region", regionSummary(pins));
            cluster.put("reason_tags", reasonTags(groupId, pins));
            return cluster;
        }

        private Map<String, Object> centroid(List<String> pins) {
            int count = 0;
            double xSum = 0.0;
            double ySum = 0.0;
            for (String pin : pins) {
                SinkSiteEvidence evidence = sinkSiteEvidence.get(pin);
                if (evidence == null || !evidence.hasCoordinates()) {
                    continue;
                }
                xSum += evidence.siteX;
                ySum += evidence.siteY;
                count++;
            }
            if (count == 0) {
                return Map.of();
            }
            Map<String, Object> centroid = new LinkedHashMap<>();
            centroid.put("tile_x", xSum / count);
            centroid.put("tile_y", ySum / count);
            return centroid;
        }

        private Map<String, Object> regionSummary(List<String> pins) {
            Set<String> regions = new LinkedHashSet<>();
            Set<String> sites = new LinkedHashSet<>();
            for (String pin : pins) {
                SinkSiteEvidence evidence = sinkSiteEvidence.get(pin);
                if (evidence == null) {
                    continue;
                }
                if (evidence.clockRegion != null && !evidence.clockRegion.isEmpty()) {
                    regions.add(evidence.clockRegion);
                }
                if (evidence.siteName != null && !evidence.siteName.isEmpty()) {
                    sites.add(evidence.siteName);
                }
            }
            if (regions.isEmpty() && sites.isEmpty()) {
                return Map.of();
            }
            Map<String, Object> region = new LinkedHashMap<>();
            region.put(
                "clock_region",
                regions.size() == 1 ? regions.iterator().next() : "mixed:" + String.join(",", regions)
            );
            region.put("slr", null);
            return region;
        }

        private List<String> reasonTags(String groupId, List<String> pins) {
            List<String> tags = new ArrayList<>();
            tags.add("timing_sink_partition");
            tags.add(clusterPolicy);
            if (!sinkSiteEvidence.isEmpty()) {
                tags.add("region_aware_sink_partition");
            }
            if (pins.contains(criticalSinkPin)) {
                tags.add("critical_timing_sink");
            }
            tags.add(groupId.equals("original") ? "original_driver_group" : "replica_driver_group");
            return uniqueStrings(tags);
        }
    }

    private static List<String> uniqueStrings(List<String> values) {
        List<String> unique = new ArrayList<>();
        Set<String> seen = new LinkedHashSet<>();
        for (String value : values) {
            if (value == null || value.isEmpty() || seen.contains(value)) {
                continue;
            }
            seen.add(value);
            unique.add(value);
        }
        return unique;
    }
}
