package com.fpl26.rw.edit;

import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.PlacementTargetEvidence;
import com.fpl26.rw.edit.ReplicationModels.SinkSiteEvidence;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.BEL;
import com.xilinx.rapidwright.device.BELPin;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.SiteTypeEnum;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import static com.fpl26.rw.edit.BoundaryEvidence.pinLooksLikeOutputDriver;
import static com.fpl26.rw.edit.PostMutationEvidence.connectedNetNameStrict;

public final class PlacementSearch {
    private static final int MAX_PLACEMENT_BUCKET_SAMPLES = 24;
    private static final ThreadLocal<PlacementBucketCollector> PLACEMENT_BUCKET_COLLECTOR =
        new ThreadLocal<>();
    private static final ThreadLocal<PlacementTargetIndexCache> PLACEMENT_INDEX_CACHE =
        new ThreadLocal<>();
    private static final ThreadLocal<ShortConeIndexedPlacementStats> SHORT_CONE_INDEXED_PLACEMENT_STATS =
        new ThreadLocal<>();

    private PlacementSearch() {
    }

    public static PlacementBucketCollector beginPlacementBucketCollection() {
        PlacementBucketCollector collector = new PlacementBucketCollector(
            PLACEMENT_BUCKET_COLLECTOR.get()
        );
        PLACEMENT_BUCKET_COLLECTOR.set(collector);
        return collector;
    }

    public static void endPlacementBucketCollection(PlacementBucketCollector collector) {
        if (collector == null) {
            PLACEMENT_BUCKET_COLLECTOR.remove();
            return;
        }
        if (PLACEMENT_BUCKET_COLLECTOR.get() == collector) {
            if (collector.previous == null) {
                PLACEMENT_BUCKET_COLLECTOR.remove();
            } else {
                PLACEMENT_BUCKET_COLLECTOR.set(collector.previous);
            }
        }
    }

    public static Map<String, Object> currentPlacementBucketSummary() {
        PlacementBucketCollector collector = PLACEMENT_BUCKET_COLLECTOR.get();
        return collector == null ? emptyPlacementBucketSummary() : collector.summary();
    }

    private static int currentPlacementTargetsRejectedCount() {
        PlacementBucketCollector collector = PLACEMENT_BUCKET_COLLECTOR.get();
        return collector == null ? 0 : collector.targetsRejectedCount();
    }

    public static PlacementTargetIndexCache beginPlacementTargetIndexCache() {
        PlacementTargetIndexCache cache = new PlacementTargetIndexCache(
            PLACEMENT_INDEX_CACHE.get()
        );
        PLACEMENT_INDEX_CACHE.set(cache);
        return cache;
    }

    public static void endPlacementTargetIndexCache(PlacementTargetIndexCache cache) {
        if (cache == null) {
            PLACEMENT_INDEX_CACHE.remove();
            return;
        }
        if (PLACEMENT_INDEX_CACHE.get() == cache) {
            if (cache.previous == null) {
                PLACEMENT_INDEX_CACHE.remove();
            } else {
                PLACEMENT_INDEX_CACHE.set(cache.previous);
            }
        }
    }

    public static Map<String, Object> currentPlacementTargetIndexCacheSummary() {
        PlacementTargetIndexCache cache = PLACEMENT_INDEX_CACHE.get();
        return cache == null ? emptyPlacementTargetIndexCacheSummary() : cache.summary();
    }

    public static ShortConeIndexedPlacementStats beginShortConeIndexedPlacementStats() {
        ShortConeIndexedPlacementStats stats = new ShortConeIndexedPlacementStats(
            SHORT_CONE_INDEXED_PLACEMENT_STATS.get()
        );
        SHORT_CONE_INDEXED_PLACEMENT_STATS.set(stats);
        return stats;
    }

    public static void endShortConeIndexedPlacementStats(ShortConeIndexedPlacementStats stats) {
        if (stats == null) {
            SHORT_CONE_INDEXED_PLACEMENT_STATS.remove();
            return;
        }
        if (SHORT_CONE_INDEXED_PLACEMENT_STATS.get() == stats) {
            if (stats.previous == null) {
                SHORT_CONE_INDEXED_PLACEMENT_STATS.remove();
            } else {
                SHORT_CONE_INDEXED_PLACEMENT_STATS.set(stats.previous);
            }
        }
    }

    public static Map<String, Object> currentShortConeIndexedPlacementSummary() {
        ShortConeIndexedPlacementStats stats = SHORT_CONE_INDEXED_PLACEMENT_STATS.get();
        return stats == null ? emptyShortConeIndexedPlacementSummary() : stats.summary();
    }

    public static PlacementTarget findEmptyFlipFlopPlacementTargetNearSinkCluster(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        List<String> sinkPins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence
    ) {
        List<PlacementTarget> targets = findFlipFlopPlacementTargetsNearSinkCluster(
            design,
            sourceCell,
            searchRadius,
            onlyUseEmptySites,
            sinkPins,
            sinkSiteEvidence,
            1
        );
        return targets.isEmpty() ? null : targets.get(0);
    }

    public static List<PlacementTarget> findFlipFlopPlacementTargetsNearSinkCluster(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        List<String> sinkPins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        int maxTargets
    ) {
        return findFlipFlopPlacementTargetsNearSinkCluster(
            design,
            sourceCell,
            searchRadius,
            onlyUseEmptySites,
            sinkPins,
            sinkSiteEvidence,
            "replica_0",
            maxTargets
        );
    }

    public static List<PlacementTarget> findFlipFlopPlacementTargetsNearSinkCluster(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        List<String> sinkPins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        String replicaId,
        int maxTargets
    ) {
        return findFlipFlopPlacementTargetsNearSinkCluster(
            design,
            sourceCell,
            searchRadius,
            onlyUseEmptySites,
            sinkPins,
            sinkSiteEvidence,
            replicaId,
            maxTargets,
            FfPlacementTargetIndex.forSource(design, sourceCell, onlyUseEmptySites)
        );
    }

    public static List<PlacementTarget> findFlipFlopPlacementTargetsNearSinkCluster(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        List<String> sinkPins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        String replicaId,
        int maxTargets,
        FfPlacementTargetIndex placementIndex
    ) {
        if (maxTargets <= 0) {
            return List.of();
        }
        List<PlacementTarget> targets = new ArrayList<>();
        String targetRegion = dominantClockRegion(sinkPins, sinkSiteEvidence);
        SiteCentroid centroid = centroidPoint(sinkPins, sinkSiteEvidence);
        List<PlacementTarget> regionTargets = placementIndex == null
            ? findCompatiblePlacementTargetsByRegion(
                design,
                sourceCell,
                targetRegion,
                centroid,
                onlyUseEmptySites,
                replicaId,
                maxTargets
            )
            : placementIndex.nearestTargets(
                targetRegion,
                centroid,
                replicaId,
                sourceSiteName(sourceCell),
                maxTargets
            );
        for (PlacementTarget target : regionTargets) {
            addUniquePlacementTarget(
                targets,
                withBelLocalPlacementQuality(design, sourceCell, target, onlyUseEmptySites),
                maxTargets
            );
        }
        if (targets.size() < maxTargets) {
            PlacementTarget fallback = findEmptyCompatiblePlacementTarget(
                design,
                sourceCell,
                searchRadius,
                onlyUseEmptySites,
                replicaId,
                Set.of()
            );
            addUniquePlacementTarget(targets, fallback, maxTargets);
        }
        return targets;
    }

    public static List<List<PlacementTarget>> findFlipFlopPlacementTargetAlternatives(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        List<List<String>> replicaGroupPinSets,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        FfPlacementTargetIndex placementIndex,
        int maxAlternatives
    ) {
        int replicaCount = replicaGroupPinSets.size();
        if (replicaCount <= 0) {
            return List.of();
        }
        List<List<PlacementTarget>> targetsByReplica = new ArrayList<>();
        for (int index = 0; index < replicaCount; index++) {
            List<PlacementTarget> targets = findFlipFlopPlacementTargetsNearSinkCluster(
                design,
                sourceCell,
                searchRadius,
                onlyUseEmptySites,
                replicaGroupPinSets.get(index),
                sinkSiteEvidence,
                "replica_" + index,
                maxAlternatives,
                placementIndex
            );
            if (targets.isEmpty()) {
                return List.of();
            }
            targetsByReplica.add(targets);
        }
        List<List<PlacementTarget>> alternatives = new ArrayList<>();
        for (int option = 0; option < maxAlternatives; option++) {
            List<PlacementTarget> selected = new ArrayList<>();
            Set<String> usedPlacements = new LinkedHashSet<>();
            boolean complete = true;
            for (List<PlacementTarget> replicaTargets : targetsByReplica) {
                PlacementTarget chosen = chooseUnusedPlacementTarget(
                    replicaTargets,
                    usedPlacements,
                    option
                );
                if (chosen == null) {
                    complete = false;
                    break;
                }
                selected.add(chosen);
                usedPlacements.add(chosen.placementKey());
            }
            if (complete && selected.size() == replicaCount) {
                alternatives.add(selected);
            }
        }
        return alternatives;
    }

    public static PlacementTarget findCompatiblePlacementTargetByRegion(
        Design design,
        Cell sourceCell,
        String targetRegion,
        SiteCentroid centroid,
        boolean onlyUseEmptySites,
        String replicaId
    ) {
        List<PlacementTarget> targets = findCompatiblePlacementTargetsByRegion(
            design,
            sourceCell,
            targetRegion,
            centroid,
            onlyUseEmptySites,
            replicaId,
            1
        );
        return targets.isEmpty() ? null : targets.get(0);
    }

    public static List<PlacementTarget> findCompatiblePlacementTargetsByRegion(
        Design design,
        Cell sourceCell,
        String targetRegion,
        SiteCentroid centroid,
        boolean onlyUseEmptySites,
        String replicaId,
        int maxTargets
    ) {
        if (targetRegion == null || targetRegion.isEmpty()) {
            return List.of();
        }
        return findCompatiblePlacementTargetsNearCentroid(
            design,
            sourceCell,
            targetRegion,
            centroid,
            onlyUseEmptySites,
            replicaId,
            maxTargets
        );
    }

    public static List<PlacementTarget> findCompatiblePlacementTargetsNearCentroid(
        Design design,
        Cell sourceCell,
        String targetRegion,
        SiteCentroid centroid,
        boolean onlyUseEmptySites,
        String replicaId,
        int maxTargets
    ) {
        if (maxTargets <= 0) {
            return List.of();
        }
        List<PlacementTargetDistance> scoredTargets = new ArrayList<>();
        Map<SiteTypeEnum, Set<String>> placements = compatiblePlacementsForPhysicalFamily(
            design,
            sourceCell
        );
        for (Site candidateSite : design.getDevice().getAllSites()) {
            if (candidateSite == null || candidateSite.equals(sourceCell.getSite())) {
                continue;
            }
            Set<String> belNames = placements.get(candidateSite.getSiteTypeEnum());
            if (belNames == null || belNames.isEmpty()) {
                continue;
            }
            String candidateRegion = siteClockRegion(candidateSite);
            if (
                targetRegion != null
                    && !targetRegion.isEmpty()
                    && !targetRegion.equals(candidateRegion)
            ) {
                recordClockRegionMismatch(candidateSite, targetRegion, candidateRegion);
                continue;
            }
            for (String belName : belNames) {
                PlacementTarget target = legalPlacementTargetWithEvidenceOrRecordFailure(
                    design,
                    sourceCell,
                    new PlacementTarget(replicaId, candidateSite.getName(), belName),
                    onlyUseEmptySites,
                    true
                );
                if (target == null) {
                    continue;
                }
                double distance = centroid != null && centroid.hasValue()
                    ? centroid.distanceTo(candidateSite.getInstanceX(), candidateSite.getInstanceY())
                    : 0.0;
                scoredTargets.add(new PlacementTargetDistance(target, distance));
            }
        }
        scoredTargets.sort((left, right) -> {
            int distanceCompare = Double.compare(left.distance, right.distance);
            if (distanceCompare != 0) {
                return distanceCompare;
            }
            int qualityCompare = Double.compare(
                belLocalPlacementQualityScore(right.target),
                belLocalPlacementQualityScore(left.target)
            );
            if (qualityCompare != 0) {
                return qualityCompare;
            }
            return left.target.placementKey().compareTo(right.target.placementKey());
        });
        List<PlacementTarget> targets = new ArrayList<>();
        for (PlacementTargetDistance scoredTarget : scoredTargets) {
            addUniquePlacementTarget(targets, scoredTarget.target, maxTargets);
            if (targets.size() >= maxTargets) {
                break;
            }
        }
        return targets;
    }

    public static Map<SiteTypeEnum, Set<String>> compatiblePlacementsForPhysicalFamily(
        Design design,
        Cell sourceCell
    ) {
        Map<SiteTypeEnum, Set<String>> placements =
            sourceCell.getCompatiblePlacements(design.getDevice());
        Site sourceSite = sourceCell.getSite();
        if (!isFabricSliceSite(sourceSite)) {
            return placements;
        }
        Map<SiteTypeEnum, Set<String>> fabricPlacements = new LinkedHashMap<>();
        for (Map.Entry<SiteTypeEnum, Set<String>> entry : placements.entrySet()) {
            if (isFabricSliceSiteType(entry.getKey())) {
                fabricPlacements.put(entry.getKey(), entry.getValue());
            }
        }
        return fabricPlacements.isEmpty() ? placements : fabricPlacements;
    }

    public static boolean isFabricSliceSite(Site site) {
        if (site == null) {
            return false;
        }
        return site.getName().startsWith("SLICE_")
            || isFabricSliceSiteType(site.getSiteTypeEnum());
    }

    public static boolean isFabricSliceSiteType(SiteTypeEnum siteType) {
        if (siteType == null) {
            return false;
        }
        return siteType.name().contains("SLICE");
    }

    public static double meanDistance(
        SitePoint point,
        List<String> pins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence
    ) {
        if (pins.isEmpty()) {
            return 0.0;
        }
        return totalDistance(point, pins, sinkSiteEvidence) / (double) pins.size();
    }

    public static double totalDistance(
        SitePoint point,
        List<String> pins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence
    ) {
        if (!point.hasValue()) {
            return 0.0;
        }
        double total = 0.0;
        int count = 0;
        for (String pin : pins) {
            SinkSiteEvidence evidence = sinkSiteEvidence.get(pin);
            if (evidence == null || !evidence.hasCoordinates()) {
                continue;
            }
            total += point.distanceTo(evidence.siteX, evidence.siteY);
            count++;
        }
        return count == 0 ? 0.0 : total;
    }

    public static String dominantClockRegion(
        List<String> pins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence
    ) {
        Map<String, Integer> counts = new LinkedHashMap<>();
        for (String pin : pins) {
            SinkSiteEvidence evidence = sinkSiteEvidence.get(pin);
            if (evidence == null
                || evidence.clockRegion == null
                || evidence.clockRegion.isEmpty()) {
                continue;
            }
            counts.put(evidence.clockRegion, counts.getOrDefault(evidence.clockRegion, 0) + 1);
        }
        String best = "";
        int bestCount = 0;
        for (Map.Entry<String, Integer> entry : counts.entrySet()) {
            if (entry.getValue() > bestCount) {
                best = entry.getKey();
                bestCount = entry.getValue();
            }
        }
        return best;
    }

    public static SiteCentroid centroidPoint(
        List<String> pins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence
    ) {
        double xSum = 0.0;
        double ySum = 0.0;
        int count = 0;
        for (String pin : pins) {
            SinkSiteEvidence evidence = sinkSiteEvidence.get(pin);
            if (evidence == null || !evidence.hasCoordinates()) {
                continue;
            }
            xSum += evidence.siteX;
            ySum += evidence.siteY;
            count++;
        }
        return count == 0
            ? SiteCentroid.empty()
            : new SiteCentroid(xSum / count, ySum / count);
    }

    public static double sinkBoundingSpan(Collection<SinkSiteEvidence> sinkSiteEvidence) {
        int minX = Integer.MAX_VALUE;
        int minY = Integer.MAX_VALUE;
        int maxX = Integer.MIN_VALUE;
        int maxY = Integer.MIN_VALUE;
        int count = 0;
        for (SinkSiteEvidence evidence : sinkSiteEvidence) {
            if (evidence == null || !evidence.hasCoordinates()) {
                continue;
            }
            minX = Math.min(minX, evidence.siteX);
            minY = Math.min(minY, evidence.siteY);
            maxX = Math.max(maxX, evidence.siteX);
            maxY = Math.max(maxY, evidence.siteY);
            count++;
        }
        if (count < 2) {
            return 1.0;
        }
        return Math.max(1.0, (double) ((maxX - minX) + (maxY - minY)));
    }

    public static String targetClockRegion(Design design, PlacementTarget target) {
        Site site = target == null ? null : target.resolveSite(design);
        return siteClockRegion(site);
    }

    public static String siteClockRegion(Site site) {
        return site == null || site.getClockRegion() == null
            ? ""
            : String.valueOf(site.getClockRegion());
    }

    public static PlacementTarget withBelLocalPlacementQuality(
        Design design,
        Cell sourceCell,
        PlacementTarget target,
        boolean onlyUseEmptySites
    ) {
        if (target == null) {
            return null;
        }
        Map<String, Object> evidence = belLocalPlacementQualityEvidence(
            design,
            sourceCell,
            target,
            onlyUseEmptySites
        );
        return target.withBelLocalPlacementQuality(
            doubleFromMap(evidence, "bel_local_placement_quality_score", 1.0),
            evidence
        );
    }

    private static PlacementTarget legalPlacementTargetWithEvidenceOrRecordFailure(
        Design design,
        Cell sourceCell,
        PlacementTarget target,
        boolean onlyUseEmptySites,
        boolean recordEvidence
    ) {
        return legalPlacementTargetWithEvidenceOrRecordFailure(
            design,
            sourceCell,
            target,
            onlyUseEmptySites,
            recordEvidence,
            recordEvidence
        );
    }

    private static PlacementTarget legalPlacementTargetWithEvidenceOrRecordFailure(
        Design design,
        Cell sourceCell,
        PlacementTarget target,
        boolean onlyUseEmptySites,
        boolean recordRejectedEvidence,
        boolean recordLegalEvidence
    ) {
        PlacementBucketProbe probe = lightweightPlacementBucketProbe(
            design,
            sourceCell,
            target,
            onlyUseEmptySites
        );
        if (!probe.legalBucket()) {
            if (recordRejectedEvidence) {
                recordPlacementTargetBucket(probe);
            }
            return null;
        }
        PlacementTarget enriched =
            withBelLocalPlacementQuality(design, sourceCell, target, onlyUseEmptySites);
        if (!targetHasLegalPlacementBucket(enriched)) {
            if (recordRejectedEvidence) {
                recordPlacementTargetEvidence(enriched);
            }
            return null;
        }
        if (recordLegalEvidence) {
            recordPlacementTargetEvidence(enriched);
        }
        return enriched;
    }

    public static double belLocalPlacementQualityScore(PlacementTarget target) {
        if (target == null || target.belLocalPlacementQualityScore == null) {
            return 1.0;
        }
        return bounded(target.belLocalPlacementQualityScore);
    }

    public static double meanBelLocalPlacementQuality(List<PlacementTarget> targets) {
        if (targets == null || targets.isEmpty()) {
            return 0.0;
        }
        double total = 0.0;
        int count = 0;
        for (PlacementTarget target : targets) {
            if (target == null) {
                continue;
            }
            total += belLocalPlacementQualityScore(target);
            count++;
        }
        return count == 0 ? 0.0 : bounded(total / (double) count);
    }

    public static String placementTargetLegalityRejectionReason(
        Design design,
        Cell sourceCell,
        PlacementTarget target,
        boolean onlyUseEmptySites
    ) {
        return placementTargetLegalityProof(
            design,
            sourceCell,
            target,
            onlyUseEmptySites
        ).rejectionReason;
    }

    public static String placementTargetLegalityRejectionBucket(
        Design design,
        Cell sourceCell,
        PlacementTarget target,
        boolean onlyUseEmptySites
    ) {
        Map<String, Object> evidence = belLocalPlacementQualityEvidence(
            design,
            sourceCell,
            target,
            onlyUseEmptySites
        );
        Object bucket = evidence.get("placement_bucket");
        String bucketText = bucket == null ? "" : String.valueOf(bucket);
        return PlacementTargetEvidence.isLegalBucket(bucketText) ? "" : bucketText;
    }

    private static PlacementLegalityProof placementTargetLegalityProof(
        Design design,
        Cell sourceCell,
        PlacementTarget target,
        boolean onlyUseEmptySites
    ) {
        if (design == null || sourceCell == null || target == null) {
            return placementLegalityProof(
                design,
                sourceCell,
                null,
                null,
                null,
                onlyUseEmptySites,
                false,
                0
            );
        }
        Site site = target.resolveSite(design);
        BEL bel = target.resolveBel(design);
        SiteInst siteInst = site == null ? null : design.getSiteInstFromSite(site);
        boolean freeBel = false;
        int siteCellCount = 0;
        if (site != null && bel != null) {
            if (siteInst == null) {
                freeBel = true;
            } else {
                try {
                    siteCellCount = siteInst.getCells().size();
                } catch (RuntimeException ignored) {
                    siteCellCount = 1;
                }
                Cell occupant = null;
                try {
                    occupant = siteInst.getCell(bel);
                } catch (RuntimeException ignored) {
                    occupant = sourceCell;
                }
                freeBel = occupant == null;
            }
        }
        return placementLegalityProof(
            design,
            sourceCell,
            site,
            bel,
            siteInst,
            onlyUseEmptySites,
            freeBel,
            siteCellCount
        );
    }

    public static List<Map<String, Object>> placementQualityEvidence(
        List<PlacementTarget> targets,
        double boundaryInputRouteCost,
        Double rwTimingOutputEstimatePs
    ) {
        List<Map<String, Object>> result = new ArrayList<>();
        if (targets == null) {
            return result;
        }
        for (PlacementTarget target : targets) {
            if (target == null) {
                continue;
            }
            Map<String, Object> evidence = new LinkedHashMap<>(
                target.belLocalPlacementQualityEvidence == null
                    ? Map.of()
                    : target.belLocalPlacementQualityEvidence
            );
            if (evidence.isEmpty()) {
                evidence.put("site", target.site);
                evidence.put("bel", target.bel);
                evidence.put("bel_local_placement_quality_score",
                    roundedScore(belLocalPlacementQualityScore(target)));
                evidence.put("quality_model", "bel_local_placement_quality_v1");
            }
            evidence.put("boundary_input_route_cost", roundedScore(boundaryInputRouteCost));
            evidence.put("placement_boundary_route_cost", roundedScore(boundaryInputRouteCost));
            evidence.put(
                "boundary_input_route_cost_status",
                boundaryInputRouteCost > 0.0 ? "estimated_from_boundary_evidence" : "not_available"
            );
            evidence.putAll(PlacementTargetEvidence.aggregate(List.of(evidence)));
            result.add(evidence);
        }
        return result;
    }

    public static void putPlacementQualityEvidence(
        Map<String, Object> components,
        List<PlacementTarget> targets,
        double boundaryInputRouteCost,
        Double rwTimingOutputEstimatePs
    ) {
        if (components == null) {
            return;
        }
        double belLocalScore = meanBelLocalPlacementQuality(targets);
        boolean blendedCandidateScorePresent = components.containsKey("placement_quality_score");
        components.put("bel_local_placement_quality_score", roundedScore(belLocalScore));
        components.putIfAbsent("placement_quality_score", roundedScore(belLocalScore));
        components.put("combined_placement_quality_score", components.get("placement_quality_score"));
        components.put(
            "target_placement_quality_score",
            roundedScore(belLocalScore)
        );
        components.put(
            "placement_quality_score_scope",
            blendedCandidateScorePresent
                ? "geometry_bel_blended_candidate"
                : "bel_local_target_mean"
        );
        components.put("placement_quality_score_units", "normalized_0_to_1");
        components.put("placement_quality_model", "bel_local_placement_quality_v1");
        List<Map<String, Object>> targetEvidence =
            placementQualityEvidence(targets, boundaryInputRouteCost, rwTimingOutputEstimatePs);
        components.put(
            "placement_quality_evidence",
            targetEvidence
        );
        Map<String, Object> placementSummary = PlacementTargetEvidence.aggregate(targetEvidence);
        components.put("placement_proof_bucket_summary", placementSummary);
        components.put(
            "placement_failure_bucket_counts",
            placementSummary.getOrDefault("placement_failure_bucket_counts", Map.of())
        );
        components.put(
            "placement_targets_considered",
            placementSummary.getOrDefault("placement_targets_considered", 0)
        );
        components.put(
            "placement_targets_legal",
            placementSummary.getOrDefault("placement_targets_legal", 0)
        );
        components.put(
            "placement_targets_rejected",
            placementSummary.getOrDefault("placement_targets_rejected", 0)
        );
        components.put(
            "placement_empty_site_legal_count",
            placementSummary.getOrDefault("placement_empty_site_legal_count", 0)
        );
        components.put(
            "placement_occupied_site_legal_count",
            placementSummary.getOrDefault("placement_occupied_site_legal_count", 0)
        );
        if (!targetEvidence.isEmpty()) {
            Map<String, Object> first = targetEvidence.get(0);
            Object candidatePlacementQualityScore = components.get("placement_quality_score");
            PlacementTargetEvidence.copyFlatFields(components, first);
            if (candidatePlacementQualityScore != null) {
                components.put("placement_quality_score", candidatePlacementQualityScore);
            }
        }
    }

    public static Map<String, Object> belLocalPlacementQualityEvidence(
        Design design,
        Cell sourceCell,
        PlacementTarget target,
        boolean onlyUseEmptySites
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("quality_model", "bel_local_placement_quality_v1");
        evidence.put("site", target == null ? "" : target.site);
        evidence.put("bel", target == null ? "" : target.bel);
        evidence.put("source_cell", sourceCell == null ? "" : sourceCell.getName());
        evidence.put("source_type", sourceCell == null ? "" : sourceCell.getType());
        evidence.put("only_use_empty_sites", onlyUseEmptySites);
        if (design == null || sourceCell == null || target == null) {
            putPlacementBucketFields(
                evidence,
                "",
                "",
                "",
                false,
                false,
                false,
                false,
                List.of(),
                List.of(),
                false,
                false,
                0.0,
                0.0,
                "not_checked",
                "target_unresolved",
                PlacementTargetEvidence.UNKNOWN_OR_UNCLASSIFIED_FAILURE,
                "placement target, design, or source cell is unresolved"
            );
            evidence.put("occupied_site_status", "unresolved_target");
            evidence.put("free_bel", false);
            evidence.put("free_bel_proof", "target_unresolved");
            evidence.put("target_bel_free", false);
            evidence.put("target_bel_free_proof", "target_unresolved");
            evidence.put("empty_site_preferred", true);
            evidence.put("occupied_site_allowed_by_policy", !onlyUseEmptySites);
            evidence.put("occupied_site_legality_status", "unresolved_target");
            evidence.put("placement_legality_model", "bel_site_wire_control_set_v1");
            evidence.put("placement_legality_status", "rejected");
            evidence.put("placement_legality_rejection_reason", "placement_target_unresolved");
            evidence.put("no_existing_placed_cell_conflict", false);
            evidence.put("required_site_wires_available", false);
            evidence.put("required_site_wire_proof_status", "target_unresolved");
            evidence.put("required_site_wire_evidence", List.of());
            evidence.put("ff_control_set_compatible", false);
            evidence.put("ff_control_set_proof_status", "target_unresolved");
            evidence.put("ff_control_set_evidence", List.of());
            evidence.put("boundary_route_proof_required", true);
            evidence.put("boundary_route_proof_status", "not_evaluated");
            evidence.put("output_site_wire_pin_mapping_cost", 1.0);
            evidence.put("ff_control_set_control_pin_cost", 0.0);
            evidence.put("ff_control_set_control_pin_status", "not_applicable");
            evidence.put("boundary_input_route_cost", 0.0);
            evidence.put("boundary_input_route_cost_status", "not_available");
            evidence.put("bel_local_placement_quality_score", 0.0);
            evidence.put("placement_failure_bucket_counts",
                Map.of(PlacementTargetEvidence.UNKNOWN_OR_UNCLASSIFIED_FAILURE, 1));
            evidence.put("placement_targets_considered", 1);
            evidence.put("placement_targets_legal", 0);
            evidence.put("placement_targets_rejected", 1);
            return evidence;
        }
        Site site = target.resolveSite(design);
        BEL bel = target.resolveBel(design);
        SiteInst siteInst = site == null ? null : design.getSiteInstFromSite(site);
        boolean freeBel = false;
        String freeBelProof = "target_unresolved";
        String occupiedStatus = "unresolved_target";
        int siteCellCount = 0;
        if (site != null && bel != null) {
            if (siteInst == null) {
                freeBel = true;
                freeBelProof = "no_site_inst_for_target_site";
                occupiedStatus = "empty_site";
            } else {
                try {
                    siteCellCount = siteInst.getCells().size();
                } catch (RuntimeException ignored) {
                    siteCellCount = 1;
                }
                Cell occupant = null;
                try {
                    occupant = siteInst.getCell(bel);
                } catch (RuntimeException ignored) {
                    occupant = sourceCell;
                }
                freeBel = occupant == null;
                freeBelProof = freeBel ? "site_inst_getCell_bel_null" : "site_inst_getCell_bel_occupied";
                occupiedStatus = siteCellCount <= 0 ? "site_inst_without_cells" : "occupied_site";
                if (freeBel && siteCellCount > 0) {
                    occupiedStatus = "occupied_site_free_bel";
                }
            }
        }
        PinCost outputCost = outputPinMappingCost(sourceCell, site, bel, siteInst);
        PinCost controlCost = ffControlPinMappingCost(sourceCell, site, bel, siteInst);
        boolean belTypeCompatible = compatibleBelTypeForSource(design, sourceCell, site, bel);
        PlacementLegalityProof legality = placementLegalityProof(
            design,
            sourceCell,
            site,
            bel,
            siteInst,
            onlyUseEmptySites,
            freeBel,
            siteCellCount
        );
        double occupancyCost = freeBel ? (siteCellCount > 0 ? 0.25 : 0.0) : 1.0;
        if (onlyUseEmptySites && siteCellCount > 0) {
            occupancyCost = 1.0;
        }
        double score = bounded(
            1.0
                - (
                    0.48 * outputCost.cost
                        + 0.30 * controlCost.cost
                        + 0.22 * occupancyCost
                )
        );
        List<String> requiredWires = siteWiresFromEvidence(legality.requiredSiteWireEvidence);
        List<String> conflictingWires =
            conflictingSiteWiresFromEvidence(legality.requiredSiteWireEvidence);
        String bucket = placementBucket(
            site != null && bel != null,
            belTypeCompatible,
            freeBel,
            onlyUseEmptySites && siteCellCount > 0,
            legality.requiredSiteWiresAvailable,
            legality.ffControlSetCompatible,
            siteCellCount > 0
        );
        String detail = placementBucketDetail(
            bucket,
            legality.rejectionReason,
            outputCost.status,
            controlCost.status
        );
        putPlacementBucketFields(
            evidence,
            site == null ? "" : site.getName(),
            bel == null ? "" : bel.getName(),
            site == null || site.getSiteTypeEnum() == null
                ? ""
                : site.getSiteTypeEnum().name(),
            siteCellCount > 0,
            !freeBel,
            freeBel,
            belTypeCompatible,
            requiredWires,
            conflictingWires,
            legality.ffControlSetCompatible,
            true,
            0.0,
            score,
            "not_checked_pre_apply",
            "",
            bucket,
            detail
        );
        evidence.put("occupied_site_status", occupiedStatus);
        evidence.put("site_cell_count", siteCellCount);
        evidence.put("free_bel", freeBel);
        evidence.put("free_bel_proof", freeBelProof);
        evidence.put("target_bel_free", freeBel);
        evidence.put("target_bel_free_proof", freeBelProof);
        evidence.put("empty_site_preferred", true);
        evidence.put("occupied_site_allowed_by_policy", !onlyUseEmptySites);
        evidence.put("occupied_site_legality_status", legality.occupiedSiteStatus);
        evidence.put("placement_legality_model", "bel_site_wire_control_set_v1");
        evidence.put("placement_legality_status", legality.legal ? "legal" : "rejected");
        evidence.put("placement_legality_rejection_reason", legality.rejectionReason);
        evidence.put("no_existing_placed_cell_conflict", legality.noExistingPlacedCellConflict);
        evidence.put("required_site_wires_available", legality.requiredSiteWiresAvailable);
        evidence.put("required_site_wire_proof_status", legality.requiredSiteWireStatus);
        evidence.put("required_site_wire_evidence", legality.requiredSiteWireEvidence);
        evidence.put("ff_control_set_compatible", legality.ffControlSetCompatible);
        evidence.put("ff_control_set_proof_status", legality.ffControlSetStatus);
        evidence.put("ff_control_set_evidence", legality.ffControlSetEvidence);
        evidence.put("boundary_route_proof_required", true);
        evidence.put("boundary_route_proof_status", "checked_by_tactic_boundary_planner");
        evidence.put("output_site_wire_pin_mapping_cost", roundedScore(outputCost.cost));
        evidence.put("output_site_wire_pin_mapping_status", outputCost.status);
        evidence.put("output_pin_evidence", outputCost.evidence);
        evidence.put("ff_control_set_control_pin_cost", roundedScore(controlCost.cost));
        evidence.put("ff_control_set_control_pin_status", controlCost.status);
        evidence.put("ff_control_pin_evidence", controlCost.evidence);
        evidence.put("boundary_input_route_cost", 0.0);
        evidence.put("boundary_input_route_cost_status", "not_available");
        evidence.put("bel_local_placement_quality_score", roundedScore(score));
        evidence.put("deterministic_before_placement_key", true);
        evidence.putAll(PlacementTargetEvidence.aggregate(List.of(evidence)));
        return evidence;
    }

    private static void putPlacementBucketFields(
        Map<String, Object> evidence,
        String site,
        String bel,
        String siteType,
        boolean siteOccupied,
        boolean belOccupied,
        boolean belFree,
        boolean belTypeCompatible,
        List<String> requiredSiteWires,
        List<String> conflictingSiteWires,
        boolean ffControlSetCompatible,
        boolean clockRegionCompatible,
        double boundaryRouteCost,
        double qualityScore,
        String rapidwrightLegalityStatus,
        String rapidwrightLegalityDetail,
        String bucket,
        String detail
    ) {
        evidence.put("placement_target_site", safeString(site));
        evidence.put("placement_target_bel", safeString(bel));
        evidence.put("placement_site_type", safeString(siteType));
        evidence.put("placement_site_occupied", siteOccupied);
        evidence.put("placement_bel_occupied", belOccupied);
        evidence.put("placement_bel_free", belFree);
        evidence.put("placement_bel_type_compatible", belTypeCompatible);
        evidence.put(
            "placement_required_site_wires",
            requiredSiteWires == null ? List.of() : uniqueStrings(requiredSiteWires)
        );
        evidence.put(
            "placement_conflicting_site_wires",
            conflictingSiteWires == null ? List.of() : uniqueStrings(conflictingSiteWires)
        );
        evidence.put("placement_ff_control_set_compatible", ffControlSetCompatible);
        evidence.put("placement_clock_region_compatible", clockRegionCompatible);
        evidence.put("placement_boundary_route_cost", roundedScore(boundaryRouteCost));
        evidence.put("placement_quality_score", roundedScore(qualityScore));
        evidence.put("placement_rapidwright_legality_checked", false);
        evidence.put("placement_rapidwright_legality_status", safeString(rapidwrightLegalityStatus));
        evidence.put("placement_rapidwright_legality_detail", safeString(rapidwrightLegalityDetail));
        evidence.put(
            "placement_bucket",
            bucket == null || bucket.isEmpty()
                ? PlacementTargetEvidence.UNKNOWN_OR_UNCLASSIFIED_FAILURE
                : bucket
        );
        evidence.put("placement_rejection_detail", safeString(detail));
    }

    private static String placementBucket(
        boolean resolved,
        boolean belTypeCompatible,
        boolean freeBel,
        boolean rejectedByEmptySitePolicy,
        boolean requiredSiteWiresAvailable,
        boolean ffControlSetCompatible,
        boolean siteOccupied
    ) {
        if (!resolved) {
            return PlacementTargetEvidence.UNKNOWN_OR_UNCLASSIFIED_FAILURE;
        }
        if (!belTypeCompatible) {
            return PlacementTargetEvidence.INCOMPATIBLE_BEL_TYPE;
        }
        if (!freeBel) {
            return PlacementTargetEvidence.OCCUPIED_BEL;
        }
        if (rejectedByEmptySitePolicy) {
            return PlacementTargetEvidence.UNKNOWN_OR_UNCLASSIFIED_FAILURE;
        }
        if (!requiredSiteWiresAvailable) {
            return PlacementTargetEvidence.SITE_WIRE_UNAVAILABLE;
        }
        if (!ffControlSetCompatible) {
            return PlacementTargetEvidence.FF_CONTROL_SET_MISMATCH;
        }
        return siteOccupied
            ? PlacementTargetEvidence.OCCUPIED_SITE_LEGAL_BEL_AVAILABLE
            : PlacementTargetEvidence.EMPTY_SITE_LEGAL;
    }

    private static String placementBucketDetail(
        String bucket,
        String rejectionReason,
        String outputStatus,
        String controlStatus
    ) {
        if (PlacementTargetEvidence.EMPTY_SITE_LEGAL.equals(bucket)
            || PlacementTargetEvidence.OCCUPIED_SITE_LEGAL_BEL_AVAILABLE.equals(bucket)) {
            return "";
        }
        if (rejectionReason != null && !rejectionReason.isEmpty()) {
            return rejectionReason;
        }
        if (outputStatus != null && outputStatus.contains("conflict")) {
            return outputStatus;
        }
        if (controlStatus != null && controlStatus.contains("conflict")) {
            return controlStatus;
        }
        return bucket == null ? "" : bucket;
    }

    private static PlacementBucketProbe lightweightPlacementBucketProbe(
        Design design,
        Cell sourceCell,
        PlacementTarget target,
        boolean onlyUseEmptySites
    ) {
        Site site = design == null || target == null ? null : target.resolveSite(design);
        BEL bel = design == null || target == null ? null : target.resolveBel(design);
        SiteInst siteInst = site == null ? null : design.getSiteInstFromSite(site);
        boolean resolved = design != null && sourceCell != null && site != null && bel != null;
        boolean freeBel = false;
        int siteCellCount = 0;
        if (resolved) {
            if (siteInst == null) {
                freeBel = true;
            } else {
                try {
                    siteCellCount = siteInst.getCells().size();
                } catch (RuntimeException ignored) {
                    siteCellCount = 1;
                }
                Cell occupant = null;
                try {
                    occupant = siteInst.getCell(bel);
                } catch (RuntimeException ignored) {
                    occupant = sourceCell;
                }
                freeBel = occupant == null;
            }
        }
        boolean siteOccupied = siteCellCount > 0;
        boolean belTypeCompatible = compatibleBelTypeForSource(design, sourceCell, site, bel);
        PinAvailabilitySummary requiredSiteWires = PinAvailabilitySummary.emptyCompatible(
            siteOccupied
                ? "not_checked_before_basic_placement_legality"
                : "empty_site_no_required_site_wire_proof_needed"
        );
        PinAvailabilitySummary ffControlSet =
            PinAvailabilitySummary.emptyCompatible("not_checked_before_basic_placement_legality");
        String rejectionReason = "";
        if (!resolved) {
            rejectionReason = "placement_target_unresolved";
        } else if (!belTypeCompatible) {
            rejectionReason = "target_bel_incompatible_with_source_type";
        } else if (!freeBel) {
            rejectionReason = "target_bel_occupied";
        } else if (onlyUseEmptySites && siteOccupied) {
            rejectionReason = "occupied_site_rejected_by_empty_site_policy";
        } else {
            requiredSiteWires = requiredSiteWireAvailabilitySummary(
                design,
                sourceCell,
                site,
                bel,
                siteInst,
                siteOccupied
            );
            if (!requiredSiteWires.compatible) {
                rejectionReason = "required_site_wire_conflict";
            } else {
                ffControlSet = ffControlSetCompatibilitySummary(
                    design,
                    sourceCell,
                    site,
                    bel,
                    siteInst
                );
                if (!ffControlSet.compatible) {
                    rejectionReason = "ff_control_set_conflict";
                }
            }
        }
        String bucket = placementBucket(
            resolved,
            belTypeCompatible,
            freeBel,
            onlyUseEmptySites && siteOccupied,
            requiredSiteWires.compatible,
            ffControlSet.compatible,
            siteOccupied
        );
        String detail = placementBucketDetail(
            bucket,
            rejectionReason,
            requiredSiteWires.status,
            ffControlSet.status
        );
        return new PlacementBucketProbe(
            target == null ? "" : target.site,
            target == null ? "" : target.bel,
            site == null || site.getSiteTypeEnum() == null ? "" : site.getSiteTypeEnum().name(),
            siteOccupied,
            resolved && !freeBel,
            freeBel,
            belTypeCompatible,
            requiredSiteWires.requiredSiteWires,
            requiredSiteWires.conflictingSiteWires,
            ffControlSet.compatible,
            true,
            bucket,
            detail
        );
    }

    private static void recordPlacementTargetBucket(PlacementBucketProbe probe) {
        PlacementBucketCollector collector = PLACEMENT_BUCKET_COLLECTOR.get();
        if (collector == null || probe == null) {
            return;
        }
        collector.recordLightweight(
            probe.bucket,
            probe.site,
            probe.bel,
            probe.siteType,
            probe.siteOccupied,
            probe.belOccupied,
            probe.belFree,
            probe.belTypeCompatible,
            probe.requiredSiteWires,
            probe.conflictingSiteWires,
            probe.ffControlSetCompatible,
            probe.clockRegionCompatible,
            probe.detail
        );
    }

    private static boolean compatibleBelTypeForSource(
        Design design,
        Cell sourceCell,
        Site site,
        BEL bel
    ) {
        if (design == null || sourceCell == null || site == null || bel == null) {
            return false;
        }
        Map<SiteTypeEnum, Set<String>> placements =
            compatiblePlacementsForPhysicalFamily(design, sourceCell);
        Set<String> compatibleBels = placements.get(site.getSiteTypeEnum());
        if (compatibleBels != null && compatibleBels.contains(bel.getName())) {
            return true;
        }
        String sourceBelName = safeString(sourceCell.getBELName());
        return !sourceBelName.isEmpty()
            && sourceBelName.equals(bel.getName())
            && samePlacementFamily(sourceCell.getSite(), site);
    }

    private static List<String> siteWiresFromEvidence(List<Map<String, Object>> evidence) {
        List<String> wires = new ArrayList<>();
        if (evidence == null) {
            return wires;
        }
        for (Map<String, Object> row : evidence) {
            if (row == null) {
                continue;
            }
            Object value = row.get("site_wire");
            if (value instanceof String wire && !wire.isEmpty() && !wires.contains(wire)) {
                wires.add(wire);
            }
        }
        return wires;
    }

    private static List<String> conflictingSiteWiresFromEvidence(
        List<Map<String, Object>> evidence
    ) {
        List<String> wires = new ArrayList<>();
        if (evidence == null) {
            return wires;
        }
        for (Map<String, Object> row : evidence) {
            if (row == null || Boolean.TRUE.equals(row.get("compatible"))) {
                continue;
            }
            Object value = row.get("site_wire");
            if (value instanceof String wire && !wire.isEmpty() && !wires.contains(wire)) {
                wires.add(wire);
            }
        }
        return wires;
    }

    public static PlacementTarget findEmptyLutPlacementTarget(
        Design design,
        Cell sourceCell,
        int searchRadius
    ) {
        return findEmptyLutCompatiblePlacementTarget(
            design,
            sourceCell,
            searchRadius,
            true,
            "replica_0",
            Set.of()
        );
    }

    public static List<PlacementTarget> findLutPlacementTargetsNearSinkCluster(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        List<String> sinkPins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        String replicaId,
        int maxTargets
    ) {
        return findLutPlacementTargetsNearSinkCluster(
            design,
            sourceCell,
            searchRadius,
            onlyUseEmptySites,
            sinkPins,
            sinkSiteEvidence,
            replicaId,
            maxTargets,
            null
        );
    }

    public static List<PlacementTarget> findLutPlacementTargetsNearSinkCluster(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        List<String> sinkPins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        String replicaId,
        int maxTargets,
        LutPlacementTargetIndex placementIndex
    ) {
        if (maxTargets <= 0) {
            return List.of();
        }
        List<PlacementTarget> targets = new ArrayList<>();
        String targetRegion = dominantClockRegion(sinkPins, sinkSiteEvidence);
        SiteCentroid centroid = centroidPoint(sinkPins, sinkSiteEvidence);
        List<PlacementTarget> regionTargets = placementIndex == null
            ? findCompatibleLutPlacementTargetsByRegion(
                design,
                sourceCell,
                targetRegion,
                centroid,
                onlyUseEmptySites,
                replicaId,
                maxTargets
            )
            : placementIndex.nearestTargets(
                targetRegion,
                centroid,
                replicaId,
                sourceSiteName(sourceCell),
                maxTargets
            );
        for (PlacementTarget target : regionTargets) {
            PlacementTarget refreshed =
                withBelLocalPlacementQuality(design, sourceCell, target, onlyUseEmptySites)
                    .forSourceCell(sourceCell.getName());
            addUniquePlacementTarget(targets, refreshed, maxTargets);
        }
        if (targets.size() < maxTargets) {
            PlacementTarget fallback = findEmptyLutCompatiblePlacementTarget(
                design,
                sourceCell,
                searchRadius,
                onlyUseEmptySites,
                replicaId,
                Set.of()
            );
            if (fallback != null) {
                addUniquePlacementTarget(targets, fallback.forSourceCell(sourceCell.getName()), maxTargets);
            }
        }
        return targets;
    }

    public static List<List<PlacementTarget>> findLutPlacementTargetAlternatives(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        List<List<String>> replicaGroupPinSets,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        int maxAlternatives
    ) {
        return findLutPlacementTargetAlternatives(
            design,
            sourceCell,
            searchRadius,
            onlyUseEmptySites,
            replicaGroupPinSets,
            sinkSiteEvidence,
            null,
            maxAlternatives
        );
    }

    public static List<List<PlacementTarget>> findLutPlacementTargetAlternatives(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        List<List<String>> replicaGroupPinSets,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        LutPlacementTargetIndex placementIndex,
        int maxAlternatives
    ) {
        int replicaCount = replicaGroupPinSets.size();
        if (replicaCount <= 0 || maxAlternatives <= 0) {
            return List.of();
        }
        List<List<PlacementTarget>> targetsByReplica = new ArrayList<>();
        for (int index = 0; index < replicaCount; index++) {
            List<PlacementTarget> targets = findLutPlacementTargetsNearSinkCluster(
                design,
                sourceCell,
                searchRadius,
                onlyUseEmptySites,
                replicaGroupPinSets.get(index),
                sinkSiteEvidence,
                "replica_" + index,
                maxAlternatives,
                placementIndex
            );
            if (targets.isEmpty()) {
                return List.of();
            }
            targetsByReplica.add(targets);
        }
        List<List<PlacementTarget>> alternatives = new ArrayList<>();
        for (int option = 0; option < maxAlternatives && alternatives.size() < maxAlternatives; option++) {
            List<PlacementTarget> selected = new ArrayList<>();
            Set<String> usedPlacements = new LinkedHashSet<>();
            boolean complete = true;
            for (List<PlacementTarget> replicaTargets : targetsByReplica) {
                PlacementTarget chosen = chooseUnusedPlacementTarget(
                    replicaTargets,
                    usedPlacements,
                    option
                );
                if (chosen == null) {
                    complete = false;
                    break;
                }
                selected.add(chosen);
                usedPlacements.add(chosen.placementKey());
            }
            if (complete && selected.size() == replicaCount) {
                alternatives.add(selected);
            }
        }
        return alternatives;
    }

    public static List<List<PlacementTarget>> findConePlacementTargetAlternativesNearSinkCluster(
        Design design,
        List<Cell> coneCells,
        Cell rootCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        List<List<String>> replicaGroupPinSets,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        int maxAlternatives
    ) {
        int replicaCount = replicaGroupPinSets.size();
        if (replicaCount <= 0 || coneCells.isEmpty() || maxAlternatives <= 0) {
            return List.of();
        }
        ShortConeIndexedPlacementStats stats = SHORT_CONE_INDEXED_PLACEMENT_STATS.get();
        long startedNanos = System.nanoTime();
        int rejectedBefore = currentPlacementTargetsRejectedCount();
        int rootIndex = coneRootCellIndex(coneCells, rootCell);
        List<List<List<PlacementTarget>>> targetsByReplicaCell = new ArrayList<>();
        try {
            for (int replicaIndex = 0; replicaIndex < replicaCount; replicaIndex++) {
                List<List<PlacementTarget>> copyTargets =
                    findConeCopyPlacementTargetCandidatesNearSinkCluster(
                        design,
                        coneCells,
                        rootIndex,
                        searchRadius,
                        onlyUseEmptySites,
                        replicaGroupPinSets.get(replicaIndex),
                        sinkSiteEvidence,
                        "replica_" + replicaIndex,
                        maxAlternatives
                    );
                if (copyTargets.size() != coneCells.size()) {
                    return List.of();
                }
                targetsByReplicaCell.add(copyTargets);
            }
            List<List<PlacementTarget>> alternatives = new ArrayList<>();
            int expectedPlacementCount = replicaCount * coneCells.size();
            for (int option = 0; option < maxAlternatives; option++) {
                List<PlacementTarget> selected = new ArrayList<>();
                Set<String> usedPlacements = new LinkedHashSet<>();
                boolean complete = true;
                for (List<List<PlacementTarget>> copyTargets : targetsByReplicaCell) {
                    for (List<PlacementTarget> cellTargets : copyTargets) {
                        PlacementTarget chosen = chooseUnusedPlacementTarget(
                            cellTargets,
                            usedPlacements,
                            option
                        );
                        if (chosen == null) {
                            complete = false;
                            break;
                        }
                        selected.add(chosen);
                        usedPlacements.add(chosen.placementKey());
                    }
                    if (!complete) {
                        break;
                    }
                }
                if (complete && selected.size() == expectedPlacementCount) {
                    alternatives.add(selected);
                }
            }
            return alternatives;
        } finally {
            if (stats != null) {
                stats.recordSearch(
                    startedNanos,
                    Math.max(0, currentPlacementTargetsRejectedCount() - rejectedBefore)
                );
            }
        }
    }

    private static List<List<PlacementTarget>> findConeCopyPlacementTargetCandidatesNearSinkCluster(
        Design design,
        List<Cell> coneCells,
        int rootIndex,
        int searchRadius,
        boolean onlyUseEmptySites,
        List<String> sinkPins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        String replicaId,
        int maxAlternatives
    ) {
        int candidateBudget = Math.max(1, maxAlternatives + coneCells.size());
        String targetRegion = dominantClockRegion(sinkPins, sinkSiteEvidence);
        SiteCentroid sinkCentroid = centroidPoint(sinkPins, sinkSiteEvidence);
        List<List<PlacementTarget>> targetsByCell = new ArrayList<>();
        for (int index = 0; index < coneCells.size(); index++) {
            targetsByCell.add(List.of());
        }

        Cell rootConeCell = coneCells.get(rootIndex);
        List<PlacementTarget> rootTargets = conePlacementTargetsNearCentroid(
            design,
            rootConeCell,
            targetRegion,
            sinkCentroid,
            searchRadius,
            onlyUseEmptySites,
            replicaId,
            "cone_cell_" + rootIndex,
            candidateBudget
        );
        if (rootTargets.isEmpty()) {
            return List.of();
        }
        targetsByCell.set(rootIndex, rootTargets);

        Site rootSite = rootTargets.get(0).resolveSite(design);
        SiteCentroid upstreamAnchor = rootSite == null
            ? sinkCentroid
            : new SiteCentroid(rootSite.getInstanceX(), rootSite.getInstanceY());
        for (int index = 0; index < coneCells.size(); index++) {
            if (index == rootIndex) {
                continue;
            }
            Cell coneCell = coneCells.get(index);
            List<PlacementTarget> cellTargets = conePlacementTargetsNearCentroid(
                design,
                coneCell,
                targetRegion,
                upstreamAnchor,
                searchRadius,
                onlyUseEmptySites,
                replicaId,
                "cone_cell_" + index,
                candidateBudget
            );
            if (cellTargets.isEmpty()) {
                return List.of();
            }
            targetsByCell.set(index, cellTargets);
        }
        return targetsByCell;
    }

    private static List<PlacementTarget> conePlacementTargetsNearCentroid(
        Design design,
        Cell coneCell,
        String targetRegion,
        SiteCentroid centroid,
        int searchRadius,
        boolean onlyUseEmptySites,
        String replicaId,
        String coneCellId,
        int maxTargets
    ) {
        List<PlacementTarget> targets = new ArrayList<>();
        ShortConeIndexedPlacementStats stats = SHORT_CONE_INDEXED_PLACEMENT_STATS.get();
        if (targetRegion != null && !targetRegion.isEmpty()) {
            LutPlacementTargetIndex placementIndex = LutPlacementTargetIndex.forSourceRegion(
                design,
                coneCell,
                onlyUseEmptySites,
                targetRegion,
                "short_cone_replication_v1"
            );
            if (stats != null) {
                stats.recordIndexAccess(placementIndex);
            }
            for (PlacementTarget target : placementIndex.nearestTargets(
                targetRegion,
                centroid,
                replicaId,
                sourceSiteName(coneCell),
                maxTargets
            )) {
                PlacementTarget refreshed =
                    withBelLocalPlacementQuality(design, coneCell, target, onlyUseEmptySites)
                        .forSourceCell(coneCell.getName())
                        .forConeCell(replicaId, coneCellId);
                addUniquePlacementTarget(targets, refreshed, maxTargets);
            }
        } else if (centroid != null && centroid.hasValue()) {
            if (stats != null) {
                stats.recordFallbackSearchUsed();
            }
            for (PlacementTarget target : findCompatibleLutPlacementTargetsNearCentroid(
                    design,
                    coneCell,
                    targetRegion,
                    centroid,
                    onlyUseEmptySites,
                    replicaId,
                    maxTargets
                )) {
                    addUniquePlacementTarget(
                        targets,
                        target
                            .forSourceCell(coneCell.getName())
                            .forConeCell(replicaId, coneCellId),
                        maxTargets
                    );
            }
        }
        if (targets.size() < maxTargets) {
            PlacementTarget fallback = findEmptyLutCompatiblePlacementTarget(
                design,
                coneCell,
                searchRadius,
                onlyUseEmptySites,
                replicaId,
                Set.of()
            );
            if (fallback != null) {
                addUniquePlacementTarget(
                    targets,
                    fallback
                        .forSourceCell(coneCell.getName())
                        .forConeCell(replicaId, coneCellId),
                    maxTargets
                );
            }
        }
        return targets;
    }

    private static int coneRootCellIndex(List<Cell> coneCells, Cell rootCell) {
        if (rootCell != null) {
            for (int index = 0; index < coneCells.size(); index++) {
                Cell coneCell = coneCells.get(index);
                if (coneCell != null && rootCell.getName().equals(coneCell.getName())) {
                    return index;
                }
            }
        }
        return Math.max(0, coneCells.size() - 1);
    }

    public static List<PlacementTarget> findEmptyLutPlacementTargetsForCone(
        Design design,
        List<Cell> coneCells,
        int searchRadius,
        boolean onlyUseEmptySites
    ) {
        List<PlacementTarget> targets = new ArrayList<>();
        Set<String> reserved = new LinkedHashSet<>();
        for (int index = 0; index < coneCells.size(); index++) {
            Cell coneCell = coneCells.get(index);
            PlacementTarget target = findEmptyLutCompatiblePlacementTarget(
                design,
                coneCell,
                searchRadius,
                onlyUseEmptySites,
                "cone_cell_" + index,
                reserved
            );
            if (target == null) {
                return targets;
            }
            target = target.forSourceCell(coneCell.getName());
            targets.add(target);
            reserved.add(target.placementKey());
        }
        return targets;
    }

    public static PlacementTarget findEmptyFlipFlopPlacementTarget(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites
    ) {
        return findEmptyCompatiblePlacementTarget(
            design,
            sourceCell,
            searchRadius,
            onlyUseEmptySites,
            "replica_0",
            Set.of()
        );
    }

    private static PlacementTarget findEmptyLutCompatiblePlacementTarget(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        String replicaId,
        Set<String> reservedPlacements
    ) {
        return findEmptyCompatiblePlacementTarget(
            design,
            sourceCell,
            searchRadius,
            onlyUseEmptySites,
            replicaId,
            reservedPlacements,
            true
        );
    }

    public static PlacementTarget findEmptyCompatiblePlacementTarget(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        String replicaId,
        Set<String> reservedPlacements
    ) {
        return findEmptyCompatiblePlacementTarget(
            design,
            sourceCell,
            searchRadius,
            onlyUseEmptySites,
            replicaId,
            reservedPlacements,
            false
        );
    }

    private static PlacementTarget findEmptyCompatiblePlacementTarget(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        String replicaId,
        Set<String> reservedPlacements,
        boolean requireLutOutputSitePinAvailable
    ) {
        Site sourceSite = sourceCell.getSite();
        if (sourceSite == null) {
            return null;
        }
        Map<SiteTypeEnum, Set<String>> compatiblePlacements =
            compatiblePlacementsForPhysicalFamily(design, sourceCell);
        for (int radius = 0; radius <= searchRadius; radius++) {
            for (int dx = -radius; dx <= radius; dx++) {
                for (int dy = -radius; dy <= radius; dy++) {
                    if (Math.abs(dx) != radius && Math.abs(dy) != radius) {
                        continue;
                    }
                    Site candidateSite = sourceSite.getNeighborSite(dx, dy);
                    if (candidateSite == null || candidateSite.equals(sourceSite)) {
                        continue;
                    }
                    Set<String> compatibleBels = compatiblePlacements.get(
                        candidateSite.getSiteTypeEnum()
                    );
                    if (
                        (compatibleBels == null || compatibleBels.isEmpty())
                            && sourceCell.getBELName() != null
                            && samePlacementFamily(sourceSite, candidateSite)
                    ) {
                        compatibleBels = Set.of(sourceCell.getBELName());
                    }
                    if (compatibleBels == null || compatibleBels.isEmpty()) {
                        continue;
                    }
                    List<PlacementTarget> siteTargets = new ArrayList<>();
                    for (String belName : compatibleBels) {
                        PlacementTarget rawTarget =
                            new PlacementTarget(replicaId, candidateSite.getName(), belName);
                        if (reservedPlacements.contains(rawTarget.placementKey())) {
                            continue;
                        }
                        PlacementTarget target = legalPlacementTargetWithEvidenceOrRecordFailure(
                            design,
                            sourceCell,
                            rawTarget,
                            onlyUseEmptySites,
                            true,
                            !requireLutOutputSitePinAvailable
                        );
                        if (target == null) {
                            continue;
                        }
                        boolean lutOutputChecksSatisfied = !requireLutOutputSitePinAvailable;
                        if (
                            !lutOutputChecksSatisfied
                                && !lutBelSupportsSourcePinMappings(design, sourceCell, target)
                        ) {
                            recordPlacementTargetFailure(
                                target,
                                PlacementTargetEvidence.INCOMPATIBLE_BEL_TYPE,
                                "LUT target BEL does not support source physical pin mapping"
                            );
                            continue;
                        }
                        if (
                            !lutOutputChecksSatisfied
                                && !lutOutputSitePinAvailable(design, sourceCell, target)
                        ) {
                            recordPlacementTargetFailure(
                                target,
                                PlacementTargetEvidence.SITE_WIRE_UNAVAILABLE,
                                "LUT target output site pin is unavailable"
                            );
                            continue;
                        }
                        if (requireLutOutputSitePinAvailable) {
                            recordPlacementTargetEvidence(target);
                        }
                        siteTargets.add(target);
                    }
                    siteTargets.sort((left, right) -> {
                        int qualityCompare = Double.compare(
                            belLocalPlacementQualityScore(right),
                            belLocalPlacementQualityScore(left)
                        );
                        if (qualityCompare != 0) {
                            return qualityCompare;
                        }
                        return left.placementKey().compareTo(right.placementKey());
                    });
                    if (!siteTargets.isEmpty()) {
                        return siteTargets.get(0);
                    }
                }
            }
        }
        recordTargetOutsideSearchRadius(sourceCell, searchRadius);
        return null;
    }

    public static boolean samePlacementFamily(Site sourceSite, Site candidateSite) {
        if (sourceSite == null || candidateSite == null) {
            return false;
        }
        if (sourceSite.getSiteTypeEnum() == candidateSite.getSiteTypeEnum()) {
            return true;
        }
        return isFabricSliceSite(sourceSite) && isFabricSliceSite(candidateSite);
    }

    public static PlacementTarget chooseUnusedPlacementTarget(
        List<PlacementTarget> targets,
        Set<String> usedPlacements,
        int preferredIndex
    ) {
        if (targets.isEmpty()) {
            return null;
        }
        for (int offset = 0; offset < targets.size(); offset++) {
            PlacementTarget candidate = targets.get((preferredIndex + offset) % targets.size());
            if (!usedPlacements.contains(candidate.placementKey())) {
                return candidate;
            }
        }
        return null;
    }

    public static boolean lutBelSupportsSourcePinMappings(
        Design design,
        Cell sourceCell,
        PlacementTarget target
    ) {
        if (design == null || sourceCell == null || target == null) {
            return false;
        }
        Site site = target.resolveSite(design);
        BEL bel = target.resolveBel(design);
        if (site == null || bel == null) {
            return false;
        }
        List<String> physicalPins = sourcePhysicalPinMappingNames(sourceCell);
        if (physicalPins.isEmpty()) {
            return true;
        }
        for (String physicalPin : physicalPins) {
            if (targetBelPin(site, bel, physicalPin) == null) {
                return false;
            }
        }
        return true;
    }

    public static boolean lutOutputSitePinAvailable(
        Design design,
        Cell sourceCell,
        PlacementTarget target
    ) {
        if (design == null || sourceCell == null || target == null) {
            return false;
        }
        Site site = target.resolveSite(design);
        BEL bel = target.resolveBel(design);
        if (site == null || bel == null) {
            return false;
        }
        SiteInst siteInst = design.getSiteInstFromSite(site);
        boolean checkedOutputBelPin = false;
        for (String physicalOutputPin : lutPhysicalOutputPinCandidates(sourceCell)) {
            BELPin belPin = targetBelPin(site, bel, physicalOutputPin);
            if (belPin == null) {
                continue;
            }
            checkedOutputBelPin = true;
            if (safeString(belPin.getConnectedSitePinName()).isEmpty()) {
                return false;
            }
            if (!siteWireAvailable(siteInst, belPin.getSiteWireName())) {
                return false;
            }
            if (siteInst == null) {
                continue;
            }
            if (!sitePinAvailable(siteInst, belPin.getConnectedSitePinName())) {
                return false;
            }
            if (!sitePinAvailable(siteInst, belPin.getSiteWireName())) {
                return false;
            }
        }
        return checkedOutputBelPin;
    }

    private static BELPin targetBelPin(Site site, BEL bel, String physicalPin) {
        if (site == null || bel == null || physicalPin == null || physicalPin.isEmpty()) {
            return null;
        }
        BELPin belPin = null;
        try {
            belPin = bel.getPin(physicalPin);
        } catch (RuntimeException ignored) {
            // Fall through to the site-level BEL-pin lookup.
        }
        if (belPin != null) {
            return belPin;
        }
        try {
            return site.getBELPin(bel.getName(), physicalPin);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static List<String> sourcePhysicalPinMappingNames(Cell sourceCell) {
        List<String> pins = new ArrayList<>();
        try {
            pins.addAll(sourceCell.getPinMappingsP2L().keySet());
        } catch (RuntimeException ignored) {
            // No explicit physical-to-logical map; leave compatibility to RapidWright placement data.
        }
        return uniqueStrings(pins);
    }

    private static List<String> lutPhysicalOutputPinCandidates(Cell sourceCell) {
        List<String> pins = new ArrayList<>();
        try {
            for (Map.Entry<String, Set<String>> entry : sourceCell.getPinMappingsL2P().entrySet()) {
                if (pinLooksLikeOutputDriver(entry.getKey())) {
                    pins.addAll(entry.getValue());
                }
            }
        } catch (RuntimeException ignored) {
            // Fall through to physical-to-logical mappings and common LUT output pin names.
        }
        try {
            for (Map.Entry<String, String> entry : sourceCell.getPinMappingsP2L().entrySet()) {
                if (
                    pinLooksLikeOutputDriver(entry.getKey())
                        || pinLooksLikeOutputDriver(entry.getValue())
                ) {
                    pins.add(entry.getKey());
                }
            }
        } catch (RuntimeException ignored) {
            // Fall through to common LUT output pin names.
        }
        pins = uniqueStrings(pins);
        if (!pins.isEmpty()) {
            return pins;
        }
        pins.add("O6");
        pins.add("O5");
        pins.add("O");
        return uniqueStrings(pins);
    }

    private static boolean siteWireAvailable(SiteInst siteInst, String siteWireName) {
        if (siteInst == null) {
            return true;
        }
        if (siteWireName == null || siteWireName.isEmpty()) {
            return true;
        }
        try {
            Net existingNet = siteInst.getNetFromSiteWire(siteWireName);
            return existingNet == null;
        } catch (RuntimeException ignored) {
            return false;
        }
    }

    private static boolean sitePinAvailable(SiteInst siteInst, String sitePinName) {
        if (siteInst == null) {
            return true;
        }
        if (sitePinName == null || sitePinName.isEmpty()) {
            return true;
        }
        try {
            SitePinInst sitePin = siteInst.getSitePinInst(sitePinName);
            return sitePin == null || sitePin.getNet() == null;
        } catch (RuntimeException ignored) {
            return false;
        }
    }

    private static List<PlacementTarget> findCompatibleLutPlacementTargetsByRegion(
        Design design,
        Cell sourceCell,
        String targetRegion,
        SiteCentroid centroid,
        boolean onlyUseEmptySites,
        String replicaId,
        int maxTargets
    ) {
        if (targetRegion == null || targetRegion.isEmpty()) {
            return List.of();
        }
        return findCompatibleLutPlacementTargetsNearCentroid(
            design,
            sourceCell,
            targetRegion,
            centroid,
            onlyUseEmptySites,
            replicaId,
            maxTargets
        );
    }

    private static List<PlacementTarget> findCompatibleLutPlacementTargetsNearCentroid(
        Design design,
        Cell sourceCell,
        String targetRegion,
        SiteCentroid centroid,
        boolean onlyUseEmptySites,
        String replicaId,
        int maxTargets
    ) {
        if (maxTargets <= 0) {
            return List.of();
        }
        List<PlacementTargetDistance> scoredTargets = new ArrayList<>();
        Map<SiteTypeEnum, Set<String>> placements = compatiblePlacementsForPhysicalFamily(
            design,
            sourceCell
        );
        for (Site candidateSite : design.getDevice().getAllSites()) {
            if (candidateSite == null || candidateSite.equals(sourceCell.getSite())) {
                continue;
            }
            Set<String> belNames = placements.get(candidateSite.getSiteTypeEnum());
            if (belNames == null || belNames.isEmpty()) {
                continue;
            }
            String candidateRegion = siteClockRegion(candidateSite);
            if (
                targetRegion != null
                    && !targetRegion.isEmpty()
                    && !targetRegion.equals(candidateRegion)
            ) {
                recordClockRegionMismatch(candidateSite, targetRegion, candidateRegion);
                continue;
            }
            for (String belName : belNames) {
                PlacementTarget target = legalPlacementTargetWithEvidenceOrRecordFailure(
                    design,
                    sourceCell,
                    new PlacementTarget(replicaId, candidateSite.getName(), belName),
                    onlyUseEmptySites,
                    true,
                    false
                );
                if (target == null) {
                    continue;
                }
                if (!lutBelSupportsSourcePinMappings(design, sourceCell, target)) {
                    recordPlacementTargetFailure(
                        target,
                        PlacementTargetEvidence.INCOMPATIBLE_BEL_TYPE,
                        "LUT target BEL does not support source physical pin mapping"
                    );
                    continue;
                }
                if (!lutOutputSitePinAvailable(design, sourceCell, target)) {
                    recordPlacementTargetFailure(
                        target,
                        PlacementTargetEvidence.SITE_WIRE_UNAVAILABLE,
                        "LUT target output site pin is unavailable"
                    );
                    continue;
                }
                recordPlacementTargetEvidence(target);
                double distance = centroid != null && centroid.hasValue()
                    ? centroid.distanceTo(candidateSite.getInstanceX(), candidateSite.getInstanceY())
                    : 0.0;
                scoredTargets.add(new PlacementTargetDistance(target, distance));
            }
        }
        scoredTargets.sort((left, right) -> {
            int distanceCompare = Double.compare(left.distance, right.distance);
            if (distanceCompare != 0) {
                return distanceCompare;
            }
            int qualityCompare = Double.compare(
                belLocalPlacementQualityScore(right.target),
                belLocalPlacementQualityScore(left.target)
            );
            if (qualityCompare != 0) {
                return qualityCompare;
            }
            return left.target.placementKey().compareTo(right.target.placementKey());
        });
        List<PlacementTarget> targets = new ArrayList<>();
        for (PlacementTargetDistance scoredTarget : scoredTargets) {
            addUniquePlacementTarget(targets, scoredTarget.target, maxTargets);
            if (targets.size() >= maxTargets) {
                break;
            }
        }
        return targets;
    }

    public static List<Map<String, Object>> placementTargetMaps(List<PlacementTarget> targets) {
        List<Map<String, Object>> values = new ArrayList<>();
        for (PlacementTarget target : targets) {
            values.add(target.toMap());
        }
        return values;
    }

    private static Map<String, Object> placementEvidenceForTarget(PlacementTarget target) {
        if (target == null || target.belLocalPlacementQualityEvidence == null) {
            return Map.of();
        }
        return new LinkedHashMap<>(target.belLocalPlacementQualityEvidence);
    }

    private static void recordPlacementTargetEvidence(PlacementTarget target) {
        recordPlacementTargetEvidence(placementEvidenceForTarget(target));
    }

    private static void recordPlacementTargetEvidence(Map<String, Object> evidence) {
        PlacementBucketCollector collector = PLACEMENT_BUCKET_COLLECTOR.get();
        if (collector != null) {
            collector.record(evidence);
        }
    }

    private static void recordPlacementTargetFailure(
        PlacementTarget target,
        String bucket,
        String detail
    ) {
        Map<String, Object> evidence = placementEvidenceForTarget(target);
        if (evidence.isEmpty()) {
            evidence = new LinkedHashMap<>();
            evidence.put("placement_target_site", target == null ? "" : target.site);
            evidence.put("placement_target_bel", target == null ? "" : target.bel);
        }
        evidence.put("placement_bucket", bucket);
        evidence.put("placement_rejection_detail", safeString(detail));
        evidence.put("placement_legality_status", "rejected");
        evidence.put("placement_legality_rejection_reason", safeString(detail));
        evidence.putAll(PlacementTargetEvidence.aggregate(List.of(evidence)));
        recordPlacementTargetEvidence(evidence);
    }

    private static boolean targetHasLegalPlacementBucket(PlacementTarget target) {
        Object bucket = target == null || target.belLocalPlacementQualityEvidence == null
            ? null
            : target.belLocalPlacementQualityEvidence.get("placement_bucket");
        return PlacementTargetEvidence.isLegalBucket(bucket == null ? "" : String.valueOf(bucket));
    }

    private static void recordClockRegionMismatch(
        Site site,
        String expectedRegion,
        String actualRegion
    ) {
        PlacementBucketCollector collector = PLACEMENT_BUCKET_COLLECTOR.get();
        if (collector == null) {
            return;
        }
        collector.recordLightweight(
            PlacementTargetEvidence.CLOCK_REGION_MISMATCH,
            site == null ? "" : site.getName(),
            "",
            site == null || site.getSiteTypeEnum() == null ? "" : site.getSiteTypeEnum().name(),
            false,
            false,
            false,
            false,
            List.of(),
            List.of(),
            false,
            false,
            "target clock region "
                + safeString(actualRegion)
                + " does not match required region "
                + safeString(expectedRegion)
        );
    }

    private static void recordTargetOutsideSearchRadius(
        Cell sourceCell,
        int searchRadius
    ) {
        PlacementBucketCollector collector = PLACEMENT_BUCKET_COLLECTOR.get();
        if (collector == null) {
            return;
        }
        Site site = sourceCell == null ? null : sourceCell.getSite();
        collector.recordLightweight(
            PlacementTargetEvidence.TARGET_OUTSIDE_SEARCH_RADIUS,
            site == null ? "" : site.getName(),
            "",
            site == null || site.getSiteTypeEnum() == null ? "" : site.getSiteTypeEnum().name(),
            false,
            false,
            false,
            false,
            List.of(),
            List.of(),
            false,
            true,
            "no compatible legal placement target found within radius "
                + Math.max(0, searchRadius)
        );
    }

    private static PinCost outputPinMappingCost(
        Cell sourceCell,
        Site site,
        BEL bel,
        SiteInst siteInst
    ) {
        List<String> physicalPins = outputPhysicalPinCandidates(sourceCell, bel);
        return aggregatePinCost("output", physicalPins, site, bel, siteInst, bel != null && bel.isFF());
    }

    private static PinCost ffControlPinMappingCost(
        Cell sourceCell,
        Site site,
        BEL bel,
        SiteInst siteInst
    ) {
        if (sourceCell == null || bel == null || !bel.isFF()) {
            return PinCost.notApplicable("not_applicable");
        }
        List<String> physicalPins = new ArrayList<>();
        for (String logicalPin : ffControlLogicalPins(sourceCell.getType())) {
            List<String> mapped = ffTargetPhysicalPinsForLogicalPin(sourceCell, logicalPin, bel);
            if (mapped.isEmpty()) {
                mapped.add(logicalPin);
            }
            physicalPins.addAll(mapped);
        }
        return aggregatePinCost("ff_control", uniqueStrings(physicalPins), site, bel, siteInst, true);
    }

    private static PinCost aggregatePinCost(
        String scope,
        List<String> physicalPins,
        Site site,
        BEL bel,
        SiteInst siteInst,
        boolean ffVariantSensitive
    ) {
        if (physicalPins == null || physicalPins.isEmpty()) {
            return PinCost.notApplicable(scope + "_pin_mapping_not_available");
        }
        double total = 0.0;
        int count = 0;
        List<Map<String, Object>> evidence = new ArrayList<>();
        for (String physicalPin : uniqueStrings(physicalPins)) {
            PinCost item = singlePinCost(scope, physicalPin, site, bel, siteInst, ffVariantSensitive);
            total += item.cost;
            count++;
            evidence.addAll(item.evidence);
        }
        if (count == 0) {
            return PinCost.notApplicable(scope + "_pin_mapping_not_available");
        }
        double cost = bounded(total / (double) count);
        return new PinCost(
            cost,
            cost >= 1.0 ? scope + "_pin_unavailable" : scope + "_pin_available",
            evidence
        );
    }

    private static PinCost singlePinCost(
        String scope,
        String physicalPin,
        Site site,
        BEL bel,
        SiteInst siteInst,
        boolean ffVariantSensitive
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("scope", scope);
        evidence.put("physical_pin", physicalPin == null ? "" : physicalPin);
        evidence.put("site", site == null ? "" : site.getName());
        evidence.put("bel", bel == null ? "" : bel.getName());
        if (site == null || bel == null || physicalPin == null || physicalPin.isEmpty()) {
            evidence.put("status", "target_pin_unresolved");
            return new PinCost(1.0, "target_pin_unresolved", List.of(evidence));
        }
        BELPin belPin = targetBelPin(site, bel, physicalPin);
        if (belPin == null) {
            evidence.put("status", "target_bel_pin_missing");
            return new PinCost(1.0, "target_bel_pin_missing", List.of(evidence));
        }
        String siteWire = safeString(belPin.getSiteWireName());
        String sitePin = safeString(belPin.getConnectedSitePinName());
        boolean siteWireFree = siteInst == null || siteWireAvailable(siteInst, siteWire);
        boolean sitePinFree = siteInst == null || sitePinAvailable(siteInst, sitePin);
        double variantCost = ffVariantSensitive
            ? ffSecondaryVariantCost(bel.getName(), siteWire, sitePin)
            : 0.0;
        double occupancyCost = 0.0;
        if (!siteWireFree) {
            occupancyCost += 0.40;
        }
        if (!sitePinFree) {
            occupancyCost += 0.40;
        }
        double missingSitePinCost = sitePin.isEmpty() ? 0.10 : 0.0;
        double cost = bounded(variantCost + occupancyCost + missingSitePinCost);
        evidence.put("status", cost >= 1.0 ? "target_pin_blocked" : "target_pin_available");
        evidence.put("bel_pin", belPin.getName());
        evidence.put("site_wire", siteWire);
        evidence.put("connected_site_pin", sitePin);
        evidence.put("site_wire_free", siteWireFree);
        evidence.put("site_pin_free", sitePinFree);
        evidence.put("ff_secondary_variant_cost", roundedScore(variantCost));
        evidence.put("site_wire_pin_occupancy_cost", roundedScore(occupancyCost));
        evidence.put("pin_mapping_cost", roundedScore(cost));
        return new PinCost(cost, String.valueOf(evidence.get("status")), List.of(evidence));
    }

    private static List<String> outputPhysicalPinCandidates(Cell sourceCell, BEL targetBel) {
        List<String> pins = new ArrayList<>();
        if (sourceCell != null) {
            try {
                for (Map.Entry<String, Set<String>> entry : sourceCell.getPinMappingsL2P().entrySet()) {
                    if (pinLooksLikeOutputDriver(entry.getKey())) {
                        pins.addAll(entry.getValue());
                    }
                }
            } catch (RuntimeException ignored) {
                // Fall through to physical-to-logical mappings and primitive defaults.
            }
            try {
                for (Map.Entry<String, String> entry : sourceCell.getPinMappingsP2L().entrySet()) {
                    if (
                        pinLooksLikeOutputDriver(entry.getKey())
                            || pinLooksLikeOutputDriver(entry.getValue())
                    ) {
                        pins.add(entry.getKey());
                    }
                }
            } catch (RuntimeException ignored) {
                // Fall through to primitive defaults.
            }
        }
        pins = uniqueStrings(pins);
        if (!pins.isEmpty()) {
            return pins;
        }
        if (targetBel != null && targetBel.isFF()) {
            return List.of("Q");
        }
        return List.of("O6", "O5", "O");
    }

    private static List<String> physicalPinsForLogicalPin(Cell sourceCell, String logicalPin) {
        List<String> pins = new ArrayList<>();
        if (sourceCell == null || logicalPin == null || logicalPin.isEmpty()) {
            return pins;
        }
        try {
            Set<String> mapped = sourceCell.getPinMappingsL2P().get(logicalPin);
            if (mapped != null) {
                pins.addAll(mapped);
            }
        } catch (RuntimeException ignored) {
            // Fall through to physical-to-logical mappings.
        }
        try {
            for (Map.Entry<String, String> entry : sourceCell.getPinMappingsP2L().entrySet()) {
                if (logicalPin.equals(entry.getValue())) {
                    pins.add(entry.getKey());
                }
            }
        } catch (RuntimeException ignored) {
            // Leave the caller's logical-pin fallback in place.
        }
        return uniqueStrings(pins);
    }

    private static List<String> ffTargetPhysicalPinsForLogicalPin(
        Cell sourceCell,
        String logicalPin,
        BEL targetBel
    ) {
        List<String> sourcePins = physicalPinsForLogicalPin(sourceCell, logicalPin);
        List<String> candidates = new ArrayList<>();
        if (targetBel != null && targetBel.isFF()) {
            String canonical = canonicalFfTargetPhysicalPin(logicalPin);
            if (!canonical.isEmpty()) {
                candidates.add(canonical);
            }
            String dataSitePin = ffTargetDataSitePin(logicalPin, targetBel);
            if (!dataSitePin.isEmpty()) {
                candidates.add(dataSitePin);
            }
            for (String sourcePin : sourcePins) {
                if (targetBel.getPin(sourcePin) != null) {
                    candidates.add(sourcePin);
                }
                String fromSource = canonicalFfTargetPhysicalPin(sourcePin);
                if (!fromSource.isEmpty()) {
                    candidates.add(fromSource);
                }
            }
            return uniqueStrings(candidates);
        }
        candidates.addAll(sourcePins);
        return uniqueStrings(candidates);
    }

    private static boolean ffDataSitePinRequirement(PinRequirement requirement) {
        return requirement != null
            && "D".equals(requirement.logicalPin)
            && !requirement.outputPin
            && requirement.physicalPin != null
            && requirement.physicalPin.length() == 2
            && requirement.physicalPin.charAt(1) == 'X'
            && requirement.physicalPin.charAt(0) >= 'A'
            && requirement.physicalPin.charAt(0) <= 'H';
    }

    private static String ffTargetDataSitePin(String logicalPin, BEL targetBel) {
        if (!"D".equals(logicalPin) || targetBel == null || !targetBel.isFF()) {
            return "";
        }
        String belName = targetBel.getName();
        if (belName == null || belName.isEmpty()) {
            return "";
        }
        char lane = Character.toUpperCase(belName.charAt(0));
        return lane >= 'A' && lane <= 'H' ? lane + "X" : "";
    }

    private static String canonicalFfTargetPhysicalPin(String pinName) {
        if (pinName == null || pinName.isEmpty()) {
            return "";
        }
        return switch (pinName.toUpperCase(Locale.ROOT)) {
            case "C", "CLK" -> "CLK";
            case "CE" -> "CE";
            case "R", "S", "CLR", "PRE", "SR" -> "SR";
            case "D" -> "D";
            case "Q" -> "Q";
            default -> "";
        };
    }

    private static List<String> ffControlLogicalPins(String primitiveType) {
        List<String> pins = new ArrayList<>();
        pins.add("C");
        pins.add("CE");
        if (primitiveType != null) {
            switch (primitiveType) {
                case "FDRE" -> pins.add("R");
                case "FDSE" -> pins.add("S");
                case "FDCE" -> pins.add("CLR");
                case "FDPE" -> pins.add("PRE");
                default -> {
                    // Non-FD primitives are handled by the not-applicable path.
                }
            }
        }
        return uniqueStrings(pins);
    }

    private static PlacementLegalityProof placementLegalityProof(
        Design design,
        Cell sourceCell,
        Site site,
        BEL bel,
        SiteInst siteInst,
        boolean onlyUseEmptySites,
        boolean freeBel,
        int siteCellCount
    ) {
        boolean siteOccupied = siteCellCount > 0;
        PinAvailability requiredSiteWires = requiredSiteWireAvailability(
            design,
            sourceCell,
            site,
            bel,
            siteInst,
            siteOccupied
        );
        PinAvailability ffControlSet = ffControlSetCompatibility(
            design,
            sourceCell,
            site,
            bel,
            siteInst
        );
        boolean placementTargetHasLegalBelSiteWireProof = requiredSiteWires.compatible;
        boolean resolved = design != null && sourceCell != null && site != null && bel != null;
        String rejectionReason = "";
        if (!resolved) {
            rejectionReason = "placement_target_unresolved";
        } else if (!freeBel) {
            rejectionReason = "target_bel_occupied";
        } else if (onlyUseEmptySites && siteOccupied) {
            rejectionReason = "occupied_site_rejected_by_empty_site_policy";
        } else if (!placementTargetHasLegalBelSiteWireProof) {
            rejectionReason = "required_site_wire_conflict";
        } else if (!ffControlSet.compatible) {
            rejectionReason = "ff_control_set_conflict";
        }
        boolean legal = rejectionReason.isEmpty();
        String occupiedSiteStatus;
        if (!resolved) {
            occupiedSiteStatus = "unresolved_target";
        } else if (!siteOccupied) {
            occupiedSiteStatus = legal ? "empty_site_legal" : "empty_site_rejected";
        } else if (onlyUseEmptySites) {
            occupiedSiteStatus = "occupied_site_rejected_by_empty_site_policy";
        } else if (legal) {
            occupiedSiteStatus = "occupied_site_free_bel_site_wires_legal";
        } else {
            occupiedSiteStatus = "occupied_site_rejected_" + rejectionReason;
        }
        return new PlacementLegalityProof(
            legal,
            rejectionReason,
            occupiedSiteStatus,
            resolved && freeBel,
            placementTargetHasLegalBelSiteWireProof,
            requiredSiteWires.status,
            requiredSiteWires.evidence,
            ffControlSet.compatible,
            ffControlSet.status,
            ffControlSet.evidence
        );
    }

    private static PinAvailability requiredSiteWireAvailability(
        Design design,
        Cell sourceCell,
        Site site,
        BEL bel,
        SiteInst siteInst,
        boolean siteOccupied
    ) {
        List<PinRequirement> requirements = placementPinRequirements(sourceCell, bel);
        if (requirements.isEmpty()) {
            return new PinAvailability(
                !siteOccupied,
                siteOccupied
                    ? "required_site_wire_proof_unavailable_for_occupied_site"
                    : "empty_site_no_required_site_wire_proof_needed",
                List.of()
            );
        }
        return aggregatePinAvailability(
            design,
            sourceCell,
            site,
            bel,
            siteInst,
            requirements,
            "required_site_wire"
        );
    }

    private static PinAvailability ffControlSetCompatibility(
        Design design,
        Cell sourceCell,
        Site site,
        BEL bel,
        SiteInst siteInst
    ) {
        if (sourceCell == null || bel == null || !bel.isFF()) {
            return new PinAvailability(true, "not_applicable", List.of());
        }
        List<PinRequirement> controls = new ArrayList<>();
        for (String logicalPin : ffControlLogicalPins(sourceCell.getType())) {
            List<String> physicalPins = ffTargetPhysicalPinsForLogicalPin(sourceCell, logicalPin, bel);
            if (physicalPins.isEmpty()) {
                physicalPins = List.of(logicalPin);
            }
            for (String physicalPin : physicalPins) {
                controls.add(new PinRequirement(
                    logicalPin,
                    physicalPin,
                    false,
                    true,
                    false
                ));
            }
        }
        if (controls.isEmpty()) {
            return new PinAvailability(false, "ff_control_set_proof_unavailable", List.of());
        }
        return aggregatePinAvailability(
            design,
            sourceCell,
            site,
            bel,
            siteInst,
            controls,
            "ff_control_set"
        );
    }

    private static PinAvailabilitySummary requiredSiteWireAvailabilitySummary(
        Design design,
        Cell sourceCell,
        Site site,
        BEL bel,
        SiteInst siteInst,
        boolean siteOccupied
    ) {
        List<PinRequirement> requirements = placementPinRequirements(sourceCell, bel);
        if (requirements.isEmpty()) {
            return new PinAvailabilitySummary(
                !siteOccupied,
                siteOccupied
                    ? "required_site_wire_proof_unavailable_for_occupied_site"
                    : "empty_site_no_required_site_wire_proof_needed",
                List.of(),
                List.of()
            );
        }
        return aggregatePinAvailabilitySummary(
            design,
            sourceCell,
            site,
            bel,
            siteInst,
            requirements,
            "required_site_wire"
        );
    }

    private static PinAvailabilitySummary ffControlSetCompatibilitySummary(
        Design design,
        Cell sourceCell,
        Site site,
        BEL bel,
        SiteInst siteInst
    ) {
        if (sourceCell == null || bel == null || !bel.isFF()) {
            return PinAvailabilitySummary.emptyCompatible("not_applicable");
        }
        List<PinRequirement> controls = new ArrayList<>();
        for (String logicalPin : ffControlLogicalPins(sourceCell.getType())) {
            List<String> physicalPins = ffTargetPhysicalPinsForLogicalPin(sourceCell, logicalPin, bel);
            if (physicalPins.isEmpty()) {
                physicalPins = List.of(logicalPin);
            }
            for (String physicalPin : physicalPins) {
                controls.add(new PinRequirement(
                    logicalPin,
                    physicalPin,
                    false,
                    true,
                    false
                ));
            }
        }
        if (controls.isEmpty()) {
            return new PinAvailabilitySummary(
                false,
                "ff_control_set_proof_unavailable",
                List.of(),
                List.of()
            );
        }
        return aggregatePinAvailabilitySummary(
            design,
            sourceCell,
            site,
            bel,
            siteInst,
            controls,
            "ff_control_set"
        );
    }

    private static PinAvailabilitySummary aggregatePinAvailabilitySummary(
        Design design,
        Cell sourceCell,
        Site site,
        BEL bel,
        SiteInst siteInst,
        List<PinRequirement> requirements,
        String scope
    ) {
        boolean compatible = true;
        List<String> requiredSiteWires = new ArrayList<>();
        List<String> conflictingSiteWires = new ArrayList<>();
        for (PinRequirement requirement : dedupPinRequirements(requirements)) {
            PinCompatibility item = pinCompatibility(
                design,
                sourceCell,
                site,
                bel,
                siteInst,
                requirement
            );
            if (!item.siteWire.isEmpty() && !requiredSiteWires.contains(item.siteWire)) {
                requiredSiteWires.add(item.siteWire);
            }
            if (!item.compatible) {
                compatible = false;
                if (!item.siteWire.isEmpty() && !conflictingSiteWires.contains(item.siteWire)) {
                    conflictingSiteWires.add(item.siteWire);
                }
            }
        }
        return new PinAvailabilitySummary(
            compatible,
            compatible ? scope + "_compatible" : scope + "_conflict",
            requiredSiteWires,
            conflictingSiteWires
        );
    }

    private static PinCompatibility pinCompatibility(
        Design design,
        Cell sourceCell,
        Site site,
        BEL bel,
        SiteInst siteInst,
        PinRequirement requirement
    ) {
        if (site == null || bel == null || requirement == null || requirement.physicalPin.isEmpty()) {
            return new PinCompatibility(false, "");
        }
        String sourceNetName = requirement.outputPin
            ? ""
            : logicalPinNetName(design, sourceCell, requirement.logicalPin);
        BELPin belPin = targetBelPin(site, bel, requirement.physicalPin);
        if (belPin == null) {
            if (ffDataSitePinRequirement(requirement)) {
                Net sitePinNet = siteInst == null
                    ? null
                    : netFromSitePin(siteInst, requirement.physicalPin);
                return new PinCompatibility(
                    netFreeOrSame(sitePinNet, sourceNetName),
                    requirement.physicalPin
                );
            }
            return new PinCompatibility(requirement.optionalIfMissing, "");
        }
        String siteWire = safeString(belPin.getSiteWireName());
        String connectedSitePin = safeString(belPin.getConnectedSitePinName());
        Net siteWireNet = siteInst == null ? null : netFromSiteWire(siteInst, siteWire);
        Net sitePinNet = siteInst == null ? null : netFromSitePin(siteInst, connectedSitePin);
        boolean siteWireCompatible = requirement.outputPin
            ? siteWireNet == null
            : netFreeOrSame(siteWireNet, sourceNetName);
        boolean sitePinCompatible = requirement.outputPin
            ? sitePinNet == null
            : netFreeOrSame(sitePinNet, sourceNetName);
        return new PinCompatibility(siteWireCompatible && sitePinCompatible, siteWire);
    }

    private static PinAvailability aggregatePinAvailability(
        Design design,
        Cell sourceCell,
        Site site,
        BEL bel,
        SiteInst siteInst,
        List<PinRequirement> requirements,
        String scope
    ) {
        List<Map<String, Object>> evidence = new ArrayList<>();
        boolean compatible = true;
        for (PinRequirement requirement : dedupPinRequirements(requirements)) {
            Map<String, Object> item = pinAvailabilityEvidence(
                design,
                sourceCell,
                site,
                bel,
                siteInst,
                requirement,
                scope
            );
            evidence.add(item);
            if (!Boolean.TRUE.equals(item.get("compatible"))) {
                compatible = false;
            }
        }
        return new PinAvailability(
            compatible,
            compatible ? scope + "_compatible" : scope + "_conflict",
            evidence
        );
    }

    private static Map<String, Object> pinAvailabilityEvidence(
        Design design,
        Cell sourceCell,
        Site site,
        BEL bel,
        SiteInst siteInst,
        PinRequirement requirement,
        String scope
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("scope", scope);
        evidence.put("logical_pin", requirement.logicalPin);
        evidence.put("physical_pin", requirement.physicalPin);
        evidence.put("site", site == null ? "" : site.getName());
        evidence.put("bel", bel == null ? "" : bel.getName());
        evidence.put("requires_free_wire", requirement.outputPin);
        evidence.put("ff_control_pin", requirement.ffControlPin);
        String sourceNetName = requirement.outputPin
            ? ""
            : logicalPinNetName(design, sourceCell, requirement.logicalPin);
        evidence.put("source_boundary_net", sourceNetName);
        if (site == null || bel == null || requirement.physicalPin.isEmpty()) {
            evidence.put("status", "target_pin_unresolved");
            evidence.put("compatible", false);
            return evidence;
        }
        BELPin belPin = targetBelPin(site, bel, requirement.physicalPin);
        if (belPin == null && ffDataSitePinRequirement(requirement)) {
            Net sitePinNet = siteInst == null
                ? null
                : netFromSitePin(siteInst, requirement.physicalPin);
            boolean compatible = netFreeOrSame(sitePinNet, sourceNetName);
            evidence.put("status", compatible ? "free_or_same_site_pin" : "conflict");
            evidence.put("bel_pin", "");
            evidence.put("site_wire", "");
            evidence.put("connected_site_pin", requirement.physicalPin);
            evidence.put("site_wire_net", "");
            evidence.put("site_pin_net", sitePinNet == null ? "" : sitePinNet.getName());
            evidence.put("site_wire_free", true);
            evidence.put("site_pin_free", sitePinNet == null);
            evidence.put("site_wire_same_net", false);
            evidence.put("site_pin_same_net", sameNetName(sitePinNet, sourceNetName));
            evidence.put("compatible", compatible);
            return evidence;
        }
        if (belPin == null && requirement.optionalIfMissing) {
            evidence.put("status", "optional_target_bel_pin_missing");
            evidence.put("compatible", true);
            return evidence;
        }
        if (belPin == null) {
            evidence.put("status", "target_bel_pin_missing");
            evidence.put("compatible", false);
            return evidence;
        }
        String siteWire = safeString(belPin.getSiteWireName());
        String connectedSitePin = safeString(belPin.getConnectedSitePinName());
        Net siteWireNet = siteInst == null ? null : netFromSiteWire(siteInst, siteWire);
        Net sitePinNet = siteInst == null ? null : netFromSitePin(siteInst, connectedSitePin);
        boolean siteWireCompatible = requirement.outputPin
            ? siteWireNet == null
            : netFreeOrSame(siteWireNet, sourceNetName);
        boolean sitePinCompatible = requirement.outputPin
            ? sitePinNet == null
            : netFreeOrSame(sitePinNet, sourceNetName);
        boolean compatible = siteWireCompatible && sitePinCompatible;
        evidence.put("bel_pin", belPin.getName());
        evidence.put("site_wire", siteWire);
        evidence.put("connected_site_pin", connectedSitePin);
        evidence.put("site_wire_net", siteWireNet == null ? "" : siteWireNet.getName());
        evidence.put("site_pin_net", sitePinNet == null ? "" : sitePinNet.getName());
        evidence.put("site_wire_free", siteWireNet == null);
        evidence.put("site_pin_free", sitePinNet == null);
        evidence.put("site_wire_same_net", sameNetName(siteWireNet, sourceNetName));
        evidence.put("site_pin_same_net", sameNetName(sitePinNet, sourceNetName));
        evidence.put("compatible", compatible);
        evidence.put(
            "status",
            compatible
                ? (siteWireNet == null && sitePinNet == null ? "free" : "same_net")
                : "conflict"
        );
        return evidence;
    }

    private static List<PinRequirement> placementPinRequirements(Cell sourceCell, BEL bel) {
        List<PinRequirement> requirements = new ArrayList<>();
        if (sourceCell == null) {
            return requirements;
        }
        try {
            for (Map.Entry<String, String> entry : sourceCell.getPinMappingsP2L().entrySet()) {
                String physicalPin = safeString(entry.getKey());
                String logicalPin = safeString(entry.getValue());
                if (physicalPin.isEmpty()) {
                    continue;
                }
                requirements.add(new PinRequirement(
                    logicalPin,
                    physicalPin,
                    pinLooksLikeOutputDriver(physicalPin) || pinLooksLikeOutputDriver(logicalPin),
                    false,
                    false
                ));
            }
        } catch (RuntimeException ignored) {
            // Fall through to output/control defaults below.
        }
        boolean targetIsFf = bel != null && bel.isFF();
        for (String physicalPin : outputPhysicalPinCandidates(sourceCell, bel)) {
            requirements.add(new PinRequirement(
                targetIsFf ? "Q" : "O",
                physicalPin,
                true,
                false,
                !targetIsFf
            ));
        }
        if (targetIsFf) {
            for (String logicalPin : uniqueStrings(withDataPin(ffControlLogicalPins(sourceCell.getType())))) {
                List<String> physicalPins = ffTargetPhysicalPinsForLogicalPin(sourceCell, logicalPin, bel);
                if (physicalPins.isEmpty()) {
                    physicalPins = List.of(logicalPin);
                }
                for (String physicalPin : physicalPins) {
                    requirements.add(new PinRequirement(
                        logicalPin,
                        physicalPin,
                        false,
                        !"D".equals(logicalPin),
                        false
                    ));
                }
            }
        }
        return dedupPinRequirements(requirements);
    }

    private static List<String> withDataPin(List<String> controls) {
        List<String> pins = new ArrayList<>();
        pins.add("D");
        if (controls != null) {
            pins.addAll(controls);
        }
        return uniqueStrings(pins);
    }

    private static List<PinRequirement> dedupPinRequirements(
        Collection<PinRequirement> requirements
    ) {
        List<PinRequirement> unique = new ArrayList<>();
        Set<String> seen = new LinkedHashSet<>();
        if (requirements == null) {
            return unique;
        }
        for (PinRequirement requirement : requirements) {
            if (requirement == null || requirement.physicalPin.isEmpty()) {
                continue;
            }
            String key = requirement.logicalPin
                + "|"
                + requirement.physicalPin
                + "|"
                + requirement.outputPin
                + "|"
                + requirement.ffControlPin
                + "|"
                + requirement.optionalIfMissing;
            if (seen.add(key)) {
                unique.add(requirement);
            }
        }
        return unique;
    }

    private static String logicalPinNetName(
        Design design,
        Cell sourceCell,
        String logicalPin
    ) {
        if (design == null || sourceCell == null || logicalPin == null || logicalPin.isEmpty()) {
            return "";
        }
        try {
            String netName = connectedNetNameStrict(design, sourceCell.getName(), logicalPin);
            return netName == null ? "" : netName;
        } catch (RuntimeException ignored) {
            return "";
        }
    }

    private static Net netFromSiteWire(SiteInst siteInst, String siteWireName) {
        if (siteInst == null || siteWireName == null || siteWireName.isEmpty()) {
            return null;
        }
        try {
            return siteInst.getNetFromSiteWire(siteWireName);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static Net netFromSitePin(SiteInst siteInst, String sitePinName) {
        if (siteInst == null || sitePinName == null || sitePinName.isEmpty()) {
            return null;
        }
        try {
            SitePinInst sitePin = siteInst.getSitePinInst(sitePinName);
            return sitePin == null ? null : sitePin.getNet();
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static boolean netFreeOrSame(Net existingNet, String sourceNetName) {
        return existingNet == null || sameNetName(existingNet, sourceNetName);
    }

    private static boolean sameNetName(Net existingNet, String sourceNetName) {
        return existingNet != null
            && sourceNetName != null
            && !sourceNetName.isEmpty()
            && sourceNetName.equals(existingNet.getName());
    }

    private static double ffSecondaryVariantCost(String belName, String siteWire, String sitePin) {
        int variantIndex = Math.max(
            ffVariantIndex(belName),
            Math.max(ffVariantIndex(siteWire), ffVariantIndex(sitePin))
        );
        if (variantIndex <= 1) {
            return 0.0;
        }
        return bounded(Math.min(0.30, (variantIndex - 1) * 0.08));
    }

    private static int ffVariantIndex(String value) {
        if (value == null || value.isEmpty()) {
            return 1;
        }
        String upper = value.toUpperCase(Locale.ROOT);
        int suffix = trailingInteger(upper);
        if (suffix <= 1) {
            return 1;
        }
        if (upper.contains("FF") || upper.matches(".*[A-H]Q[0-9]+$")) {
            return suffix;
        }
        return 1;
    }

    private static int trailingInteger(String value) {
        if (value == null || value.isEmpty()) {
            return 0;
        }
        int end = value.length();
        int start = end;
        while (start > 0 && Character.isDigit(value.charAt(start - 1))) {
            start--;
        }
        if (start == end) {
            return 0;
        }
        try {
            return Integer.parseInt(value.substring(start, end));
        } catch (NumberFormatException ignored) {
            return 0;
        }
    }

    private static double doubleFromMap(
        Map<String, Object> values,
        String key,
        double fallback
    ) {
        Object value = values == null ? null : values.get(key);
        return value instanceof Number number ? number.doubleValue() : fallback;
    }

    private static double roundedScore(double value) {
        return Math.round(bounded(value) * 1000000.0) / 1000000.0;
    }

    private static double roundedMetric(double value) {
        if (!Double.isFinite(value)) {
            return 0.0;
        }
        return Math.round(value * 1000.0) / 1000.0;
    }

    private static double nanosToMillis(long nanos) {
        return nanos / 1_000_000.0;
    }

    private static void addUniquePlacementTarget(
        List<PlacementTarget> targets,
        PlacementTarget candidate,
        int maxTargets
    ) {
        if (candidate == null || targets.size() >= maxTargets) {
            return;
        }
        for (PlacementTarget existing : targets) {
            if (existing.placementKey().equals(candidate.placementKey())) {
                return;
            }
        }
        targets.add(candidate);
    }

    private static Map<String, Object> compactPlacementIndexEvidence(
        PlacementTarget target
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("quality_model", "bel_local_placement_quality_v1");
        evidence.put("site", target == null ? "" : target.site);
        evidence.put("bel", target == null ? "" : target.bel);
        evidence.put(
            "bel_local_placement_quality_score",
            roundedScore(belLocalPlacementQualityScore(target))
        );
        evidence.put("placement_index_evidence", "compact_rank_only_full_evidence_refreshed_on_selection");
        return evidence;
    }

    private static List<String> uniqueStrings(Collection<String> values) {
        List<String> unique = new ArrayList<>();
        if (values == null) {
            return unique;
        }
        for (String value : values) {
            if (value == null || value.isEmpty() || unique.contains(value)) {
                continue;
            }
            unique.add(value);
        }
        return unique;
    }

    private static double bounded(double value) {
        if (!Double.isFinite(value)) {
            return 0.0;
        }
        return Math.max(0.0, Math.min(1.0, value));
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    private static String sourceSiteName(Cell sourceCell) {
        Site site = sourceCell == null ? null : sourceCell.getSite();
        return site == null ? "" : site.getName();
    }

    private static boolean sameSiteName(String left, String right) {
        return left != null && !left.isEmpty() && left.equals(right);
    }

    private static String placementIndexCacheKey(
        Design design,
        Cell sourceCell,
        boolean onlyUseEmptySites,
        String tactic
    ) {
        if (design == null || sourceCell == null) {
            return "";
        }
        List<String> parts = new ArrayList<>();
        Site sourceSite = sourceCell.getSite();
        parts.add("placement_target_index_v1");
        parts.add("design_identity=" + System.identityHashCode(design));
        parts.add("tactic=" + safeString(tactic));
        parts.add("only_use_empty_sites=" + onlyUseEmptySites);
        parts.add("source_type=" + safeString(sourceCell.getType()));
        parts.add("source_bel=" + safeString(sourceCell.getBELName()));
        parts.add(
            "source_site_type="
                + (sourceSite == null || sourceSite.getSiteTypeEnum() == null
                    ? ""
                    : sourceSite.getSiteTypeEnum().name())
        );
        parts.add("source_is_fabric_slice=" + isFabricSliceSite(sourceSite));
        parts.add("pin_mapping_digest=" + sourcePinMappingDigest(sourceCell));
        parts.add("boundary_net_digest=" + sourceBoundaryNetDigest(design, sourceCell));
        parts.add("compatible_placements=" + compatiblePlacementDigest(design, sourceCell));
        return String.join("|", parts);
    }

    private static String sourcePinMappingDigest(Cell sourceCell) {
        List<String> entries = new ArrayList<>();
        try {
            for (Map.Entry<String, String> entry : sourceCell.getPinMappingsP2L().entrySet()) {
                entries.add("p2l:" + safeString(entry.getKey()) + "=" + safeString(entry.getValue()));
            }
        } catch (RuntimeException ignored) {
            entries.add("p2l:unavailable");
        }
        try {
            for (Map.Entry<String, Set<String>> entry : sourceCell.getPinMappingsL2P().entrySet()) {
                List<String> pins = new ArrayList<>(entry.getValue() == null ? Set.of() : entry.getValue());
                Collections.sort(pins);
                entries.add("l2p:" + safeString(entry.getKey()) + "=" + String.join(",", pins));
            }
        } catch (RuntimeException ignored) {
            entries.add("l2p:unavailable");
        }
        Collections.sort(entries);
        return String.join(";", entries);
    }

    private static String sourceBoundaryNetDigest(Design design, Cell sourceCell) {
        Set<String> logicalPins = new LinkedHashSet<>();
        try {
            logicalPins.addAll(sourceCell.getPinMappingsP2L().values());
        } catch (RuntimeException ignored) {
            // Fall through to the conservative common logical pins.
        }
        try {
            logicalPins.addAll(sourceCell.getPinMappingsL2P().keySet());
        } catch (RuntimeException ignored) {
            // Fall through to the conservative common logical pins.
        }
        logicalPins.addAll(List.of(
            "D",
            "C",
            "CLK",
            "CE",
            "R",
            "S",
            "CLR",
            "PRE",
            "SR",
            "Q",
            "O",
            "O5",
            "O6",
            "I0",
            "I1",
            "I2",
            "I3",
            "I4",
            "I5"
        ));
        List<String> entries = new ArrayList<>();
        for (String logicalPin : logicalPins) {
            if (logicalPin == null || logicalPin.isEmpty()) {
                continue;
            }
            entries.add(logicalPin + "=" + logicalPinNetName(design, sourceCell, logicalPin));
        }
        Collections.sort(entries);
        return String.join(";", entries);
    }

    private static String compatiblePlacementDigest(Design design, Cell sourceCell) {
        Map<SiteTypeEnum, Set<String>> placements;
        try {
            placements = compatiblePlacementsForPhysicalFamily(design, sourceCell);
        } catch (RuntimeException exc) {
            return "unavailable";
        }
        List<String> entries = new ArrayList<>();
        for (Map.Entry<SiteTypeEnum, Set<String>> entry : placements.entrySet()) {
            List<String> bels = new ArrayList<>(entry.getValue() == null ? Set.of() : entry.getValue());
            Collections.sort(bels);
            entries.add(
                (entry.getKey() == null ? "" : entry.getKey().name())
                    + "="
                    + String.join(",", bels)
            );
        }
        Collections.sort(entries);
        return String.join(";", entries);
    }

    private static Map<String, Object> emptyPlacementBucketSummary() {
        Map<String, Object> summary = new LinkedHashMap<>();
        summary.put("placement_bucket_counts", Map.of());
        summary.put("placement_failure_bucket_counts", Map.of());
        summary.put("placement_targets_considered", 0);
        summary.put("placement_targets_legal", 0);
        summary.put("placement_targets_rejected", 0);
        summary.put("placement_empty_site_legal_count", 0);
        summary.put("placement_occupied_site_legal_count", 0);
        summary.put("placement_failure_bucket_samples", List.of());
        return summary;
    }

    private static Map<String, Object> emptyPlacementTargetIndexCacheSummary() {
        Map<String, Object> summary = new LinkedHashMap<>();
        summary.put(
            "placement_index_cache_policy",
            "planning_pass_lazy_per_design_signature_v1"
        );
        summary.put("placement_index_cache_hits", 0);
        summary.put("placement_index_cache_misses", 0);
        summary.put("placement_index_cache_key_count", 0);
        summary.put("placement_index_cache_saved_build_count", 0);
        summary.put("placement_index_build_calls", 0);
        summary.put("placement_index_build_ms", 0.0);
        summary.put("placement_index_reused_by_tactic", Map.of());
        summary.put("placement_index_cache_hits_by_tactic", Map.of());
        summary.put("placement_index_cache_misses_by_tactic", Map.of());
        return summary;
    }

    private static Map<String, Object> emptyShortConeIndexedPlacementSummary() {
        Map<String, Object> summary = new LinkedHashMap<>();
        summary.put("short_cone_indexed_placement_enabled", true);
        summary.put("short_cone_cone_cell_placement_index_hits", 0);
        summary.put("short_cone_cone_cell_placement_index_misses", 0);
        summary.put("short_cone_cone_cell_placement_search_ms", 0.0);
        summary.put("short_cone_cone_cell_placement_targets_rejected", 0);
        summary.put("short_cone_cone_cell_fallback_search_used", false);
        return summary;
    }

    public static final class PlacementTargetIndexCache {
        private final PlacementTargetIndexCache previous;
        private final Map<String, FfPlacementTargetIndex> ffIndexes =
            new LinkedHashMap<>();
        private final Map<String, LutPlacementTargetIndex> lutIndexes =
            new LinkedHashMap<>();
        private final Map<String, Integer> hitsByTactic = new LinkedHashMap<>();
        private final Map<String, Integer> missesByTactic = new LinkedHashMap<>();
        private long buildNanos = 0L;
        private int hits = 0;
        private int misses = 0;

        private PlacementTargetIndexCache(PlacementTargetIndexCache previous) {
            this.previous = previous;
        }

        private FfPlacementTargetIndex ffForSource(
            Design design,
            Cell sourceCell,
            boolean onlyUseEmptySites
        ) {
            String key = placementIndexCacheKey(
                design,
                sourceCell,
                onlyUseEmptySites,
                "ff_driver_fanout_replication_v1"
            );
            if (key.isEmpty()) {
                return FfPlacementTargetIndex.buildForSource(
                    design,
                    sourceCell,
                    onlyUseEmptySites,
                    true,
                    "cache_key_unavailable",
                    false
                );
            }
            FfPlacementTargetIndex cached = ffIndexes.get(key);
            if (cached != null) {
                recordHit("ff_driver_fanout_replication_v1");
                return cached.asCacheHit();
            }
            recordMiss("ff_driver_fanout_replication_v1");
            FfPlacementTargetIndex built = FfPlacementTargetIndex.buildForSource(
                design,
                sourceCell,
                onlyUseEmptySites,
                false,
                key,
                false
            );
            ffIndexes.put(key, built);
            buildNanos += Math.max(0L, built.placementIndexBuildNanos());
            return built;
        }

        private LutPlacementTargetIndex lutForSource(
            Design design,
            Cell sourceCell,
            boolean onlyUseEmptySites
        ) {
            return lutForSource(
                design,
                sourceCell,
                onlyUseEmptySites,
                "lut_cell_replication_v1"
            );
        }

        private LutPlacementTargetIndex lutForSource(
            Design design,
            Cell sourceCell,
            boolean onlyUseEmptySites,
            String tactic
        ) {
            String normalizedTactic = tactic == null || tactic.isEmpty()
                ? "lut_cell_replication_v1"
                : tactic;
            String key = placementIndexCacheKey(
                design,
                sourceCell,
                onlyUseEmptySites,
                normalizedTactic
            );
            if (key.isEmpty()) {
                return LutPlacementTargetIndex.buildForSource(
                    design,
                    sourceCell,
                    onlyUseEmptySites,
                    true,
                    "cache_key_unavailable",
                    false
                );
            }
            LutPlacementTargetIndex cached = lutIndexes.get(key);
            if (cached != null) {
                recordHit(normalizedTactic);
                return cached.asCacheHit();
            }
            recordMiss(normalizedTactic);
            LutPlacementTargetIndex built = LutPlacementTargetIndex.buildForSource(
                design,
                sourceCell,
                onlyUseEmptySites,
                false,
                key,
                false
            );
            lutIndexes.put(key, built);
            buildNanos += Math.max(0L, built.placementIndexBuildNanos());
            return built;
        }

        private LutPlacementTargetIndex lutForSourceRegion(
            Design design,
            Cell sourceCell,
            boolean onlyUseEmptySites,
            String targetRegion,
            String tactic
        ) {
            if (targetRegion == null || targetRegion.isEmpty()) {
                return lutForSource(design, sourceCell, onlyUseEmptySites, tactic);
            }
            String normalizedTactic = tactic == null || tactic.isEmpty()
                ? "lut_cell_replication_v1"
                : tactic;
            String baseKey = placementIndexCacheKey(
                design,
                sourceCell,
                onlyUseEmptySites,
                normalizedTactic
            );
            String key = baseKey.isEmpty()
                ? ""
                : baseKey + "|target_region=" + safeString(targetRegion);
            if (key.isEmpty()) {
                return LutPlacementTargetIndex.buildForSourceRegion(
                    design,
                    sourceCell,
                    onlyUseEmptySites,
                    targetRegion,
                    true,
                    "cache_key_unavailable",
                    false
                );
            }
            LutPlacementTargetIndex cached = lutIndexes.get(key);
            if (cached != null) {
                recordHit(normalizedTactic);
                return cached.asCacheHit();
            }
            recordMiss(normalizedTactic);
            LutPlacementTargetIndex built = LutPlacementTargetIndex.buildForSourceRegion(
                design,
                sourceCell,
                onlyUseEmptySites,
                targetRegion,
                false,
                key,
                false
            );
            lutIndexes.put(key, built);
            buildNanos += Math.max(0L, built.placementIndexBuildNanos());
            return built;
        }

        private void recordHit(String tactic) {
            hits++;
            hitsByTactic.merge(tactic, 1, Integer::sum);
        }

        private void recordMiss(String tactic) {
            misses++;
            missesByTactic.merge(tactic, 1, Integer::sum);
        }

        public Map<String, Object> summary() {
            Map<String, Object> summary = emptyPlacementTargetIndexCacheSummary();
            summary.put("placement_index_cache_hits", hits);
            summary.put("placement_index_cache_misses", misses);
            summary.put("placement_index_cache_key_count", ffIndexes.size() + lutIndexes.size());
            summary.put("placement_index_cache_saved_build_count", hits);
            summary.put("placement_index_build_calls", misses);
            summary.put("placement_index_build_ms", roundedMetric(nanosToMillis(buildNanos)));
            summary.put("placement_index_reused_by_tactic", new LinkedHashMap<>(hitsByTactic));
            summary.put("placement_index_cache_hits_by_tactic", new LinkedHashMap<>(hitsByTactic));
            summary.put("placement_index_cache_misses_by_tactic", new LinkedHashMap<>(missesByTactic));
            return summary;
        }
    }

    public static final class ShortConeIndexedPlacementStats {
        private final ShortConeIndexedPlacementStats previous;
        private long searchNanos = 0L;
        private int indexHits = 0;
        private int indexMisses = 0;
        private int targetsRejected = 0;
        private boolean fallbackSearchUsed = false;

        private ShortConeIndexedPlacementStats(ShortConeIndexedPlacementStats previous) {
            this.previous = previous;
        }

        private void recordIndexAccess(LutPlacementTargetIndex placementIndex) {
            if (placementIndex == null) {
                indexMisses++;
                return;
            }
            if (placementIndex.placementIndexCacheHit()) {
                indexHits++;
            } else {
                indexMisses++;
            }
        }

        private void recordFallbackSearchUsed() {
            fallbackSearchUsed = true;
        }

        private void recordSearch(long startedNanos, int rejectedCount) {
            searchNanos += Math.max(0L, System.nanoTime() - startedNanos);
            targetsRejected += Math.max(0, rejectedCount);
        }

        public Map<String, Object> summary() {
            Map<String, Object> summary = emptyShortConeIndexedPlacementSummary();
            summary.put("short_cone_cone_cell_placement_index_hits", indexHits);
            summary.put("short_cone_cone_cell_placement_index_misses", indexMisses);
            summary.put(
                "short_cone_cone_cell_placement_search_ms",
                roundedMetric(nanosToMillis(searchNanos))
            );
            summary.put(
                "short_cone_cone_cell_placement_targets_rejected",
                targetsRejected
            );
            summary.put(
                "short_cone_cone_cell_fallback_search_used",
                fallbackSearchUsed
            );
            return summary;
        }
    }

    public static final class PlacementBucketCollector {
        private final PlacementBucketCollector previous;
        private final Map<String, Integer> bucketCounts = new LinkedHashMap<>();
        private final Map<String, Integer> failureBucketCounts = new LinkedHashMap<>();
        private final List<Map<String, Object>> rejectedSamples = new ArrayList<>();
        private int targetsConsidered = 0;
        private int targetsLegal = 0;
        private int targetsRejected = 0;
        private int emptySiteLegalCount = 0;
        private int occupiedSiteLegalCount = 0;

        private PlacementBucketCollector(PlacementBucketCollector previous) {
            this.previous = previous;
        }

        private void record(Map<String, Object> evidence) {
            if (evidence == null || evidence.isEmpty()) {
                return;
            }
            Map<String, Object> row = new LinkedHashMap<>(evidence);
            String bucket = String.valueOf(
                row.getOrDefault(
                    "placement_bucket",
                    PlacementTargetEvidence.UNKNOWN_OR_UNCLASSIFIED_FAILURE
                )
            );
            bucketCounts.merge(bucket, 1, Integer::sum);
            targetsConsidered++;
            boolean legal = PlacementTargetEvidence.isLegalBucket(bucket);
            if (legal) {
                targetsLegal++;
                if (PlacementTargetEvidence.EMPTY_SITE_LEGAL.equals(bucket)) {
                    emptySiteLegalCount++;
                } else if (PlacementTargetEvidence.OCCUPIED_SITE_LEGAL_BEL_AVAILABLE.equals(bucket)) {
                    occupiedSiteLegalCount++;
                }
            } else {
                targetsRejected++;
                failureBucketCounts.merge(bucket, 1, Integer::sum);
            }
            if (
                !legal
                    && rejectedSamples.size() < MAX_PLACEMENT_BUCKET_SAMPLES
            ) {
                Map<String, Object> sample = new LinkedHashMap<>();
                for (String key : List.of(
                    "placement_target_site",
                    "placement_target_bel",
                    "placement_site_type",
                    "placement_bucket",
                    "placement_rejection_detail",
                    "placement_bel_free",
                    "placement_bel_type_compatible",
                    "placement_required_site_wires",
                    "placement_conflicting_site_wires",
                    "placement_ff_control_set_compatible",
                    "placement_clock_region_compatible"
                )) {
                    if (row.containsKey(key)) {
                        sample.put(key, row.get(key));
                    }
                }
                rejectedSamples.add(sample);
            }
        }

        private void recordLightweight(
            String bucket,
            String site,
            String bel,
            String siteType,
            boolean siteOccupied,
            boolean belOccupied,
            boolean belFree,
            boolean belTypeCompatible,
            List<String> requiredSiteWires,
            List<String> conflictingSiteWires,
            boolean ffControlSetCompatible,
            boolean clockRegionCompatible,
            String detail
        ) {
            String normalizedBucket = bucket == null || bucket.isEmpty()
                ? PlacementTargetEvidence.UNKNOWN_OR_UNCLASSIFIED_FAILURE
                : bucket;
            bucketCounts.merge(normalizedBucket, 1, Integer::sum);
            targetsConsidered++;
            boolean legal = PlacementTargetEvidence.isLegalBucket(normalizedBucket);
            if (legal) {
                targetsLegal++;
                if (PlacementTargetEvidence.EMPTY_SITE_LEGAL.equals(normalizedBucket)) {
                    emptySiteLegalCount++;
                } else if (PlacementTargetEvidence.OCCUPIED_SITE_LEGAL_BEL_AVAILABLE.equals(normalizedBucket)) {
                    occupiedSiteLegalCount++;
                }
                return;
            }
            targetsRejected++;
            failureBucketCounts.merge(normalizedBucket, 1, Integer::sum);
            if (rejectedSamples.size() >= MAX_PLACEMENT_BUCKET_SAMPLES) {
                return;
            }
            Map<String, Object> sample = new LinkedHashMap<>();
            sample.put("placement_target_site", safeString(site));
            sample.put("placement_target_bel", safeString(bel));
            sample.put("placement_site_type", safeString(siteType));
            sample.put("placement_bucket", normalizedBucket);
            sample.put("placement_rejection_detail", safeString(detail));
            sample.put("placement_bel_free", belFree);
            sample.put("placement_bel_type_compatible", belTypeCompatible);
            sample.put("placement_required_site_wires",
                requiredSiteWires == null ? List.of() : uniqueStrings(requiredSiteWires));
            sample.put("placement_conflicting_site_wires",
                conflictingSiteWires == null ? List.of() : uniqueStrings(conflictingSiteWires));
            sample.put("placement_ff_control_set_compatible", ffControlSetCompatible);
            sample.put("placement_clock_region_compatible", clockRegionCompatible);
            sample.put("placement_site_occupied", siteOccupied);
            sample.put("placement_bel_occupied", belOccupied);
            sample.put("placement_evidence_materialization", "lightweight_bucket_sample");
            rejectedSamples.add(sample);
        }

        public Map<String, Object> summary() {
            Map<String, Object> summary = new LinkedHashMap<>();
            summary.put("placement_bucket_counts", new LinkedHashMap<>(bucketCounts));
            summary.put(
                "placement_failure_bucket_counts",
                new LinkedHashMap<>(failureBucketCounts)
            );
            summary.put("placement_targets_considered", targetsConsidered);
            summary.put("placement_targets_legal", targetsLegal);
            summary.put("placement_targets_rejected", targetsRejected);
            summary.put("placement_empty_site_legal_count", emptySiteLegalCount);
            summary.put("placement_occupied_site_legal_count", occupiedSiteLegalCount);
            summary.put(
                "placement_failure_bucket_samples",
                new ArrayList<>(rejectedSamples)
            );
            return summary;
        }

        private int targetsRejectedCount() {
            return targetsRejected;
        }
    }

    private static final class PlacementLegalityProof {
        private final boolean legal;
        private final String rejectionReason;
        private final String occupiedSiteStatus;
        private final boolean noExistingPlacedCellConflict;
        private final boolean requiredSiteWiresAvailable;
        private final String requiredSiteWireStatus;
        private final List<Map<String, Object>> requiredSiteWireEvidence;
        private final boolean ffControlSetCompatible;
        private final String ffControlSetStatus;
        private final List<Map<String, Object>> ffControlSetEvidence;

        private PlacementLegalityProof(
            boolean legal,
            String rejectionReason,
            String occupiedSiteStatus,
            boolean noExistingPlacedCellConflict,
            boolean requiredSiteWiresAvailable,
            String requiredSiteWireStatus,
            List<Map<String, Object>> requiredSiteWireEvidence,
            boolean ffControlSetCompatible,
            String ffControlSetStatus,
            List<Map<String, Object>> ffControlSetEvidence
        ) {
            this.legal = legal;
            this.rejectionReason = safeString(rejectionReason);
            this.occupiedSiteStatus = safeString(occupiedSiteStatus);
            this.noExistingPlacedCellConflict = noExistingPlacedCellConflict;
            this.requiredSiteWiresAvailable = requiredSiteWiresAvailable;
            this.requiredSiteWireStatus = safeString(requiredSiteWireStatus);
            this.requiredSiteWireEvidence = requiredSiteWireEvidence == null
                ? List.of()
                : requiredSiteWireEvidence;
            this.ffControlSetCompatible = ffControlSetCompatible;
            this.ffControlSetStatus = safeString(ffControlSetStatus);
            this.ffControlSetEvidence = ffControlSetEvidence == null
                ? List.of()
                : ffControlSetEvidence;
        }
    }

    private static final class PinAvailability {
        private final boolean compatible;
        private final String status;
        private final List<Map<String, Object>> evidence;

        private PinAvailability(
            boolean compatible,
            String status,
            List<Map<String, Object>> evidence
        ) {
            this.compatible = compatible;
            this.status = safeString(status);
            this.evidence = evidence == null ? List.of() : evidence;
        }
    }

    private static final class PinAvailabilitySummary {
        private final boolean compatible;
        private final String status;
        private final List<String> requiredSiteWires;
        private final List<String> conflictingSiteWires;

        private PinAvailabilitySummary(
            boolean compatible,
            String status,
            List<String> requiredSiteWires,
            List<String> conflictingSiteWires
        ) {
            this.compatible = compatible;
            this.status = safeString(status);
            this.requiredSiteWires = requiredSiteWires == null ? List.of() : requiredSiteWires;
            this.conflictingSiteWires =
                conflictingSiteWires == null ? List.of() : conflictingSiteWires;
        }

        private static PinAvailabilitySummary emptyCompatible(String status) {
            return new PinAvailabilitySummary(true, status, List.of(), List.of());
        }
    }

    private static final class PinCompatibility {
        private final boolean compatible;
        private final String siteWire;

        private PinCompatibility(boolean compatible, String siteWire) {
            this.compatible = compatible;
            this.siteWire = safeString(siteWire);
        }
    }

    private static final class PlacementBucketProbe {
        private final String site;
        private final String bel;
        private final String siteType;
        private final boolean siteOccupied;
        private final boolean belOccupied;
        private final boolean belFree;
        private final boolean belTypeCompatible;
        private final List<String> requiredSiteWires;
        private final List<String> conflictingSiteWires;
        private final boolean ffControlSetCompatible;
        private final boolean clockRegionCompatible;
        private final String bucket;
        private final String detail;

        private PlacementBucketProbe(
            String site,
            String bel,
            String siteType,
            boolean siteOccupied,
            boolean belOccupied,
            boolean belFree,
            boolean belTypeCompatible,
            List<String> requiredSiteWires,
            List<String> conflictingSiteWires,
            boolean ffControlSetCompatible,
            boolean clockRegionCompatible,
            String bucket,
            String detail
        ) {
            this.site = safeString(site);
            this.bel = safeString(bel);
            this.siteType = safeString(siteType);
            this.siteOccupied = siteOccupied;
            this.belOccupied = belOccupied;
            this.belFree = belFree;
            this.belTypeCompatible = belTypeCompatible;
            this.requiredSiteWires = requiredSiteWires == null
                ? List.of()
                : uniqueStrings(requiredSiteWires);
            this.conflictingSiteWires = conflictingSiteWires == null
                ? List.of()
                : uniqueStrings(conflictingSiteWires);
            this.ffControlSetCompatible = ffControlSetCompatible;
            this.clockRegionCompatible = clockRegionCompatible;
            this.bucket = bucket == null || bucket.isEmpty()
                ? PlacementTargetEvidence.UNKNOWN_OR_UNCLASSIFIED_FAILURE
                : bucket;
            this.detail = safeString(detail);
        }

        private boolean legalBucket() {
            return PlacementTargetEvidence.isLegalBucket(bucket);
        }
    }

    private static final class PinRequirement {
        private final String logicalPin;
        private final String physicalPin;
        private final boolean outputPin;
        private final boolean ffControlPin;
        private final boolean optionalIfMissing;

        private PinRequirement(
            String logicalPin,
            String physicalPin,
            boolean outputPin,
            boolean ffControlPin,
            boolean optionalIfMissing
        ) {
            this.logicalPin = safeString(logicalPin);
            this.physicalPin = safeString(physicalPin);
            this.outputPin = outputPin;
            this.ffControlPin = ffControlPin;
            this.optionalIfMissing = optionalIfMissing;
        }
    }

    private static final class PinCost {
        private final double cost;
        private final String status;
        private final List<Map<String, Object>> evidence;

        private PinCost(
            double cost,
            String status,
            List<Map<String, Object>> evidence
        ) {
            this.cost = bounded(cost);
            this.status = safeString(status);
            this.evidence = evidence == null ? List.of() : evidence;
        }

        private static PinCost notApplicable(String status) {
            return new PinCost(0.0, status, List.of());
        }
    }

    private static final class PlacementTargetDistance {
        private final PlacementTarget target;
        private final double distance;

        private PlacementTargetDistance(PlacementTarget target, double distance) {
            this.target = target;
            this.distance = distance;
        }
    }

    public static final class FfPlacementTargetIndex {
        private final Map<String, List<IndexedPlacementTarget>> targetsByRegion;
        private final String cacheKey;
        private final boolean cacheHit;
        private final long buildNanos;

        private FfPlacementTargetIndex(
            Map<String, List<IndexedPlacementTarget>> targetsByRegion,
            String cacheKey,
            boolean cacheHit,
            long buildNanos
        ) {
            this.targetsByRegion = targetsByRegion;
            this.cacheKey = safeString(cacheKey);
            this.cacheHit = cacheHit;
            this.buildNanos = Math.max(0L, buildNanos);
        }

        public static FfPlacementTargetIndex forSource(
            Design design,
            Cell sourceCell,
            boolean onlyUseEmptySites
        ) {
            PlacementTargetIndexCache cache = PLACEMENT_INDEX_CACHE.get();
            if (cache != null) {
                return cache.ffForSource(design, sourceCell, onlyUseEmptySites);
            }
            return buildForSource(
                design,
                sourceCell,
                onlyUseEmptySites,
                true,
                "cache_disabled",
                false
            );
        }

        private static FfPlacementTargetIndex buildForSource(
            Design design,
            Cell sourceCell,
            boolean onlyUseEmptySites,
            boolean excludeSourceSite,
            String cacheKey,
            boolean cacheHit
        ) {
            long startedNanos = System.nanoTime();
            Map<String, List<IndexedPlacementTarget>> byRegion = new LinkedHashMap<>();
            if (design == null || sourceCell == null) {
                return new FfPlacementTargetIndex(
                    byRegion,
                    cacheKey,
                    cacheHit,
                    System.nanoTime() - startedNanos
                );
            }
            String sourceSiteName = sourceSiteName(sourceCell);
            String excludedSiteName = excludeSourceSite ? sourceSiteName : "";
            Map<SiteTypeEnum, Set<String>> placements =
                compatiblePlacementsForPhysicalFamily(design, sourceCell);
            for (Site candidateSite : design.getDevice().getAllSites()) {
                if (
                    candidateSite == null
                        || sameSiteName(candidateSite.getName(), excludedSiteName)
                ) {
                    continue;
                }
                boolean sourceSiteCandidate = sameSiteName(candidateSite.getName(), sourceSiteName);
                Set<String> belNames = placements.get(candidateSite.getSiteTypeEnum());
                if (belNames == null || belNames.isEmpty()) {
                    continue;
                }
                String region = siteClockRegion(candidateSite);
                if (region.isEmpty()) {
                    continue;
                }
                for (String belName : belNames) {
                    PlacementTarget target = legalPlacementTargetWithEvidenceOrRecordFailure(
                        design,
                        sourceCell,
                        new PlacementTarget(
                            "replica_0",
                            candidateSite.getName(),
                            belName
                        ),
                        onlyUseEmptySites,
                        !sourceSiteCandidate
                    );
                    if (target == null) {
                        continue;
                    }
                    byRegion.computeIfAbsent(region, ignored -> new ArrayList<>()).add(
                        new IndexedPlacementTarget(
                            candidateSite.getName(),
                            belName,
                            candidateSite.getInstanceX(),
                            candidateSite.getInstanceY(),
                            target.belLocalPlacementQualityScore,
                            compactPlacementIndexEvidence(target)
                        )
                    );
                }
            }
            return new FfPlacementTargetIndex(
                byRegion,
                cacheKey,
                cacheHit,
                System.nanoTime() - startedNanos
            );
        }

        private FfPlacementTargetIndex asCacheHit() {
            return new FfPlacementTargetIndex(targetsByRegion, cacheKey, true, 0L);
        }

        public int targetCount() {
            int count = 0;
            for (List<IndexedPlacementTarget> targets : targetsByRegion.values()) {
                count += targets.size();
            }
            return count;
        }

        public int targetCountExcluding(String excludedSiteName) {
            int count = 0;
            for (List<IndexedPlacementTarget> targets : targetsByRegion.values()) {
                for (IndexedPlacementTarget target : targets) {
                    if (!sameSiteName(target.site, excludedSiteName)) {
                        count++;
                    }
                }
            }
            return count;
        }

        public int regionCount() {
            return targetsByRegion.size();
        }

        public boolean placementIndexCacheHit() {
            return cacheHit;
        }

        public String placementIndexCacheKey() {
            return cacheKey;
        }

        public long placementIndexBuildNanos() {
            return buildNanos;
        }

        public List<PlacementTarget> nearestTargets(
            String targetRegion,
            SiteCentroid centroid,
            String replicaId,
            int maxTargets
        ) {
            return nearestTargets(targetRegion, centroid, replicaId, "", maxTargets);
        }

        public List<PlacementTarget> nearestTargets(
            String targetRegion,
            SiteCentroid centroid,
            String replicaId,
            String excludedSiteName,
            int maxTargets
        ) {
            if (targetRegion == null || targetRegion.isEmpty() || maxTargets <= 0) {
                return List.of();
            }
            List<IndexedPlacementTarget> indexedTargets = targetsByRegion.get(targetRegion);
            if (indexedTargets == null || indexedTargets.isEmpty()) {
                return List.of();
            }
            List<IndexedPlacementTargetDistance> best = new ArrayList<>();
            for (IndexedPlacementTarget indexedTarget : indexedTargets) {
                if (sameSiteName(indexedTarget.site, excludedSiteName)) {
                    continue;
                }
                double distance = centroid.hasValue()
                    ? centroid.distanceTo(indexedTarget.x, indexedTarget.y)
                    : 0.0;
                addIndexedPlacementCandidate(best, indexedTarget, distance, maxTargets);
            }
            List<PlacementTarget> targets = new ArrayList<>();
            for (IndexedPlacementTargetDistance item : best) {
                targets.add(item.target.toPlacementTarget(replicaId));
            }
            return targets;
        }

        private static void addIndexedPlacementCandidate(
            List<IndexedPlacementTargetDistance> best,
            IndexedPlacementTarget target,
            double distance,
            int maxTargets
        ) {
            IndexedPlacementTargetDistance item =
                new IndexedPlacementTargetDistance(target, distance);
            int insertAt = 0;
            while (insertAt < best.size() && best.get(insertAt).compareTo(item) <= 0) {
                insertAt++;
            }
            if (insertAt >= maxTargets) {
                return;
            }
            best.add(insertAt, item);
            if (best.size() > maxTargets) {
                best.remove(best.size() - 1);
            }
        }
    }

    public static final class LutPlacementTargetIndex {
        private final Map<String, List<IndexedPlacementTarget>> targetsByRegion;
        private final String cacheKey;
        private final boolean cacheHit;
        private final long buildNanos;

        private LutPlacementTargetIndex(
            Map<String, List<IndexedPlacementTarget>> targetsByRegion,
            String cacheKey,
            boolean cacheHit,
            long buildNanos
        ) {
            this.targetsByRegion = targetsByRegion;
            this.cacheKey = safeString(cacheKey);
            this.cacheHit = cacheHit;
            this.buildNanos = Math.max(0L, buildNanos);
        }

        public static LutPlacementTargetIndex forSource(
            Design design,
            Cell sourceCell,
            boolean onlyUseEmptySites
        ) {
            return forSource(
                design,
                sourceCell,
                onlyUseEmptySites,
                "lut_cell_replication_v1"
            );
        }

        public static LutPlacementTargetIndex forSource(
            Design design,
            Cell sourceCell,
            boolean onlyUseEmptySites,
            String tactic
        ) {
            PlacementTargetIndexCache cache = PLACEMENT_INDEX_CACHE.get();
            if (cache != null) {
                return cache.lutForSource(design, sourceCell, onlyUseEmptySites, tactic);
            }
            return buildForSource(
                design,
                sourceCell,
                onlyUseEmptySites,
                true,
                "cache_disabled",
                false
            );
        }

        public static LutPlacementTargetIndex forSourceRegion(
            Design design,
            Cell sourceCell,
            boolean onlyUseEmptySites,
            String targetRegion,
            String tactic
        ) {
            PlacementTargetIndexCache cache = PLACEMENT_INDEX_CACHE.get();
            if (cache != null) {
                return cache.lutForSourceRegion(
                    design,
                    sourceCell,
                    onlyUseEmptySites,
                    targetRegion,
                    tactic
                );
            }
            return buildForSourceRegion(
                design,
                sourceCell,
                onlyUseEmptySites,
                targetRegion,
                true,
                "cache_disabled",
                false
            );
        }

        private static LutPlacementTargetIndex buildForSource(
            Design design,
            Cell sourceCell,
            boolean onlyUseEmptySites,
            boolean excludeSourceSite,
            String cacheKey,
            boolean cacheHit
        ) {
            return buildForSourceRegion(
                design,
                sourceCell,
                onlyUseEmptySites,
                "",
                excludeSourceSite,
                cacheKey,
                cacheHit
            );
        }

        private static LutPlacementTargetIndex buildForSourceRegion(
            Design design,
            Cell sourceCell,
            boolean onlyUseEmptySites,
            String requiredRegion,
            boolean excludeSourceSite,
            String cacheKey,
            boolean cacheHit
        ) {
            long startedNanos = System.nanoTime();
            Map<String, List<IndexedPlacementTarget>> byRegion = new LinkedHashMap<>();
            if (design == null || sourceCell == null) {
                return new LutPlacementTargetIndex(
                    byRegion,
                    cacheKey,
                    cacheHit,
                    System.nanoTime() - startedNanos
                );
            }
            String sourceSiteName = sourceSiteName(sourceCell);
            String excludedSiteName = excludeSourceSite ? sourceSiteName : "";
            Set<String> seenPlacementKeys = new LinkedHashSet<>();
            Map<SiteTypeEnum, Set<String>> placements =
                compatiblePlacementsForPhysicalFamily(design, sourceCell);
            for (Site candidateSite : design.getDevice().getAllSites()) {
                if (
                    candidateSite == null
                        || sameSiteName(candidateSite.getName(), excludedSiteName)
                ) {
                    continue;
                }
                boolean sourceSiteCandidate = sameSiteName(candidateSite.getName(), sourceSiteName);
                Set<String> belNames = placements.get(candidateSite.getSiteTypeEnum());
                if (belNames == null || belNames.isEmpty()) {
                    continue;
                }
                String region = siteClockRegion(candidateSite);
                if (region.isEmpty()) {
                    continue;
                }
                if (
                    requiredRegion != null
                        && !requiredRegion.isEmpty()
                        && !requiredRegion.equals(region)
                ) {
                    continue;
                }
                for (String belName : belNames) {
                    PlacementTarget target = legalPlacementTargetWithEvidenceOrRecordFailure(
                        design,
                        sourceCell,
                        new PlacementTarget(
                            "replica_0",
                            candidateSite.getName(),
                            belName
                        ),
                        onlyUseEmptySites,
                        !sourceSiteCandidate,
                        false
                    );
                    if (target == null) {
                        continue;
                    }
                    if (!lutBelSupportsSourcePinMappings(design, sourceCell, target)) {
                        if (!sourceSiteCandidate) {
                            recordPlacementTargetFailure(
                                target,
                                PlacementTargetEvidence.INCOMPATIBLE_BEL_TYPE,
                                "LUT target BEL does not support source physical pin mapping"
                            );
                        }
                        continue;
                    }
                    if (!lutOutputSitePinAvailable(design, sourceCell, target)) {
                        if (!sourceSiteCandidate) {
                            recordPlacementTargetFailure(
                                target,
                                PlacementTargetEvidence.SITE_WIRE_UNAVAILABLE,
                                "LUT target output site pin is unavailable"
                            );
                        }
                        continue;
                    }
                    if (!seenPlacementKeys.add(target.placementKey())) {
                        continue;
                    }
                    if (!sourceSiteCandidate) {
                        recordPlacementTargetEvidence(target);
                    }
                    byRegion.computeIfAbsent(region, ignored -> new ArrayList<>()).add(
                        new IndexedPlacementTarget(
                            candidateSite.getName(),
                            belName,
                            candidateSite.getInstanceX(),
                            candidateSite.getInstanceY(),
                            target.belLocalPlacementQualityScore,
                            compactPlacementIndexEvidence(target)
                        )
                    );
                }
            }
            return new LutPlacementTargetIndex(
                byRegion,
                cacheKey,
                cacheHit,
                System.nanoTime() - startedNanos
            );
        }

        private LutPlacementTargetIndex asCacheHit() {
            return new LutPlacementTargetIndex(targetsByRegion, cacheKey, true, 0L);
        }

        public int targetCount() {
            int count = 0;
            for (List<IndexedPlacementTarget> targets : targetsByRegion.values()) {
                count += targets.size();
            }
            return count;
        }

        public int targetCountExcluding(String excludedSiteName) {
            int count = 0;
            for (List<IndexedPlacementTarget> targets : targetsByRegion.values()) {
                for (IndexedPlacementTarget target : targets) {
                    if (!sameSiteName(target.site, excludedSiteName)) {
                        count++;
                    }
                }
            }
            return count;
        }

        public int regionCount() {
            return targetsByRegion.size();
        }

        public boolean placementIndexCacheHit() {
            return cacheHit;
        }

        public String placementIndexCacheKey() {
            return cacheKey;
        }

        public long placementIndexBuildNanos() {
            return buildNanos;
        }

        public List<PlacementTarget> nearestTargets(
            String targetRegion,
            SiteCentroid centroid,
            String replicaId,
            int maxTargets
        ) {
            return nearestTargets(targetRegion, centroid, replicaId, "", maxTargets);
        }

        public List<PlacementTarget> nearestTargets(
            String targetRegion,
            SiteCentroid centroid,
            String replicaId,
            String excludedSiteName,
            int maxTargets
        ) {
            if (targetRegion == null || targetRegion.isEmpty() || maxTargets <= 0) {
                return List.of();
            }
            List<IndexedPlacementTarget> indexedTargets = targetsByRegion.get(targetRegion);
            if (indexedTargets == null || indexedTargets.isEmpty()) {
                return List.of();
            }
            List<IndexedPlacementTargetDistance> best = new ArrayList<>();
            for (IndexedPlacementTarget indexedTarget : indexedTargets) {
                if (sameSiteName(indexedTarget.site, excludedSiteName)) {
                    continue;
                }
                double distance = centroid != null && centroid.hasValue()
                    ? centroid.distanceTo(indexedTarget.x, indexedTarget.y)
                    : 0.0;
                addIndexedPlacementCandidate(best, indexedTarget, distance, maxTargets);
            }
            List<PlacementTarget> targets = new ArrayList<>();
            for (IndexedPlacementTargetDistance item : best) {
                targets.add(item.target.toPlacementTarget(replicaId));
            }
            return targets;
        }

        private static void addIndexedPlacementCandidate(
            List<IndexedPlacementTargetDistance> best,
            IndexedPlacementTarget target,
            double distance,
            int maxTargets
        ) {
            IndexedPlacementTargetDistance item =
                new IndexedPlacementTargetDistance(target, distance);
            int insertAt = 0;
            while (insertAt < best.size() && best.get(insertAt).compareTo(item) <= 0) {
                insertAt++;
            }
            if (insertAt >= maxTargets) {
                return;
            }
            best.add(insertAt, item);
            if (best.size() > maxTargets) {
                best.remove(best.size() - 1);
            }
        }
    }

    private static final class IndexedPlacementTarget {
        private final String site;
        private final String bel;
        private final int x;
        private final int y;
        private final Double belLocalPlacementQualityScore;
        private final Map<String, Object> belLocalPlacementQualityEvidence;

        private IndexedPlacementTarget(
            String site,
            String bel,
            int x,
            int y,
            Double belLocalPlacementQualityScore,
            Map<String, Object> belLocalPlacementQualityEvidence
        ) {
            this.site = site;
            this.bel = bel;
            this.x = x;
            this.y = y;
            this.belLocalPlacementQualityScore = belLocalPlacementQualityScore;
            this.belLocalPlacementQualityEvidence =
                belLocalPlacementQualityEvidence == null
                    ? Map.of()
                    : new LinkedHashMap<>(belLocalPlacementQualityEvidence);
        }

        private PlacementTarget toPlacementTarget(String replicaId) {
            return new PlacementTarget(
                replicaId,
                site,
                bel,
                "",
                "",
                "",
                belLocalPlacementQualityScore,
                belLocalPlacementQualityEvidence
            );
        }

        private String placementKey() {
            return site + "/" + bel;
        }

        private double belLocalPlacementQualityScore() {
            return belLocalPlacementQualityScore == null
                ? 1.0
                : belLocalPlacementQualityScore;
        }
    }

    private static final class IndexedPlacementTargetDistance
        implements Comparable<IndexedPlacementTargetDistance> {
        private final IndexedPlacementTarget target;
        private final double distance;

        private IndexedPlacementTargetDistance(
            IndexedPlacementTarget target,
            double distance
        ) {
            this.target = target;
            this.distance = distance;
        }

        @Override
        public int compareTo(IndexedPlacementTargetDistance other) {
            int distanceCompare = Double.compare(distance, other.distance);
            if (distanceCompare != 0) {
                return distanceCompare;
            }
            int qualityCompare = Double.compare(
                other.target.belLocalPlacementQualityScore(),
                target.belLocalPlacementQualityScore()
            );
            if (qualityCompare != 0) {
                return qualityCompare;
            }
            return target.placementKey().compareTo(other.target.placementKey());
        }
    }

    public static final class SitePoint {
        public final double x;
        public final double y;
        private final boolean valid;

        private SitePoint(double x, double y, boolean valid) {
            this.x = x;
            this.y = y;
            this.valid = valid;
        }

        public static SitePoint empty() {
            return new SitePoint(0.0, 0.0, false);
        }

        public static SitePoint fromCell(Cell cell) {
            Site site = cell == null ? null : cell.getSite();
            return fromSite(site);
        }

        public static SitePoint fromTarget(Design design, PlacementTarget target) {
            Site site = target == null ? null : target.resolveSite(design);
            return fromSite(site);
        }

        public static SitePoint fromEvidence(SinkSiteEvidence evidence) {
            return evidence == null || !evidence.hasCoordinates()
                ? empty()
                : new SitePoint(evidence.siteX, evidence.siteY, true);
        }

        public static SitePoint fromSitePin(SitePinInst pin) {
            if (pin == null || pin.getSiteInst() == null) {
                return empty();
            }
            return fromSite(pin.getSiteInst().getSite());
        }

        public static SitePoint fromSite(Site site) {
            return site == null
                ? empty()
                : new SitePoint(site.getInstanceX(), site.getInstanceY(), true);
        }

        public boolean hasValue() {
            return valid;
        }

        public double distanceTo(SitePoint other) {
            return other == null || !other.hasValue()
                ? 0.0
                : distanceTo(other.x, other.y);
        }

        public double distanceTo(double otherX, double otherY) {
            if (!valid) {
                return 0.0;
            }
            return Math.abs(x - otherX) + Math.abs(y - otherY);
        }
    }

    public static final class SiteCentroid {
        public final double x;
        public final double y;
        private final boolean valid;

        public SiteCentroid(double x, double y) {
            this.x = x;
            this.y = y;
            this.valid = true;
        }

        private SiteCentroid(double x, double y, boolean valid) {
            this.x = x;
            this.y = y;
            this.valid = valid;
        }

        public static SiteCentroid empty() {
            return new SiteCentroid(0.0, 0.0, false);
        }

        public boolean hasValue() {
            return valid;
        }

        public double distanceTo(SiteCentroid other) {
            return other == null || !other.hasValue()
                ? 0.0
                : distanceTo(other.x, other.y);
        }

        public double distanceTo(SitePoint other) {
            return other == null || !other.hasValue()
                ? 0.0
                : distanceTo(other.x, other.y);
        }

        public double distanceTo(double otherX, double otherY) {
            if (!valid) {
                return 0.0;
            }
            return Math.abs(x - otherX) + Math.abs(y - otherY);
        }
    }
}
