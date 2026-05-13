package com.fpl26.rw.edit;

import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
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
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static com.fpl26.rw.edit.BoundaryEvidence.pinLooksLikeOutputDriver;

public final class PlacementSearch {
    private PlacementSearch() {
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
            : placementIndex.nearestTargets(targetRegion, centroid, replicaId, maxTargets);
        for (PlacementTarget target : regionTargets) {
            addUniquePlacementTarget(targets, target, maxTargets);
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
                continue;
            }
            for (String belName : belNames) {
                PlacementTarget target = new PlacementTarget(replicaId, candidateSite.getName(), belName);
                if (!target.isUsableFor(design, onlyUseEmptySites)) {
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
            : placementIndex.nearestTargets(targetRegion, centroid, replicaId, maxTargets);
        for (PlacementTarget target : regionTargets) {
            addUniquePlacementTarget(targets, target.forSourceCell(sourceCell.getName()), maxTargets);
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
        int rootIndex = coneRootCellIndex(coneCells, rootCell);
        List<List<List<PlacementTarget>>> targetsByReplicaCell = new ArrayList<>();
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
        if (
            (targetRegion != null && !targetRegion.isEmpty())
                || (centroid != null && centroid.hasValue())
        ) {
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
                    for (String belName : compatibleBels) {
                        PlacementTarget target = new PlacementTarget(replicaId, candidateSite.getName(), belName);
                        if (
                            !reservedPlacements.contains(target.placementKey())
                                && target.isUsableFor(design, onlyUseEmptySites)
                                && (
                                    !requireLutOutputSitePinAvailable
                                        || (
                                            lutBelSupportsSourcePinMappings(design, sourceCell, target)
                                                && lutOutputSitePinAvailable(design, sourceCell, target)
                                        )
                                )
                        ) {
                            return target;
                        }
                    }
                }
            }
        }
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
        if (siteInst == null) {
            return true;
        }
        boolean checkedOutputBelPin = false;
        for (String physicalOutputPin : lutPhysicalOutputPinCandidates(sourceCell)) {
            BELPin belPin = targetBelPin(site, bel, physicalOutputPin);
            if (belPin == null) {
                continue;
            }
            checkedOutputBelPin = true;
            if (!siteWireAvailable(siteInst, belPin.getSiteWireName())) {
                return false;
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
                continue;
            }
            for (String belName : belNames) {
                PlacementTarget target = new PlacementTarget(replicaId, candidateSite.getName(), belName);
                if (
                    !target.isUsableFor(design, onlyUseEmptySites)
                        || !lutBelSupportsSourcePinMappings(design, sourceCell, target)
                        || !lutOutputSitePinAvailable(design, sourceCell, target)
                ) {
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

        private FfPlacementTargetIndex(
            Map<String, List<IndexedPlacementTarget>> targetsByRegion
        ) {
            this.targetsByRegion = targetsByRegion;
        }

        public static FfPlacementTargetIndex forSource(
            Design design,
            Cell sourceCell,
            boolean onlyUseEmptySites
        ) {
            Map<String, List<IndexedPlacementTarget>> byRegion = new LinkedHashMap<>();
            if (design == null || sourceCell == null) {
                return new FfPlacementTargetIndex(byRegion);
            }
            Site sourceSite = sourceCell.getSite();
            Map<SiteTypeEnum, Set<String>> placements =
                compatiblePlacementsForPhysicalFamily(design, sourceCell);
            for (Site candidateSite : design.getDevice().getAllSites()) {
                if (candidateSite == null || candidateSite.equals(sourceSite)) {
                    continue;
                }
                Set<String> belNames = placements.get(candidateSite.getSiteTypeEnum());
                if (belNames == null || belNames.isEmpty()) {
                    continue;
                }
                String region = siteClockRegion(candidateSite);
                if (region.isEmpty()) {
                    continue;
                }
                for (String belName : belNames) {
                    PlacementTarget target = new PlacementTarget(
                        "replica_0",
                        candidateSite.getName(),
                        belName
                    );
                    if (!target.isUsableFor(design, onlyUseEmptySites)) {
                        continue;
                    }
                    byRegion.computeIfAbsent(region, ignored -> new ArrayList<>()).add(
                        new IndexedPlacementTarget(
                            candidateSite.getName(),
                            belName,
                            candidateSite.getInstanceX(),
                            candidateSite.getInstanceY()
                        )
                    );
                }
            }
            return new FfPlacementTargetIndex(byRegion);
        }

        public int targetCount() {
            int count = 0;
            for (List<IndexedPlacementTarget> targets : targetsByRegion.values()) {
                count += targets.size();
            }
            return count;
        }

        public List<PlacementTarget> nearestTargets(
            String targetRegion,
            SiteCentroid centroid,
            String replicaId,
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

        private LutPlacementTargetIndex(
            Map<String, List<IndexedPlacementTarget>> targetsByRegion
        ) {
            this.targetsByRegion = targetsByRegion;
        }

        public static LutPlacementTargetIndex forSource(
            Design design,
            Cell sourceCell,
            boolean onlyUseEmptySites
        ) {
            Map<String, List<IndexedPlacementTarget>> byRegion = new LinkedHashMap<>();
            if (design == null || sourceCell == null) {
                return new LutPlacementTargetIndex(byRegion);
            }
            Site sourceSite = sourceCell.getSite();
            Set<String> seenPlacementKeys = new LinkedHashSet<>();
            Map<SiteTypeEnum, Set<String>> placements =
                compatiblePlacementsForPhysicalFamily(design, sourceCell);
            for (Site candidateSite : design.getDevice().getAllSites()) {
                if (candidateSite == null || candidateSite.equals(sourceSite)) {
                    continue;
                }
                Set<String> belNames = placements.get(candidateSite.getSiteTypeEnum());
                if (belNames == null || belNames.isEmpty()) {
                    continue;
                }
                String region = siteClockRegion(candidateSite);
                if (region.isEmpty()) {
                    continue;
                }
                for (String belName : belNames) {
                    PlacementTarget target = new PlacementTarget(
                        "replica_0",
                        candidateSite.getName(),
                        belName
                    );
                    if (!target.isUsableFor(design, onlyUseEmptySites)) {
                        continue;
                    }
                    if (!lutBelSupportsSourcePinMappings(design, sourceCell, target)) {
                        continue;
                    }
                    if (!lutOutputSitePinAvailable(design, sourceCell, target)) {
                        continue;
                    }
                    if (!seenPlacementKeys.add(target.placementKey())) {
                        continue;
                    }
                    byRegion.computeIfAbsent(region, ignored -> new ArrayList<>()).add(
                        new IndexedPlacementTarget(
                            candidateSite.getName(),
                            belName,
                            candidateSite.getInstanceX(),
                            candidateSite.getInstanceY()
                        )
                    );
                }
            }
            return new LutPlacementTargetIndex(byRegion);
        }

        public int targetCount() {
            int count = 0;
            for (List<IndexedPlacementTarget> targets : targetsByRegion.values()) {
                count += targets.size();
            }
            return count;
        }

        public int regionCount() {
            return targetsByRegion.size();
        }

        public List<PlacementTarget> nearestTargets(
            String targetRegion,
            SiteCentroid centroid,
            String replicaId,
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

        private IndexedPlacementTarget(String site, String bel, int x, int y) {
            this.site = site;
            this.bel = bel;
            this.x = x;
            this.y = y;
        }

        private PlacementTarget toPlacementTarget(String replicaId) {
            return new PlacementTarget(replicaId, site, bel);
        }

        private String placementKey() {
            return site + "/" + bel;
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
