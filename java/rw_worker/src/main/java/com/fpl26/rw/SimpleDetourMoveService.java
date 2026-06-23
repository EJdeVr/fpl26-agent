package com.fpl26.rw;

import com.fpl26.rw.edit.EditJson;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.DesignTools;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.BEL;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.SitePIP;
import com.xilinx.rapidwright.device.SiteTypeEnum;
import com.xilinx.rapidwright.edif.EDIFHierCellInst;
import com.xilinx.rapidwright.edif.EDIFHierPortInst;

import java.io.IOException;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

final class SimpleDetourMoveService {
    private static final int DEFAULT_MAX_PATHS_PER_GROUP = 8;
    private static final int DEFAULT_MAX_CANDIDATES = 8;
    private static final int DEFAULT_MAX_MOVES_TO_APPLY = 8;
    private static final int DEFAULT_MAX_IMPACTED_NETS_PER_CELL = 16;
    private static final int DEFAULT_MAX_TOTAL_IMPACTED_NETS = 128;
    private static final int DEFAULT_MAX_NET_LOADS = 128;
    private static final double DEFAULT_MIN_DETOUR_RATIO = 1.0;
    private static final String MOVE_TYPE_ENDPOINT = "branch_endpoint_lut";
    private static final String MOVE_TYPE_INTERMEDIATE = "intermediate_path_lut";
    private static final int BUCKET_CAP = 2;
    private static final int MAX_INTERMEDIATE_OPTIONS_PER_SEED = 2;

    private static final List<ProfileParams> PROFILES = List.of(
        new ProfileParams("tight_local", 6, 4.0, 1.5, 4.0, 6.0, 4.0, 0.50, 4.0),
        new ProfileParams("balanced_local", 10, 4.0, 1.0, 3.0, 4.5, 8.0, 0.75, 8.0),
        new ProfileParams("detour_aggressive", 14, 4.0, 0.75, 2.0, 3.0, 12.0, 1.00, 12.0),
        new ProfileParams("incident_safe", 10, 3.0, 2.0, 5.0, 5.5, 4.0, 0.40, 4.0)
    );

    private final DcpStore dcpStore;

    SimpleDetourMoveService(DcpStore dcpStore) {
        this.dcpStore = dcpStore;
    }

    String detourMoveOpportunities(String paramsJson) {
        Map<String, Object> params = parseObject(paramsJson, "detour move opportunity params");
        OpportunityRequest request = OpportunityRequest.from(params);
        List<CandidateOpportunity> opportunities = buildOpportunities(
            dcpStore.requireCurrentDesign(),
            objectField(params, "feature_snapshot"),
            request
        );
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("group_ids", request.groupIds);
        response.put("min_detour_ratio", request.minDetourRatio);
        response.put("max_paths_per_group", request.maxPathsPerGroup);
        response.put("profiles", profileIntents());
        List<Map<String, Object>> candidateJson = new ArrayList<>();
        for (CandidateOpportunity opportunity : opportunities) {
            candidateJson.add(opportunity.toJsonMap());
        }
        response.put("candidates", candidateJson);
        if (opportunities.isEmpty()) {
            response.put(
                "not_applicable_summary",
                Map.of("message", "no detour move candidates survived lazy filters")
            );
        }
        return unwrap(EditJson.jsonValue(response, false));
    }

    String applyDetourMoveSelection(String paramsJson) throws IOException {
        Design design = dcpStore.requireCurrentDesign();
        Map<String, Object> params = parseObject(paramsJson, "detour move selection params");
        OpportunityRequest request = OpportunityRequest.from(params);
        String candidateDcpPath = stringField(params, "candidate_dcp_path");
        List<Map<String, Object>> selectedMoves = mapList(params.get("selected_moves"));
        int maxMovesToApply = intField(params, "max_moves_to_apply", DEFAULT_MAX_MOVES_TO_APPLY);
        if (selectedMoves.isEmpty()) {
            throw new IllegalArgumentException("detour move selection requires selected_moves");
        }
        if (maxMovesToApply < 1 || selectedMoves.size() > maxMovesToApply) {
            throw new IllegalArgumentException("selected detour moves exceed max_moves_to_apply");
        }

        List<CandidateOpportunity> opportunities = buildOpportunities(
            design,
            objectField(params, "feature_snapshot"),
            request
        );
        Map<String, MoveOption> availableMoves = new LinkedHashMap<>();
        for (CandidateOpportunity opportunity : opportunities) {
            for (MoveOption option : opportunity.moveOptions) {
                availableMoves.put(option.moveId, option);
            }
        }

        LinkedHashMap<String, SelectedMove> selectedPlans = new LinkedHashMap<>();
        List<MovePlan> selectedBestPlans = new ArrayList<>();
        for (Map<String, Object> selected : selectedMoves) {
            String moveId = stringField(selected, "move_id");
            String profileName = stringField(selected, "profile");
            MoveOption option = availableMoves.get(moveId);
            if (option == null) {
                throw new IllegalArgumentException("selected detour move_id not available: " + moveId);
            }
            List<ProfileAttempt> profileAttempts = orderedProfileAttempts(option, profileName);
            ProfileEvaluation representative = firstAvailableEvaluation(profileAttempts);
            if (representative == null || representative.bestPlan == null) {
                throw new IllegalArgumentException(
                    "selected detour move has no available profile candidates for " + moveId
                );
            }
            MovePlan plan = representative.bestPlan;
            if (selectedPlans.containsKey(plan.cell.getName())) {
                throw new IllegalArgumentException("selected detour moves include duplicate cell");
            }
            selectedPlans.put(plan.cell.getName(), new SelectedMove(option, profileName, profileAttempts));
            selectedBestPlans.add(plan);
        }

        LinkedHashSet<String> impactedNetNames = impactedNetNames(selectedBestPlans);
        if (impactedNetNames.size() > request.maxTotalImpactedNets) {
            throw new IllegalArgumentException(
                "detour move impacted net cap exceeded: " + impactedNetNames.size()
            );
        }
        validateSelectedMoves(selectedBestPlans);
        List<AppliedMove> appliedMoves = applySelections(selectedPlans.values());

        DcpStore.CheckpointState candidate = dcpStore.writeCurrent(Path.of(candidateDcpPath));
        List<Map<String, Object>> moved = new ArrayList<>();
        LinkedHashSet<String> usedTargets = new LinkedHashSet<>();
        for (AppliedMove applied : appliedMoves) {
            moved.add(applied.toJsonMap());
            usedTargets.add(applied.plan.targetSite.getName());
        }
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("status", "ok");
        response.put("schema_version", 1);
        response.put("kind", "choose_detour_move_v2");
        response.put("recipe", "detour_move_v2_selection");
        response.put("selected_moves", selectedMoves);
        response.put("moved_cells", moved);
        response.put("profile_fallback_summary", profileFallbackSummary(appliedMoves));
        response.put("impacted_nets", new ArrayList<>(impactedNetNames));
        response.put("ripup_nets", new ArrayList<>(impactedNetNames));
        response.put("counts", Map.of(
            "moved_cells", selectedPlans.size(),
            "impacted_nets", impactedNetNames.size(),
            "unique_target_sites", usedTargets.size()
        ));
        response.put("candidate_checkpoint", parseObject("{" + candidate.toJsonFields() + "}", "candidate"));
        response.put("candidate_dcp_path", candidate.path());
        return unwrap(EditJson.jsonValue(response, false));
    }

    private List<CandidateOpportunity> buildOpportunities(
        Design design,
        Map<String, Object> featureSnapshot,
        OpportunityRequest request
    ) {
        List<Map<String, Object>> groups = targetGroups(featureSnapshot, request.groupIds);
        List<CandidateOpportunity> opportunities = new ArrayList<>();
        int candidateIndex = 0;
        int groupOrder = 0;
        for (Map<String, Object> group : groups) {
            String groupId = stringField(group, "candidate_group_id");
            List<Map<String, Object>> paths = mapList(group.get("covered_seed_paths"));
            List<Map<String, Object>> branches = mapList(group.get("route_branches"));
            if (paths.isEmpty() || branches.isEmpty()) {
                groupOrder++;
                continue;
            }

            paths.sort(Comparator
                .comparingDouble((Map<String, Object> path) -> numberField(path, "slack_ns", "slack"))
                .thenComparingInt(path -> intField(path, "path_rank", intField(path, "rank", 999999))));
            Map<String, List<Map<String, Object>>> branchesByNet = branchesByNet(branches);
            List<CandidateSeed> groupSeeds = new ArrayList<>();
            for (Map<String, Object> path : paths) {
                if (pathIndex(path) > request.maxPathsPerGroup) {
                    continue;
                }
                List<String> orderedNets = stringList(path.get("ordered_nets"));
                Set<String> pathPins = new LinkedHashSet<>(stringList(path.get("ordered_pins")));
                List<String> orderedCells = stringList(path.get("ordered_cells"));
                Set<String> pathCells = new LinkedHashSet<>(orderedCells);
                for (String netName : orderedNets) {
                    Map<String, Object> branch = firstMatchingBranch(
                        branchesByNet.get(netName),
                        pathPins,
                        request.minDetourRatio
                    );
                    if (branch == null) {
                        continue;
                    }
                    groupSeeds.add(new CandidateSeed(
                        groupOrder,
                        groupId,
                        path,
                        branch,
                        pathCells,
                        orderedCells,
                        "path_rank_scan"
                    ));
                }
            }
            candidateIndex = fillGroupOpportunities(
                design,
                opportunities,
                groupSeeds,
                request,
                candidateIndex
            );
            groupOrder++;
        }
        return opportunities;
    }

    private static int fillGroupOpportunities(
        Design design,
        List<CandidateOpportunity> opportunities,
        List<CandidateSeed> groupSeeds,
        OpportunityRequest request,
        int candidateIndex
    ) {
        if (groupSeeds.isEmpty()) {
            return candidateIndex;
        }
        LinkedHashSet<String> emittedBranchKeys = new LinkedHashSet<>();
        LinkedHashSet<String> emittedMoveKeys = new LinkedHashSet<>();
        int emitted = 0;

        List<CandidateSeed> worstPathDetour = sortedCopy(
            groupSeeds,
            Comparator
                .comparingInt((CandidateSeed seed) -> pathIndex(seed.path))
                .thenComparing((CandidateSeed seed) -> -numberField(seed.branch, "detour_ratio"))
                .thenComparing(SimpleDetourMoveService::seedBranchKey),
            "worst_path_detour"
        );
        emitted += emitFromSeeds(
            design,
            opportunities,
            worstPathDetour,
            request,
            candidateIndex + emitted,
            emittedBranchKeys,
            emittedMoveKeys,
            Math.min(BUCKET_CAP, request.maxCandidates - emitted)
        );
        if (emitted >= request.maxCandidates) {
            return candidateIndex + emitted;
        }

        List<CandidateSeed> groupMaxDetour = sortedCopy(
            groupSeeds,
            Comparator
                .comparing((CandidateSeed seed) -> -numberField(seed.branch, "detour_ratio"))
                .thenComparingInt(seed -> pathIndex(seed.path))
                .thenComparing(SimpleDetourMoveService::seedBranchKey),
            "group_max_detour"
        );
        emitted += emitFromSeeds(
            design,
            opportunities,
            groupMaxDetour,
            request,
            candidateIndex + emitted,
            emittedBranchKeys,
            emittedMoveKeys,
            Math.min(BUCKET_CAP, request.maxCandidates - emitted)
        );
        if (emitted >= request.maxCandidates) {
            return candidateIndex + emitted;
        }

        List<CandidateSeed> recurringDetour = sortedCopy(
            groupSeeds,
            Comparator
                .comparing((CandidateSeed seed) -> -intField(seed.branch, "appears_in_path_count", 1))
                .thenComparing((CandidateSeed seed) -> -numberField(seed.branch, "detour_ratio"))
                .thenComparingInt(seed -> pathIndex(seed.path))
                .thenComparingInt(seed -> intField(seed.branch, "fanout", 0))
                .thenComparing(SimpleDetourMoveService::seedBranchKey),
            "recurring_detour"
        );
        emitted += emitFromSeeds(
            design,
            opportunities,
            recurringDetour,
            request,
            candidateIndex + emitted,
            emittedBranchKeys,
            emittedMoveKeys,
            Math.min(BUCKET_CAP, request.maxCandidates - emitted)
        );
        if (emitted >= request.maxCandidates) {
            return candidateIndex + emitted;
        }

        List<CandidateSeed> pathRankScan = sortedCopy(
            groupSeeds,
            Comparator
                .comparingInt((CandidateSeed seed) -> pathIndex(seed.path))
                .thenComparing((CandidateSeed seed) -> -numberField(seed.branch, "detour_ratio"))
                .thenComparing((CandidateSeed seed) -> -intField(seed.branch, "appears_in_path_count", 1))
                .thenComparingInt(seed -> intField(seed.branch, "fanout", 0))
                .thenComparing(seed -> optionalString(seed.branch, "net"))
                .thenComparing(SimpleDetourMoveService::seedBranchKey),
            "path_rank_scan"
        );
        emitted += emitFromSeeds(
            design,
            opportunities,
            pathRankScan,
            request,
            candidateIndex + emitted,
            emittedBranchKeys,
            emittedMoveKeys,
            request.maxCandidates - emitted
        );
        return candidateIndex + emitted;
    }

    private static List<CandidateSeed> sortedCopy(
        List<CandidateSeed> seeds,
        Comparator<CandidateSeed> comparator,
        String anchor
    ) {
        List<CandidateSeed> copy = new ArrayList<>();
        for (CandidateSeed seed : seeds) {
            copy.add(seed.withAnchor(anchor));
        }
        copy.sort(comparator);
        return copy;
    }

    private static int emitFromSeeds(
        Design design,
        List<CandidateOpportunity> opportunities,
        List<CandidateSeed> seeds,
        OpportunityRequest request,
        int candidateIndex,
        LinkedHashSet<String> emittedBranchKeys,
        LinkedHashSet<String> emittedMoveKeys,
        int cap
    ) {
        int emitted = 0;
        for (CandidateSeed seed : seeds) {
            if (emitted >= cap) {
                break;
            }
            String branchKey = seed.groupId + "|" + seedBranchKey(seed);
            if (emittedBranchKeys.contains(branchKey)) {
                continue;
            }
            List<MoveOption> options = buildMoveOptionsForSeed(
                design,
                seed,
                "cand_" + candidateIndex,
                request
            );
            if (options.isEmpty()) {
                continue;
            }
            String moveKey = seed.groupId + "|" + moveOptionsKey(options);
            if (emittedMoveKeys.contains(moveKey)) {
                continue;
            }
            emittedBranchKeys.add(branchKey);
            emittedMoveKeys.add(moveKey);
            Site branchSourceSite = branchEndpointSite(design, seed.branch, "source_pin");
            Site branchSinkSite = branchEndpointSite(design, seed.branch, "sink_pin");
            opportunities.add(new CandidateOpportunity(
                "cand_" + candidateIndex,
                seed.anchor,
                seed.groupId,
                seed.path,
                seed.branch,
                branchSourceSite,
                branchSinkSite,
                options
            ));
            candidateIndex++;
            emitted++;
        }
        return emitted;
    }

    private static List<MoveOption> buildMoveOptionsForSeed(
        Design design,
        CandidateSeed seed,
        String candidateId,
        OpportunityRequest request
    ) {
        List<MoveOption> options = new ArrayList<>();
        for (String cellName : adjacentCells(seed.branch)) {
            if (!seed.pathCells.contains(cellName)) {
                continue;
            }
            String side = sideForCell(cellName, seed.branch);
            MoveOption option = buildEndpointMoveOption(
                design,
                candidateId + "_" + side,
                side,
                cellName,
                seed.branch,
                request.maxImpactedNetsPerCell,
                request.maxNetLoads
            );
            if (option != null && !option.profileEvaluations.isEmpty()) {
                options.add(option);
            }
        }
        int midIndex = 0;
        for (IntermediateCandidate candidate : intermediateCandidates(seed, MAX_INTERMEDIATE_OPTIONS_PER_SEED)) {
            MoveOption option = buildIntermediateMoveOption(
                design,
                candidateId + "_mid_" + midIndex,
                candidate,
                seed.branch,
                request.maxImpactedNetsPerCell,
                request.maxNetLoads
            );
            if (option != null && !option.profileEvaluations.isEmpty()) {
                options.add(option);
                midIndex++;
            }
        }
        return options;
    }

    private static MoveOption buildEndpointMoveOption(
        Design design,
        String moveId,
        String side,
        String cellName,
        Map<String, Object> branch,
        int maxImpactedPerCell,
        int maxNetLoads
    ) {
        Cell cell = design.getCell(cellName);
        if (!movableCell(cell)) {
            return null;
        }
        ConnectionSafety safety = checkMoveSafety(design, cell, maxNetLoads);
        if (!safety.ok || safety.impactedNets.isEmpty() || safety.impactedNets.size() > maxImpactedPerCell) {
            return null;
        }
        Site sourceSite = cell.getSite();
        BEL sourceBel = cell.getBEL();
        Site counterpartSite = criticalCounterpartSite(design, cellName, branch);
        if (sourceSite == null || sourceBel == null || sourceSite.getTile() == null
            || counterpartSite == null || counterpartSite.getTile() == null) {
            return null;
        }

        LinkedHashMap<String, ProfileEvaluation> evaluations = evaluateEndpointProfiles(
            design,
            cell,
            sourceSite,
            sourceBel,
            counterpartSite,
            safety.impactedNets,
            branch
        );
        if (evaluations.isEmpty()) {
            return null;
        }
        return new MoveOption(
            moveId,
            side,
            MOVE_TYPE_ENDPOINT,
            cell,
            sourceSite,
            counterpartSite,
            null,
            safety.impactedNets,
            evaluations
        );
    }

    private static MoveOption buildIntermediateMoveOption(
        Design design,
        String moveId,
        IntermediateCandidate candidate,
        Map<String, Object> branch,
        int maxImpactedPerCell,
        int maxNetLoads
    ) {
        Cell cell = design.getCell(candidate.cellName);
        if (!movableCell(cell)) {
            return null;
        }
        ConnectionSafety safety = checkMoveSafety(design, cell, maxNetLoads);
        if (!safety.ok || safety.impactedNets.isEmpty() || safety.impactedNets.size() > maxImpactedPerCell) {
            return null;
        }
        Site sourceSite = cell.getSite();
        BEL sourceBel = cell.getBEL();
        Cell previousCell = design.getCell(candidate.previousCellName);
        Cell nextCell = design.getCell(candidate.nextCellName);
        Site previousSite = previousCell == null ? null : previousCell.getSite();
        Site nextSite = nextCell == null ? null : nextCell.getSite();
        if (sourceSite == null || sourceBel == null || sourceSite.getTile() == null
            || previousSite == null || previousSite.getTile() == null
            || nextSite == null || nextSite.getTile() == null) {
            return null;
        }
        SegmentContext segment = new SegmentContext(
            candidate.logicIndex,
            candidate.logicCount,
            previousSite,
            nextSite,
            tileDistance(previousSite, sourceSite) + tileDistance(sourceSite, nextSite)
        );

        LinkedHashMap<String, ProfileEvaluation> evaluations = evaluateIntermediateProfiles(
            design,
            cell,
            sourceSite,
            sourceBel,
            segment,
            safety.impactedNets,
            branch
        );
        if (evaluations.isEmpty()) {
            return null;
        }
        return new MoveOption(
            moveId,
            "middle",
            MOVE_TYPE_INTERMEDIATE,
            cell,
            sourceSite,
            null,
            segment,
            safety.impactedNets,
            evaluations
        );
    }

    private static LinkedHashMap<String, ProfileEvaluation> evaluateEndpointProfiles(
        Design design,
        Cell cell,
        Site sourceSite,
        BEL sourceBel,
        Site counterpartSite,
        List<Net> impacted,
        Map<String, Object> branch
    ) {
        List<IncidentProfile> incidentProfiles = incidentProfiles(impacted, sourceSite);
        double oldCriticalDistance = tileDistance(sourceSite, counterpartSite);
        double oldIncidentTotal = 0.0;
        for (IncidentProfile profile : incidentProfiles) {
            oldIncidentTotal += profile.oldDistance;
        }

        LinkedHashMap<String, List<MovePlan>> plansByProfile = emptyProfilePlanMap();
        for (LocalTarget target : localCompatibleTargets(design, sourceSite, sourceBel, maxProfileRadius())) {
            double newCriticalDistance = tileDistance(target.site, counterpartSite);
            double criticalGain = oldCriticalDistance - newCriticalDistance;
            if (criticalGain <= 0.0) {
                continue;
            }
            for (ProfileParams profile : PROFILES) {
                MovePlan plan = endpointPlanForProfile(
                    cell,
                    sourceSite,
                    sourceBel,
                    target,
                    counterpartSite,
                    impacted,
                    branch,
                    profile,
                    incidentProfiles,
                    oldIncidentTotal,
                    oldCriticalDistance,
                    newCriticalDistance,
                    criticalGain
                );
                if (plan != null) {
                    plansByProfile.get(profile.name).add(plan);
                }
            }
        }
        return profileEvaluations(plansByProfile);
    }

    private static LinkedHashMap<String, ProfileEvaluation> evaluateIntermediateProfiles(
        Design design,
        Cell cell,
        Site sourceSite,
        BEL sourceBel,
        SegmentContext segment,
        List<Net> impacted,
        Map<String, Object> branch
    ) {
        List<IncidentProfile> incidentProfiles = incidentProfiles(impacted, sourceSite);
        double oldIncidentTotal = 0.0;
        for (IncidentProfile profile : incidentProfiles) {
            oldIncidentTotal += profile.oldDistance;
        }

        LinkedHashMap<String, List<MovePlan>> plansByProfile = emptyProfilePlanMap();
        for (LocalTarget target : localCompatibleTargets(design, sourceSite, sourceBel, maxProfileRadius())) {
            double newSegmentDistance =
                tileDistance(segment.previousSite, target.site) + tileDistance(target.site, segment.nextSite);
            double segmentGain = segment.oldSegmentDistance - newSegmentDistance;
            if (segmentGain <= 0.0) {
                continue;
            }
            for (ProfileParams profile : PROFILES) {
                MovePlan plan = intermediatePlanForProfile(
                    cell,
                    sourceSite,
                    sourceBel,
                    target,
                    segment,
                    impacted,
                    branch,
                    profile,
                    incidentProfiles,
                    oldIncidentTotal,
                    newSegmentDistance,
                    segmentGain
                );
                if (plan != null) {
                    plansByProfile.get(profile.name).add(plan);
                }
            }
        }
        return profileEvaluations(plansByProfile);
    }

    private static MovePlan endpointPlanForProfile(
        Cell cell,
        Site sourceSite,
        BEL sourceBel,
        LocalTarget target,
        Site counterpartSite,
        List<Net> impacted,
        Map<String, Object> branch,
        ProfileParams params,
        List<IncidentProfile> incidentProfiles,
        double oldIncidentTotal,
        double oldCriticalDistance,
        double newCriticalDistance,
        double criticalGain
    ) {
        if (target.moveDistance > params.radiusTiles) {
            return null;
        }
        IncidentStats stats = incidentStats(incidentProfiles, target.site, oldIncidentTotal, params);
        if (!stats.accepted || stats.incidentGrowth > criticalGain * params.maxTotalIncidentGrowthRatio) {
            return null;
        }
        double score =
            params.criticalWeight * criticalGain
                - params.incidentWeight * Math.max(0.0, stats.incidentGrowth)
                - params.stretchWeight * stats.stretchPenalty
                - params.moveWeight * target.moveDistance;
        return new MovePlan(
            cell,
            sourceSite,
            sourceBel,
            target.site,
            target.bel,
            impacted,
            branch,
            MOVE_TYPE_ENDPOINT,
            null,
            params.name,
            score,
            criticalGain,
            stats.incidentGrowth,
            stats.maxSingleGrowth,
            target.moveDistance,
            stats.stretchPenalty,
            oldCriticalDistance,
            newCriticalDistance
        );
    }

    private static MovePlan intermediatePlanForProfile(
        Cell cell,
        Site sourceSite,
        BEL sourceBel,
        LocalTarget target,
        SegmentContext segment,
        List<Net> impacted,
        Map<String, Object> branch,
        ProfileParams params,
        List<IncidentProfile> incidentProfiles,
        double oldIncidentTotal,
        double newSegmentDistance,
        double segmentGain
    ) {
        if (target.moveDistance > params.radiusTiles) {
            return null;
        }
        IncidentStats stats = incidentStats(incidentProfiles, target.site, oldIncidentTotal, params);
        if (!stats.accepted || stats.incidentGrowth > segmentGain * params.maxTotalIncidentGrowthRatio) {
            return null;
        }
        double score =
            params.criticalWeight * segmentGain
                - params.incidentWeight * Math.max(0.0, stats.incidentGrowth)
                - params.stretchWeight * stats.stretchPenalty
                - params.moveWeight * target.moveDistance;
        return new MovePlan(
            cell,
            sourceSite,
            sourceBel,
            target.site,
            target.bel,
            impacted,
            branch,
            MOVE_TYPE_INTERMEDIATE,
            segment,
            params.name,
            score,
            segmentGain,
            stats.incidentGrowth,
            stats.maxSingleGrowth,
            target.moveDistance,
            stats.stretchPenalty,
            segment.oldSegmentDistance,
            newSegmentDistance
        );
    }

    private static IncidentStats incidentStats(
        List<IncidentProfile> incidentProfiles,
        Site targetSite,
        double oldIncidentTotal,
        ProfileParams params
    ) {
        double newIncidentTotal = 0.0;
        double stretchPenalty = 0.0;
        double maxSingleGrowth = 0.0;
        for (IncidentProfile profile : incidentProfiles) {
            double newDistance = profile.distanceTo(targetSite);
            newIncidentTotal += newDistance;
            double growth = newDistance - profile.oldDistance;
            maxSingleGrowth = Math.max(maxSingleGrowth, growth);
            if (growth > params.maxSingleNetGrowthTiles) {
                return new IncidentStats(false, 0.0, 0.0, maxSingleGrowth);
            }
            double excess = Math.max(0.0, growth - params.allowedGrowthTiles);
            stretchPenalty += excess * excess;
        }
        return new IncidentStats(
            true,
            newIncidentTotal - oldIncidentTotal,
            stretchPenalty,
            maxSingleGrowth
        );
    }

    private static LinkedHashMap<String, List<MovePlan>> emptyProfilePlanMap() {
        LinkedHashMap<String, List<MovePlan>> plansByProfile = new LinkedHashMap<>();
        for (ProfileParams profile : PROFILES) {
            plansByProfile.put(profile.name, new ArrayList<>());
        }
        return plansByProfile;
    }

    private static LinkedHashMap<String, ProfileEvaluation> profileEvaluations(
        LinkedHashMap<String, List<MovePlan>> plansByProfile
    ) {
        LinkedHashMap<String, ProfileEvaluation> evaluations = new LinkedHashMap<>();
        for (Map.Entry<String, List<MovePlan>> entry : plansByProfile.entrySet()) {
            List<MovePlan> plans = entry.getValue();
            if (plans.isEmpty()) {
                continue;
            }
            plans.sort(Comparator
                .comparingDouble((MovePlan plan) -> -plan.score)
                .thenComparingDouble(plan -> plan.moveDistance)
                .thenComparing(plan -> siteName(plan.targetSite)));
            evaluations.put(entry.getKey(), new ProfileEvaluation(entry.getKey(), plans.get(0), plans));
        }
        return evaluations;
    }

    private static List<LocalTarget> localCompatibleTargets(
        Design design,
        Site sourceSite,
        BEL sourceBel,
        int radiusTiles
    ) {
        if (sourceSite == null || sourceSite.getTile() == null || sourceBel == null || radiusTiles < 1) {
            return List.of();
        }
        LinkedHashMap<String, LocalTarget> targets = new LinkedHashMap<>();
        for (int dx = -radiusTiles; dx <= radiusTiles; dx++) {
            int remaining = radiusTiles - Math.abs(dx);
            for (int dy = -remaining; dy <= remaining; dy++) {
                if (dx == 0 && dy == 0) {
                    continue;
                }
                com.xilinx.rapidwright.device.Tile tile = sourceSite.getTile().getTileNeighbor(dx, dy);
                if (tile == null) {
                    continue;
                }
                Site[] sites = tile.getSites();
                if (sites == null) {
                    continue;
                }
                for (Site candidate : sites) {
                    LocalTarget target = localCompatibleTarget(design, sourceSite, sourceBel, candidate);
                    if (target != null) {
                        targets.putIfAbsent(candidate.getName(), target);
                    }
                }
            }
        }
        List<LocalTarget> result = new ArrayList<>(targets.values());
        result.sort(Comparator
            .comparingDouble((LocalTarget target) -> target.moveDistance)
            .thenComparing(target -> siteName(target.site)));
        return result;
    }

    private static LocalTarget localCompatibleTarget(
        Design design,
        Site sourceSite,
        BEL sourceBel,
        Site candidate
    ) {
        if (candidate == null || candidate.equals(sourceSite) || candidate.getTile() == null) {
            return null;
        }
        SiteTypeEnum type = candidate.getSiteTypeEnum();
        if (type != SiteTypeEnum.SLICEL && type != SiteTypeEnum.SLICEM) {
            return null;
        }
        if (design.getSiteInstFromSite(candidate) != null) {
            return null;
        }
        BEL candidateBel = candidate.getBEL(sourceBel.getName());
        if (candidateBel == null) {
            return null;
        }
        return new LocalTarget(candidate, candidateBel, tileDistance(sourceSite, candidate));
    }

    private static int maxProfileRadius() {
        int max = 0;
        for (ProfileParams profile : PROFILES) {
            max = Math.max(max, profile.radiusTiles);
        }
        return max;
    }

    private List<AppliedMove> applySelections(Collection<SelectedMove> selections) {
        List<MovePlan> bestPlans = new ArrayList<>();
        for (SelectedMove selection : selections) {
            bestPlans.add(selection.representativePlan());
        }
        for (Net net : allImpactedNets(bestPlans)) {
            net.unroute();
        }
        List<AppliedMove> applied = new ArrayList<>();
        for (SelectedMove selection : selections) {
            applied.add(applySelection(selection));
        }
        return applied;
    }

    private AppliedMove applySelection(SelectedMove selection) {
        MovePlan firstPlan = selection.representativePlan();
        SiteInst sourceSiteInst = firstPlan.cell.getSiteInst();
        if (sourceSiteInst != null) {
            sourceSiteInst.unrouteSite();
        }
        fullyUnplace(firstPlan.cell);
        if (sourceSiteInst != null) {
            try {
                sourceSiteInst.routeSite();
            } catch (RuntimeException exc) {
                throw new IllegalArgumentException(
                    "detour move source site could not be restored after unplace: " + exc.getMessage(),
                    exc
                );
            }
        }

        List<String> rejectedTargets = new ArrayList<>();
        List<String> attemptedProfiles = new ArrayList<>();
        List<String> failedProfiles = new ArrayList<>();
        List<String> profileAttemptNotes = new ArrayList<>();
        int totalAttempts = 0;
        for (ProfileAttempt profileAttempt : selection.profileAttempts) {
            attemptedProfiles.add(profileAttempt.profileName);
            ProfileEvaluation evaluation = profileAttempt.evaluation;
            if (evaluation == null || evaluation.legalPlans.isEmpty()) {
                failedProfiles.add(profileAttempt.profileName);
                profileAttemptNotes.add(profileAttempt.profileName + ": no candidate targets");
                continue;
            }
            int profileAttempts = 0;
            for (MovePlan plan : evaluation.legalPlans) {
                profileAttempts++;
                totalAttempts++;
                SiteInst occupied = dcpStore.requireCurrentDesign().getSiteInstFromSite(plan.targetSite);
                if (occupied != null && !occupied.isEmpty()) {
                    rejectedTargets.add(profileAttempt.profileName + " rank " + profileAttempts + ": target site occupied");
                    continue;
                }
                if (!dcpStore.requireCurrentDesign().placeCell(plan.cell, plan.targetSite, plan.targetBel)) {
                    cleanupFailedTarget(plan.cell);
                    rejectedTargets.add(profileAttempt.profileName + " rank " + profileAttempts + ": RapidWright placement returned false");
                    continue;
                }
                SiteInst targetSiteInst = plan.cell.getSiteInst();
                if (targetSiteInst == null) {
                    cleanupFailedTarget(plan.cell);
                    rejectedTargets.add(profileAttempt.profileName + " rank " + profileAttempts + ": placed cell has no target SiteInst");
                    continue;
                }
                try {
                    targetSiteInst.routeSite();
                    return new AppliedMove(
                        selection.option.moveId,
                        selection.requestedProfileName,
                        plan,
                        totalAttempts,
                        totalAttempts - 1,
                        rejectedTargets,
                        attemptedProfiles,
                        failedProfiles
                    );
                } catch (RuntimeException exc) {
                    cleanupFailedTarget(plan.cell);
                    rejectedTargets.add(
                        profileAttempt.profileName
                            + " rank "
                            + profileAttempts
                            + ": target site local routing failed: "
                            + exc.getMessage()
                    );
                }
            }
            failedProfiles.add(profileAttempt.profileName);
            profileAttemptNotes.add(
                profileAttempt.profileName
                    + ": no locally routable target after "
                    + profileAttempts
                    + " target attempts"
            );
        }

        String restoreNote = bestEffortRestoreOriginalPlacement(firstPlan);
        String detail = String.join("; ", profileAttemptNotes);
        if (restoreNote != null && !restoreNote.isBlank()) {
            detail = detail + "; source-restore note: " + restoreNote;
        }
        throw new IllegalArgumentException(
            "Could not find routable sites for all profiles tried for "
                + firstPlan.cell.getName()
                + ". Requested "
                + selection.requestedProfileName
                + "; tried "
                + String.join(", ", attemptedProfiles)
                + ". Details: "
                + detail
        );
    }

    private String bestEffortRestoreOriginalPlacement(MovePlan plan) {
        cleanupFailedTarget(plan.cell);
        if (!dcpStore.requireCurrentDesign().placeCell(plan.cell, plan.sourceSite, plan.sourceBel)) {
            return "could not restore original source placement for " + plan.cell.getName();
        }
        SiteInst restored = plan.cell.getSiteInst();
        if (restored == null) {
            return "restored cell has no source SiteInst for " + plan.cell.getName();
        }
        try {
            restored.routeSite();
            return null;
        } catch (RuntimeException exc) {
            return "source site could not be rerouted after all profile attempts failed: " + exc.getMessage();
        }
    }

    private static void cleanupFailedTarget(Cell cell) {
        SiteInst siteInst = cell.getSiteInst();
        if (siteInst != null) {
            try {
                siteInst.unrouteSite();
            } catch (RuntimeException ignored) {
                // Best-effort cleanup before fully unplacing the failed target.
            }
        }
        fullyUnplace(cell);
    }

    private static void fullyUnplace(Cell cell) {
        try {
            DesignTools.fullyUnplaceCell(cell, null);
        } catch (RuntimeException exc) {
            cell.unplace();
        }
    }

    private static List<ProfileAttempt> orderedProfileAttempts(
        MoveOption option,
        String requestedProfileName
    ) {
        List<String> names = orderedProfileNamesStartingAt(requestedProfileName);
        List<ProfileAttempt> attempts = new ArrayList<>();
        for (String name : names) {
            ProfileEvaluation evaluation = option.profileEvaluations.get(name);
            attempts.add(new ProfileAttempt(name, evaluation));
        }
        return attempts;
    }

    private static List<String> orderedProfileNamesStartingAt(String requestedProfileName) {
        List<String> names = new ArrayList<>();
        int startIndex = 0;
        for (int index = 0; index < PROFILES.size(); index++) {
            if (PROFILES.get(index).name.equals(requestedProfileName)) {
                startIndex = index;
                break;
            }
        }
        for (int offset = 0; offset < PROFILES.size(); offset++) {
            names.add(PROFILES.get((startIndex + offset) % PROFILES.size()).name);
        }
        return names;
    }

    private static ProfileEvaluation firstAvailableEvaluation(List<ProfileAttempt> attempts) {
        for (ProfileAttempt attempt : attempts) {
            if (
                attempt.evaluation != null
                    && attempt.evaluation.bestPlan != null
                    && !attempt.evaluation.legalPlans.isEmpty()
            ) {
                return attempt.evaluation;
            }
        }
        return null;
    }

    private static void validateSelectedMoves(Collection<MovePlan> plans) {
        if (plans.size() <= 1) {
            return;
        }
        LinkedHashSet<String> sourceSites = new LinkedHashSet<>();
        LinkedHashSet<String> targetSites = new LinkedHashSet<>();
        LinkedHashSet<String> impacted = new LinkedHashSet<>();
        for (MovePlan plan : plans) {
            if (!sourceSites.add(plan.sourceSite.getName())) {
                throw new IllegalArgumentException("selected detour moves include duplicate source site");
            }
            if (!targetSites.add(plan.targetSite.getName())) {
                throw new IllegalArgumentException("selected detour moves include duplicate target site");
            }
            for (Net net : plan.impactedNets) {
                if (controlLikeNetName(net.getName())) {
                    throw new IllegalArgumentException(
                        "multi-detour move rejected because impacted net is control-like: "
                            + net.getName()
                    );
                }
                if (!impacted.add(net.getName())) {
                    throw new IllegalArgumentException(
                        "multi-detour move rejected because selected moves share impacted net: "
                            + net.getName()
                    );
                }
            }
        }
    }

    private static LinkedHashSet<String> impactedNetNames(Collection<MovePlan> plans) {
        LinkedHashSet<String> names = new LinkedHashSet<>();
        for (MovePlan plan : plans) {
            for (Net net : plan.impactedNets) {
                names.add(net.getName());
            }
        }
        return names;
    }

    private static Collection<Net> allImpactedNets(Collection<MovePlan> plans) {
        LinkedHashMap<String, Net> nets = new LinkedHashMap<>();
        for (MovePlan plan : plans) {
            for (Net net : plan.impactedNets) {
                nets.putIfAbsent(net.getName(), net);
            }
        }
        return nets.values();
    }

    private static List<Map<String, Object>> profileFallbackSummary(List<AppliedMove> appliedMoves) {
        List<Map<String, Object>> summaries = new ArrayList<>();
        for (AppliedMove applied : appliedMoves) {
            summaries.add(applied.profileSummaryMap());
        }
        return summaries;
    }

    private static Map<String, Object> profileIntents() {
        Map<String, Object> profiles = new LinkedHashMap<>();
        profiles.put("tight_local", Map.of(
            "intent", "Very local move with minimal incident-net growth."
        ));
        profiles.put("balanced_local", Map.of(
            "intent", "Default local detour cleanup with modest incident-net growth."
        ));
        profiles.put("detour_aggressive", Map.of(
            "intent", "Wider local move when detour evidence is strong."
        ));
        profiles.put("incident_safe", Map.of(
            "intent", "Prefer not stretching connected nets."
        ));
        return profiles;
    }

    private static Site criticalCounterpartSite(Design design, String movedCellName, Map<String, Object> branch) {
        String sourceCell = cellNameFromPin(optionalString(branch, "source_pin"));
        String sinkCell = cellNameFromPin(optionalString(branch, "sink_pin"));
        String counterpartCell = movedCellName.equals(sourceCell) ? sinkCell : sourceCell;
        if (counterpartCell == null || counterpartCell.isEmpty() || counterpartCell.equals(movedCellName)) {
            return null;
        }
        Cell cell = design.getCell(counterpartCell);
        return cell == null ? null : cell.getSite();
    }

    private static Site branchEndpointSite(Design design, Map<String, Object> branch, String pinKey) {
        String cellName = cellNameFromPin(optionalString(branch, pinKey));
        if (cellName == null || cellName.isEmpty()) {
            return null;
        }
        Cell cell = design.getCell(cellName);
        return cell == null ? null : cell.getSite();
    }

    private static List<IncidentProfile> incidentProfiles(List<Net> nets, Site movedSite) {
        List<IncidentProfile> profiles = new ArrayList<>();
        for (Net net : nets) {
            List<SitePinInst> pins = safePins(net);
            double x = 0.0;
            double y = 0.0;
            int count = 0;
            for (SitePinInst pin : pins) {
                if (pin == null || pin.getTile() == null || pin.getSiteInst() == null) {
                    continue;
                }
                Site site = pin.getSiteInst().getSite();
                if (site != null && site.equals(movedSite)) {
                    continue;
                }
                x += pin.getTile().getColumn();
                y += pin.getTile().getRow();
                count++;
            }
            if (count == 0) {
                continue;
            }
            double cx = x / count;
            double cy = y / count;
            profiles.add(new IncidentProfile(cx, cy, pointDistance(movedSite, cx, cy)));
        }
        return profiles;
    }

    private static double tileDistance(Site a, Site b) {
        if (a == null || b == null || a.getTile() == null || b.getTile() == null) {
            return Double.POSITIVE_INFINITY;
        }
        return Math.abs(a.getTile().getColumn() - b.getTile().getColumn())
            + Math.abs(a.getTile().getRow() - b.getTile().getRow());
    }

    private static double pointDistance(Site site, double x, double y) {
        if (site == null || site.getTile() == null) {
            return Double.POSITIVE_INFINITY;
        }
        return Math.abs(site.getTile().getColumn() - x) + Math.abs(site.getTile().getRow() - y);
    }

    private static double finiteDistance(Site a, Site b) {
        double distance = tileDistance(a, b);
        return Double.isFinite(distance) ? distance : 0.0;
    }

    private static boolean movableCell(Cell cell) {
        if (cell == null || !cell.isPlaced() || cell.isCellFixed() || cell.isBELFixed() || cell.isSiteFixed()) {
            return false;
        }
        String type = upper(cell.getType());
        if (!type.contains("LUT") || type.contains("RAM") || type.contains("SRL")) {
            return false;
        }
        SiteInst siteInst = cell.getSiteInst();
        if (siteInst == null) {
            return false;
        }
        SiteTypeEnum siteType = siteInst.getSiteTypeEnum();
        return siteType == SiteTypeEnum.SLICEL || siteType == SiteTypeEnum.SLICEM;
    }

    private static ConnectionSafety checkMoveSafety(Design design, Cell cell, int maxNetLoads) {
        LinkedHashMap<String, Net> nets = new LinkedHashMap<>();
        EDIFHierCellInst hier = cell.getEDIFHierCellInst();
        if (hier == null) {
            return ConnectionSafety.reject("missing logical cell instance");
        }
        SiteInst siteInst = cell.getSiteInst();
        if (siteInst == null) {
            return ConnectionSafety.reject("missing placed site instance");
        }
        if (localStructureCell(cell)) {
            return ConnectionSafety.reject("moved cell is part of a local slice structure");
        }
        if (siteHasOtherLocalStructure(siteInst, cell)) {
            return ConnectionSafety.reject("moved cell is packed with a local slice structure");
        }
        for (EDIFHierPortInst port : hier.getHierPortInsts()) {
            Net net = null;
            try {
                net = port.getRoutedPhysicalNet(design);
            } catch (RuntimeException ignored) {
                // Try the netlist resolver below.
            }
            if (net == null) {
                try {
                    net = design.getNetlist().getPhysicalNetFromPin(port, design);
                } catch (RuntimeException ignored) {
                    // Ignore unresolved ports.
                }
            }
            if (net == null) {
                continue;
            }
            if (fatalMoveNet(net)) {
                return ConnectionSafety.reject("logical port touches static net " + net.getName());
            }
            if (impactedSignalNet(net, maxNetLoads)) {
                nets.putIfAbsent(net.getName(), net);
            }
        }
        return ConnectionSafety.accept(new ArrayList<>(nets.values()));
    }

    private static Collection<Cell> safeSiteCells(SiteInst siteInst) {
        if (siteInst == null) {
            return List.of();
        }
        try {
            Collection<Cell> cells = siteInst.getCells();
            return cells == null ? List.of() : cells;
        } catch (RuntimeException exc) {
            return List.of();
        }
    }

    private static boolean siteHasOtherLocalStructure(SiteInst siteInst, Cell movedCell) {
        for (Cell other : safeSiteCells(siteInst)) {
            if (other == null || other == movedCell || other.getName().equals(movedCell.getName())) {
                continue;
            }
            if (localStructureCell(other)) {
                return true;
            }
        }
        return false;
    }

    private static boolean localStructureCell(Cell cell) {
        if (cell == null) {
            return false;
        }
        String type = upper(cell.getType());
        return type.startsWith("CARRY")
            || type.startsWith("SRL")
            || type.startsWith("RAMD")
            || type.startsWith("RAMS")
            || type.contains("LUTRAM")
            || type.startsWith("MUXF");
    }

    private static boolean siteHasFfMuxDependency(SiteInst siteInst) {
        Collection<SitePIP> sitePips;
        try {
            sitePips = siteInst.getUsedSitePIPs();
        } catch (RuntimeException exc) {
            return false;
        }
        for (SitePIP sitePip : sitePips) {
            String name = sitePipName(siteInst, sitePip);
            if (upper(name).contains("FFMUX")) {
                return true;
            }
        }
        return false;
    }

    private static String sitePipName(SiteInst siteInst, SitePIP sitePip) {
        if (sitePip == null || siteInst == null || siteInst.getSite() == null) {
            return "";
        }
        try {
            return sitePip.getName(siteInst.getSite());
        } catch (RuntimeException exc) {
            return sitePip.toString();
        }
    }

    private static List<SitePinInst> safePins(Net net) {
        List<SitePinInst> pins = new ArrayList<>();
        if (net == null) {
            return pins;
        }
        SitePinInst source = net.getSource();
        if (source != null) {
            pins.add(source);
        }
        for (SitePinInst sink : net.getSinkPins()) {
            if (sink != null) {
                pins.add(sink);
            }
        }
        return pins;
    }

    private static boolean impactedSignalNet(Net net, int maxNetLoads) {
        if (net == null || net.isStaticNet() || net.isClockNet()) {
            return false;
        }
        if (net.getSinkPins() == null || net.getSinkPins().size() > maxNetLoads) {
            return false;
        }
        return !staticLikeName(net.getName());
    }

    private static boolean fatalMoveNet(Net net) {
        if (net == null) {
            return false;
        }
        if (net.isStaticNet() || staticLikeName(net.getName())) {
            return true;
        }
        for (SitePinInst pin : safePins(net)) {
            if (pin == null) {
                continue;
            }
            if (staticLikeName(pin.getName())) {
                return true;
            }
        }
        return false;
    }

    private static boolean staticLikeName(String name) {
        String value = upper(name);
        return value.contains("GLOBAL_LOGIC0")
            || value.contains("GLOBAL_LOGIC1")
            || value.contains("CONST0")
            || value.contains("CONST1")
            || value.contains("LOGIC0")
            || value.contains("LOGIC1")
            || value.contains("GND")
            || value.contains("VCC");
    }

    private static boolean controlLikeNetName(String name) {
        String value = upper(name);
        return value.contains("CLOCK")
            || value.contains("RESET")
            || containsNameToken(value, "CE")
            || containsNameToken(value, "CEB")
            || containsNameToken(value, "CLK")
            || containsNameToken(value, "RST")
            || containsNameToken(value, "CLR")
            || containsNameToken(value, "PRE");
    }

    private static boolean controlLikePinName(String name) {
        String value = upper(name);
        if (value.contains("CLOCK") || value.contains("RESET")) {
            return true;
        }
        String normalized = value.replaceAll("[^A-Z0-9]+", "_");
        for (String token : normalized.split("_+")) {
            if (token.isEmpty()) {
                continue;
            }
            if (token.matches("(CE|CEB|SR|RST|CLR|PRE|WE|CLK|CK)[0-9]*")) {
                return true;
            }
            if (token.matches("(RESET|CLEAR|PRESET)[0-9]*")) {
                return true;
            }
        }
        return false;
    }

    private static boolean containsNameToken(String name, String token) {
        String normalized = upper(name).replaceAll("[^A-Z0-9]+", "_");
        for (String part : normalized.split("_+")) {
            if (part.equals(token) || part.matches(token + "[0-9]+")) {
                return true;
            }
        }
        return false;
    }

    private static final class ConnectionSafety {
        private final boolean ok;
        private final List<Net> impactedNets;

        private ConnectionSafety(boolean ok, List<Net> impactedNets) {
            this.ok = ok;
            this.impactedNets = impactedNets;
        }

        private static ConnectionSafety accept(List<Net> impactedNets) {
            return new ConnectionSafety(true, impactedNets);
        }

        private static ConnectionSafety reject(String reason) {
            return new ConnectionSafety(false, List.of());
        }
    }

    private static Map<String, List<Map<String, Object>>> branchesByNet(List<Map<String, Object>> branches) {
        Map<String, List<Map<String, Object>>> result = new LinkedHashMap<>();
        for (Map<String, Object> branch : branches) {
            String net = optionalString(branch, "net");
            if (!net.isEmpty()) {
                result.computeIfAbsent(net, ignored -> new ArrayList<>()).add(branch);
            }
        }
        return result;
    }

    private static Map<String, Object> firstMatchingBranch(
        List<Map<String, Object>> branches,
        Set<String> pathPins,
        double minDetourRatio
    ) {
        if (branches == null) {
            return null;
        }
        for (Map<String, Object> branch : branches) {
            double ratio = numberField(branch, "detour_ratio");
            if (ratio < minDetourRatio) {
                continue;
            }
            String sourcePin = optionalString(branch, "source_pin");
            String sinkPin = optionalString(branch, "sink_pin");
            if ((!sourcePin.isEmpty() && !pathPins.contains(sourcePin))
                || (!sinkPin.isEmpty() && !pathPins.contains(sinkPin))) {
                continue;
            }
            return branch;
        }
        return null;
    }

    private static List<String> adjacentCells(Map<String, Object> branch) {
        LinkedHashSet<String> cells = new LinkedHashSet<>();
        String sourceCell = cellNameFromPin(optionalString(branch, "source_pin"));
        String sinkCell = cellNameFromPin(optionalString(branch, "sink_pin"));
        if (sourceCell != null) {
            cells.add(sourceCell);
        }
        if (sinkCell != null) {
            cells.add(sinkCell);
        }
        return new ArrayList<>(cells);
    }

    private static List<IntermediateCandidate> intermediateCandidates(CandidateSeed seed, int limit) {
        List<String> ordered = distinctNonBlank(seed.orderedCells);
        if (ordered.size() < 3 || limit < 1) {
            return List.of();
        }
        String sourceCell = cellNameFromPin(optionalString(seed.branch, "source_pin"));
        String sinkCell = cellNameFromPin(optionalString(seed.branch, "sink_pin"));
        int sourceIndex = sourceCell == null ? -1 : ordered.indexOf(sourceCell);
        int sinkIndex = sinkCell == null ? -1 : ordered.indexOf(sinkCell);
        double center;
        if (sourceIndex >= 0 && sinkIndex >= 0) {
            center = (sourceIndex + sinkIndex) / 2.0;
        } else if (sourceIndex >= 0) {
            center = sourceIndex;
        } else if (sinkIndex >= 0) {
            center = sinkIndex;
        } else {
            center = ordered.size() / 2.0;
        }

        List<Integer> indexes = new ArrayList<>();
        for (int index = 1; index < ordered.size() - 1; index++) {
            String cell = ordered.get(index);
            if (cell.equals(sourceCell) || cell.equals(sinkCell)) {
                continue;
            }
            indexes.add(index);
        }
        indexes.sort(Comparator
            .comparingDouble((Integer index) -> Math.abs(index - center))
            .thenComparingInt(index -> index));

        List<IntermediateCandidate> candidates = new ArrayList<>();
        for (int index : indexes) {
            String previous = previousDistinctCell(ordered, index);
            String next = nextDistinctCell(ordered, index);
            if (previous == null || next == null) {
                continue;
            }
            candidates.add(new IntermediateCandidate(
                ordered.get(index),
                previous,
                next,
                index + 1,
                ordered.size()
            ));
            if (candidates.size() >= limit) {
                break;
            }
        }
        return candidates;
    }

    private static List<String> distinctNonBlank(List<String> values) {
        List<String> result = new ArrayList<>();
        String previous = "";
        for (String value : values) {
            if (value == null || value.isBlank() || value.equals(previous)) {
                continue;
            }
            result.add(value);
            previous = value;
        }
        return result;
    }

    private static String previousDistinctCell(List<String> cells, int index) {
        String current = cells.get(index);
        for (int i = index - 1; i >= 0; i--) {
            String value = cells.get(i);
            if (!value.equals(current)) {
                return value;
            }
        }
        return null;
    }

    private static String nextDistinctCell(List<String> cells, int index) {
        String current = cells.get(index);
        for (int i = index + 1; i < cells.size(); i++) {
            String value = cells.get(i);
            if (!value.equals(current)) {
                return value;
            }
        }
        return null;
    }

    private static String sideForCell(String cellName, Map<String, Object> branch) {
        String sourceCell = cellNameFromPin(optionalString(branch, "source_pin"));
        return cellName.equals(sourceCell) ? "source" : "sink";
    }

    private static String branchKey(Map<String, Object> branch) {
        return optionalString(branch, "net")
            + "|"
            + optionalString(branch, "source_pin")
            + "|"
            + optionalString(branch, "sink_pin");
    }

    private static String seedBranchKey(CandidateSeed seed) {
        return branchKey(seed.branch);
    }

    private static String moveOptionsKey(List<MoveOption> options) {
        List<String> parts = new ArrayList<>();
        for (MoveOption option : options) {
            parts.add(option.moveType
                + "|"
                + option.side
                + "|"
                + option.cell.getName()
                + "|"
                + siteName(option.sourceSite)
                + "|"
                + siteName(option.counterpartSite)
                + "|"
                + (option.segment == null ? "" : option.segment.logicIndex));
        }
        parts.sort(String::compareTo);
        return String.join(";", parts);
    }

    private static String cellNameFromPin(String pinName) {
        if (pinName == null || pinName.isBlank()) {
            return null;
        }
        int slash = pinName.lastIndexOf('/');
        if (slash <= 0) {
            return null;
        }
        return pinName.substring(0, slash);
    }

    private static List<Map<String, Object>> targetGroups(
        Map<String, Object> featureSnapshot,
        List<String> requestedGroups
    ) {
        Map<String, Object> snapshot = objectField(featureSnapshot, "candidate_path_group_snapshot");
        List<Map<String, Object>> groups = mapList(snapshot.get("candidate_path_groups"));
        if (requestedGroups.isEmpty()) {
            String current = optionalString(snapshot, "current_most_critical_group_id");
            if (!current.isEmpty()) {
                requestedGroups = List.of(current);
            } else if (!groups.isEmpty()) {
                return List.of(groups.get(0));
            }
        }
        List<Map<String, Object>> selected = new ArrayList<>();
        for (String groupId : requestedGroups) {
            for (Map<String, Object> group : groups) {
                if (groupId.equals(optionalString(group, "candidate_group_id"))) {
                    selected.add(group);
                    break;
                }
            }
        }
        if (selected.isEmpty()) {
            throw new IllegalArgumentException("detour move target groups not found: " + requestedGroups);
        }
        return selected;
    }

    private static int pathIndex(Map<String, Object> path) {
        int rank = intField(path, "path_rank", intField(path, "rank", 1));
        return Math.max(1, rank);
    }

    private static Map<String, Object> parseObject(String json, String name) {
        Object parsed = EditJson.SimpleJsonParser.parse(json);
        if (!(parsed instanceof Map<?, ?> parsedMap)) {
            throw new IllegalArgumentException(name + " must be a JSON object");
        }
        Map<String, Object> values = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : parsedMap.entrySet()) {
            values.put(String.valueOf(entry.getKey()), entry.getValue());
        }
        return values;
    }

    private static Map<String, Object> objectField(Map<String, Object> values, String key) {
        Object value = values.get(key);
        if (!(value instanceof Map<?, ?> mapValue)) {
            throw new IllegalArgumentException("detour move field must be an object: " + key);
        }
        Map<String, Object> result = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : mapValue.entrySet()) {
            result.put(String.valueOf(entry.getKey()), entry.getValue());
        }
        return result;
    }

    private static List<Map<String, Object>> mapList(Object value) {
        if (!(value instanceof List<?> list)) {
            return List.of();
        }
        List<Map<String, Object>> result = new ArrayList<>();
        for (Object item : list) {
            if (item instanceof Map<?, ?> mapValue) {
                Map<String, Object> entry = new LinkedHashMap<>();
                for (Map.Entry<?, ?> mapEntry : mapValue.entrySet()) {
                    entry.put(String.valueOf(mapEntry.getKey()), mapEntry.getValue());
                }
                result.add(entry);
            }
        }
        return result;
    }

    private static List<String> stringList(Object value) {
        if (!(value instanceof List<?> list)) {
            return List.of();
        }
        List<String> result = new ArrayList<>();
        for (Object item : list) {
            if (item instanceof String text && !text.isBlank()) {
                result.add(text);
            }
        }
        return result;
    }

    private static List<String> optionalStringList(Map<String, Object> values, String key) {
        List<String> result = new ArrayList<>();
        for (String value : stringList(values.get(key))) {
            if (!value.isBlank()) {
                result.add(value);
            }
        }
        return result;
    }

    private static String stringField(Map<String, Object> values, String key) {
        String value = optionalString(values, key);
        if (value.isEmpty()) {
            throw new IllegalArgumentException("detour move field is required: " + key);
        }
        return value;
    }

    private static String optionalString(Map<String, Object> values, String key) {
        Object value = values.get(key);
        return value instanceof String text ? text : "";
    }

    private static int intField(Map<String, Object> values, String key, int defaultValue) {
        Object value = values.get(key);
        if (value instanceof Number number) {
            return number.intValue();
        }
        return defaultValue;
    }

    private static double doubleField(Map<String, Object> values, String key, double defaultValue) {
        Object value = values.get(key);
        if (value instanceof Number number) {
            return number.doubleValue();
        }
        return defaultValue;
    }

    private static double numberField(Map<String, Object> values, String key) {
        Object value = values.get(key);
        if (value instanceof Number number) {
            return number.doubleValue();
        }
        return 0.0;
    }

    private static double numberField(Map<String, Object> values, String primary, String secondary) {
        Object value = values.get(primary);
        if (value instanceof Number number) {
            return number.doubleValue();
        }
        value = values.get(secondary);
        if (value instanceof Number number) {
            return number.doubleValue();
        }
        return 0.0;
    }

    private static String upper(String value) {
        return value == null ? "" : value.toUpperCase(Locale.ROOT);
    }

    private static String unwrap(String objectJson) {
        return objectJson.substring(1, objectJson.length() - 1);
    }

    private static List<Integer> xy(Site site) {
        if (site == null || site.getTile() == null) {
            return List.of();
        }
        return List.of(site.getTile().getColumn(), site.getTile().getRow());
    }

    private static String siteName(Site site) {
        return site == null ? "" : site.getName();
    }

    private static String belName(BEL bel) {
        return bel == null ? "" : bel.getName();
    }

    private static double minOf(List<MovePlan> plans, ValueGetter getter) {
        double value = Double.POSITIVE_INFINITY;
        for (MovePlan plan : plans) {
            value = Math.min(value, getter.get(plan));
        }
        return value;
    }

    private static double maxOf(List<MovePlan> plans, ValueGetter getter) {
        double value = Double.NEGATIVE_INFINITY;
        for (MovePlan plan : plans) {
            value = Math.max(value, getter.get(plan));
        }
        return value;
    }

    private interface ValueGetter {
        double get(MovePlan plan);
    }

    private static final class OpportunityRequest {
        private final List<String> groupIds;
        private final int maxPathsPerGroup;
        private final double minDetourRatio;
        private final int maxCandidates;
        private final int maxImpactedNetsPerCell;
        private final int maxTotalImpactedNets;
        private final int maxNetLoads;

        private OpportunityRequest(
            List<String> groupIds,
            int maxPathsPerGroup,
            double minDetourRatio,
            int maxCandidates,
            int maxImpactedNetsPerCell,
            int maxTotalImpactedNets,
            int maxNetLoads
        ) {
            this.groupIds = groupIds;
            this.maxPathsPerGroup = maxPathsPerGroup;
            this.minDetourRatio = minDetourRatio;
            this.maxCandidates = maxCandidates;
            this.maxImpactedNetsPerCell = maxImpactedNetsPerCell;
            this.maxTotalImpactedNets = maxTotalImpactedNets;
            this.maxNetLoads = maxNetLoads;
        }

        private static OpportunityRequest from(Map<String, Object> params) {
            int maxPaths = intField(params, "max_paths_per_group", DEFAULT_MAX_PATHS_PER_GROUP);
            int maxCandidates = intField(params, "max_candidates", DEFAULT_MAX_CANDIDATES);
            int maxImpactedPerCell = intField(
                params,
                "max_impacted_nets_per_cell",
                DEFAULT_MAX_IMPACTED_NETS_PER_CELL
            );
            int maxTotalImpacted = intField(
                params,
                "max_total_impacted_nets",
                DEFAULT_MAX_TOTAL_IMPACTED_NETS
            );
            int maxNetLoads = intField(params, "max_net_loads", DEFAULT_MAX_NET_LOADS);
            double minDetour = doubleField(params, "min_detour_ratio", DEFAULT_MIN_DETOUR_RATIO);
            if (maxPaths < 1 || maxCandidates < 1 || maxImpactedPerCell < 1
                || maxTotalImpacted < 1 || maxNetLoads < 1 || minDetour <= 0.0) {
                throw new IllegalArgumentException("detour move opportunity request has invalid limits");
            }
            return new OpportunityRequest(
                optionalStringList(params, "group_ids"),
                maxPaths,
                minDetour,
                maxCandidates,
                maxImpactedPerCell,
                maxTotalImpacted,
                maxNetLoads
            );
        }
    }

    private static final class CandidateSeed {
        private final int groupOrder;
        private final String groupId;
        private final Map<String, Object> path;
        private final Map<String, Object> branch;
        private final Set<String> pathCells;
        private final List<String> orderedCells;
        private final String anchor;

        private CandidateSeed(
            int groupOrder,
            String groupId,
            Map<String, Object> path,
            Map<String, Object> branch,
            Set<String> pathCells,
            List<String> orderedCells,
            String anchor
        ) {
            this.groupOrder = groupOrder;
            this.groupId = groupId;
            this.path = path;
            this.branch = branch;
            this.pathCells = pathCells;
            this.orderedCells = orderedCells;
            this.anchor = anchor;
        }

        private CandidateSeed withAnchor(String nextAnchor) {
            return new CandidateSeed(
                groupOrder,
                groupId,
                path,
                branch,
                pathCells,
                orderedCells,
                nextAnchor
            );
        }
    }

    private static final class CandidateOpportunity {
        private final String candidateId;
        private final String anchor;
        private final String groupId;
        private final Map<String, Object> path;
        private final Map<String, Object> branch;
        private final Site branchSourceSite;
        private final Site branchSinkSite;
        private final List<MoveOption> moveOptions;

        private CandidateOpportunity(
            String candidateId,
            String anchor,
            String groupId,
            Map<String, Object> path,
            Map<String, Object> branch,
            Site branchSourceSite,
            Site branchSinkSite,
            List<MoveOption> moveOptions
        ) {
            this.candidateId = candidateId;
            this.anchor = anchor;
            this.groupId = groupId;
            this.path = path;
            this.branch = branch;
            this.branchSourceSite = branchSourceSite;
            this.branchSinkSite = branchSinkSite;
            this.moveOptions = moveOptions;
        }

        private Map<String, Object> toJsonMap() {
            Site sourceSite = branchSourceSite;
            Site sinkSite = branchSinkSite;
            if (!moveOptions.isEmpty()) {
                for (MoveOption option : moveOptions) {
                    if (!MOVE_TYPE_ENDPOINT.equals(option.moveType)) {
                        continue;
                    }
                    if ("source".equals(option.side)) {
                        sourceSite = option.sourceSite;
                        sinkSite = option.counterpartSite;
                    } else {
                        sinkSite = option.sourceSite;
                        sourceSite = option.counterpartSite;
                    }
                }
            }
            List<Map<String, Object>> optionValues = new ArrayList<>();
            for (MoveOption option : moveOptions) {
                optionValues.add(option.toJsonMap());
            }
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("candidate_id", candidateId);
            values.put("anchor", anchor);
            values.put("group_id", groupId);
            values.put("path", Map.of(
                "rank", pathIndex(path),
                "slack_ns", numberField(path, "slack_ns", "slack")
            ));
            values.put("branch", Map.of(
                "detour_ratio", numberField(branch, "detour_ratio"),
                "routed_length_tiles", numberField(branch, "routed_length_tiles"),
                "direct_distance_tiles", numberField(branch, "direct_distance_tiles"),
                "appears_in_path_count", intField(branch, "appears_in_path_count", 1),
                "fanout", intField(branch, "fanout", 0)
            ));
            values.put("positions", Map.of(
                "source_xy", xy(sourceSite),
                "sink_xy", xy(sinkSite),
                "span_tiles", finiteDistance(sourceSite, sinkSite)
            ));
            values.put("move_options", optionValues);
            return values;
        }
    }

    private static final class MoveOption {
        private final String moveId;
        private final String side;
        private final String moveType;
        private final Cell cell;
        private final Site sourceSite;
        private final Site counterpartSite;
        private final SegmentContext segment;
        private final List<Net> impactedNets;
        private final LinkedHashMap<String, ProfileEvaluation> profileEvaluations;

        private MoveOption(
            String moveId,
            String side,
            String moveType,
            Cell cell,
            Site sourceSite,
            Site counterpartSite,
            SegmentContext segment,
            List<Net> impactedNets,
            LinkedHashMap<String, ProfileEvaluation> profileEvaluations
        ) {
            this.moveId = moveId;
            this.side = side;
            this.moveType = moveType;
            this.cell = cell;
            this.sourceSite = sourceSite;
            this.counterpartSite = counterpartSite;
            this.segment = segment;
            this.impactedNets = impactedNets;
            this.profileEvaluations = profileEvaluations;
        }

        private Map<String, Object> toJsonMap() {
            List<Integer> fanouts = new ArrayList<>();
            for (Net net : impactedNets) {
                fanouts.add(net.getSinkPins().size());
            }
            fanouts.sort(Integer::compareTo);
            List<Map<String, Object>> profiles = new ArrayList<>();
            for (ProfileEvaluation evaluation : profileEvaluations.values()) {
                profiles.add(evaluation.toJsonMap());
            }
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("move_id", moveId);
            values.put("move_type", moveType);
            values.put("side", side);
            values.put("cell", cell.getName());
            values.put("from_site", siteName(sourceSite));
            values.put("from_bel", belName(cell.getBEL()));
            values.put("cell_type", cell.getType());
            values.put("from_xy", xy(sourceSite));
            if (MOVE_TYPE_INTERMEDIATE.equals(moveType) && segment != null) {
                values.put("path_position", Map.of(
                    "logic_index", segment.logicIndex,
                    "logic_count", segment.logicCount
                ));
                values.put("segment", Map.of(
                    "prev_xy", xy(segment.previousSite),
                    "cell_xy", xy(sourceSite),
                    "next_xy", xy(segment.nextSite),
                    "old_segment_distance_tiles", segment.oldSegmentDistance
                ));
            } else {
                values.put("counterpart_xy", xy(counterpartSite));
            }
            values.put("impacted_nets", Map.of(
                "count", impactedNets.size(),
                "fanout_max", fanouts.isEmpty() ? 0 : fanouts.get(fanouts.size() - 1),
                "fanout_median", fanouts.isEmpty() ? 0 : fanouts.get(fanouts.size() / 2)
            ));
            values.put("profiles", profiles);
            return values;
        }
    }

    private static final class SelectedMove {
        private final MoveOption option;
        private final String requestedProfileName;
        private final List<ProfileAttempt> profileAttempts;

        private SelectedMove(
            MoveOption option,
            String requestedProfileName,
            List<ProfileAttempt> profileAttempts
        ) {
            this.option = option;
            this.requestedProfileName = requestedProfileName;
            this.profileAttempts = new ArrayList<>(profileAttempts);
        }

        private MovePlan representativePlan() {
            ProfileEvaluation evaluation = firstAvailableEvaluation(profileAttempts);
            if (evaluation == null || evaluation.bestPlan == null) {
                throw new IllegalArgumentException(
                    "selected detour move has no representative profile for " + option.moveId
                );
            }
            return evaluation.bestPlan;
        }
    }

    private static final class ProfileAttempt {
        private final String profileName;
        private final ProfileEvaluation evaluation;

        private ProfileAttempt(String profileName, ProfileEvaluation evaluation) {
            this.profileName = profileName;
            this.evaluation = evaluation;
        }
    }

    private static final class AppliedMove {
        private final String moveId;
        private final String requestedProfileName;
        private final MovePlan plan;
        private final int targetAttempts;
        private final int rejectedTargetCount;
        private final List<String> rejectedTargets;
        private final List<String> attemptedProfiles;
        private final List<String> failedProfiles;

        private AppliedMove(
            String moveId,
            String requestedProfileName,
            MovePlan plan,
            int targetAttempts,
            int rejectedTargetCount,
            List<String> rejectedTargets,
            List<String> attemptedProfiles,
            List<String> failedProfiles
        ) {
            this.moveId = moveId;
            this.requestedProfileName = requestedProfileName;
            this.plan = plan;
            this.targetAttempts = targetAttempts;
            this.rejectedTargetCount = rejectedTargetCount;
            this.rejectedTargets = new ArrayList<>(rejectedTargets);
            this.attemptedProfiles = new ArrayList<>(attemptedProfiles);
            this.failedProfiles = new ArrayList<>(failedProfiles);
        }

        private Map<String, Object> toJsonMap() {
            Map<String, Object> values = plan.toJsonMap();
            values.put("move_id", moveId);
            values.put("requested_profile", requestedProfileName);
            values.put("applied_profile", plan.profileName);
            values.put("profile_fallback_applied", !requestedProfileName.equals(plan.profileName));
            values.put("attempted_profiles", attemptedProfiles);
            values.put("failed_profiles", failedProfiles);
            values.put("profile_attempt_summary", profileAttemptSummary());
            values.put("target_attempts", targetAttempts);
            values.put("applied_target_rank", targetAttempts);
            values.put("rejected_target_count", rejectedTargetCount);
            if (!rejectedTargets.isEmpty()) {
                values.put("rejected_target_reasons", rejectedTargets);
            }
            return values;
        }

        private Map<String, Object> profileSummaryMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("move_id", moveId);
            values.put("cell", plan.cell.getName());
            values.put("requested_profile", requestedProfileName);
            values.put("applied_profile", plan.profileName);
            values.put("attempted_profiles", attemptedProfiles);
            values.put("failed_profiles", failedProfiles);
            values.put("summary", profileAttemptSummary());
            return values;
        }

        private String profileAttemptSummary() {
            if (failedProfiles.isEmpty() && requestedProfileName.equals(plan.profileName)) {
                return "Applied selected " + plan.profileName + " profile.";
            }
            if (failedProfiles.isEmpty()) {
                return "Applied " + plan.profileName + " profile.";
            }
            return "Could not find routable site for "
                + String.join(" or ", failedProfiles)
                + "; applied "
                + plan.profileName
                + ".";
        }
    }

    private static final class ProfileEvaluation {
        private final String profileName;
        private final MovePlan bestPlan;
        private final List<MovePlan> legalPlans;

        private ProfileEvaluation(String profileName, MovePlan bestPlan, List<MovePlan> legalPlans) {
            this.profileName = profileName;
            this.bestPlan = bestPlan;
            this.legalPlans = legalPlans;
        }

        private Map<String, Object> toJsonMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("profile", profileName);
            values.put("candidate_target_count", legalPlans.size());
            values.put("chosen_move_distance_tiles", bestPlan.moveDistance);
            if (MOVE_TYPE_INTERMEDIATE.equals(bestPlan.moveType)) {
                values.put("chosen_segment_gain_tiles", bestPlan.criticalGain);
            } else {
                values.put("chosen_critical_gain_tiles", bestPlan.criticalGain);
            }
            values.put("chosen_incident_growth_tiles", bestPlan.incidentGrowth);
            values.put("chosen_max_single_net_growth_tiles", bestPlan.maxSingleNetGrowth);
            return values;
        }
    }

    private static final class MovePlan {
        private final Cell cell;
        private final Site sourceSite;
        private final BEL sourceBel;
        private final Site targetSite;
        private final BEL targetBel;
        private final List<Net> impactedNets;
        private final Map<String, Object> branch;
        private final String moveType;
        private final SegmentContext segment;
        private final String profileName;
        private final double score;
        private final double criticalGain;
        private final double incidentGrowth;
        private final double maxSingleNetGrowth;
        private final double moveDistance;
        private final double stretchPenalty;
        private final double oldCriticalDistance;
        private final double newCriticalDistance;

        private MovePlan(
            Cell cell,
            Site sourceSite,
            BEL sourceBel,
            Site targetSite,
            BEL targetBel,
            List<Net> impactedNets,
            Map<String, Object> branch,
            String moveType,
            SegmentContext segment,
            String profileName,
            double score,
            double criticalGain,
            double incidentGrowth,
            double maxSingleNetGrowth,
            double moveDistance,
            double stretchPenalty,
            double oldCriticalDistance,
            double newCriticalDistance
        ) {
            this.cell = cell;
            this.sourceSite = sourceSite;
            this.sourceBel = sourceBel;
            this.targetSite = targetSite;
            this.targetBel = targetBel;
            this.impactedNets = impactedNets;
            this.branch = branch;
            this.moveType = moveType;
            this.segment = segment;
            this.profileName = profileName;
            this.score = score;
            this.criticalGain = criticalGain;
            this.incidentGrowth = incidentGrowth;
            this.maxSingleNetGrowth = maxSingleNetGrowth;
            this.moveDistance = moveDistance;
            this.stretchPenalty = stretchPenalty;
            this.oldCriticalDistance = oldCriticalDistance;
            this.newCriticalDistance = newCriticalDistance;
        }

        private Map<String, Object> toJsonMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("cell", cell.getName());
            values.put("cell_type", cell.getType());
            values.put("from_site", sourceSite.getName());
            values.put("from_bel", sourceBel.getName());
            values.put("to_site", targetSite.getName());
            values.put("to_bel", targetBel.getName());
            values.put("move_type", moveType);
            values.put("profile", profileName);
            values.put("detour_net", optionalString(branch, "net"));
            values.put("detour_ratio", numberField(branch, "detour_ratio"));
            values.put("source_pin", optionalString(branch, "source_pin"));
            values.put("sink_pin", optionalString(branch, "sink_pin"));
            values.put("score", score);
            if (MOVE_TYPE_INTERMEDIATE.equals(moveType)) {
                values.put("segment_gain_tiles", criticalGain);
                if (segment != null) {
                    values.put("logic_index", segment.logicIndex);
                    values.put("logic_count", segment.logicCount);
                    values.put("old_segment_distance_tiles", segment.oldSegmentDistance);
                    values.put("new_segment_distance_tiles", newCriticalDistance);
                }
            } else {
                values.put("critical_gain_tiles", criticalGain);
                values.put("old_critical_distance_tiles", oldCriticalDistance);
                values.put("new_critical_distance_tiles", newCriticalDistance);
            }
            values.put("incident_growth_tiles", incidentGrowth);
            values.put("max_single_net_growth_tiles", maxSingleNetGrowth);
            values.put("move_distance_tiles", moveDistance);
            values.put("stretch_penalty", stretchPenalty);
            List<String> nets = new ArrayList<>();
            for (Net net : impactedNets) {
                nets.add(net.getName());
            }
            values.put("impacted_nets", nets);
            return values;
        }
    }

    private static final class IncidentProfile {
        private final double centroidX;
        private final double centroidY;
        private final double oldDistance;

        private IncidentProfile(double centroidX, double centroidY, double oldDistance) {
            this.centroidX = centroidX;
            this.centroidY = centroidY;
            this.oldDistance = oldDistance;
        }

        private double distanceTo(Site site) {
            return pointDistance(site, centroidX, centroidY);
        }
    }

    private static final class IncidentStats {
        private final boolean accepted;
        private final double incidentGrowth;
        private final double stretchPenalty;
        private final double maxSingleGrowth;

        private IncidentStats(
            boolean accepted,
            double incidentGrowth,
            double stretchPenalty,
            double maxSingleGrowth
        ) {
            this.accepted = accepted;
            this.incidentGrowth = incidentGrowth;
            this.stretchPenalty = stretchPenalty;
            this.maxSingleGrowth = maxSingleGrowth;
        }
    }

    private static final class LocalTarget {
        private final Site site;
        private final BEL bel;
        private final double moveDistance;

        private LocalTarget(Site site, BEL bel, double moveDistance) {
            this.site = site;
            this.bel = bel;
            this.moveDistance = moveDistance;
        }
    }

    private static final class SegmentContext {
        private final int logicIndex;
        private final int logicCount;
        private final Site previousSite;
        private final Site nextSite;
        private final double oldSegmentDistance;

        private SegmentContext(
            int logicIndex,
            int logicCount,
            Site previousSite,
            Site nextSite,
            double oldSegmentDistance
        ) {
            this.logicIndex = logicIndex;
            this.logicCount = logicCount;
            this.previousSite = previousSite;
            this.nextSite = nextSite;
            this.oldSegmentDistance = oldSegmentDistance;
        }
    }

    private static final class IntermediateCandidate {
        private final String cellName;
        private final String previousCellName;
        private final String nextCellName;
        private final int logicIndex;
        private final int logicCount;

        private IntermediateCandidate(
            String cellName,
            String previousCellName,
            String nextCellName,
            int logicIndex,
            int logicCount
        ) {
            this.cellName = cellName;
            this.previousCellName = previousCellName;
            this.nextCellName = nextCellName;
            this.logicIndex = logicIndex;
            this.logicCount = logicCount;
        }
    }

    private static final class ProfileParams {
        private final String name;
        private final int radiusTiles;
        private final double criticalWeight;
        private final double incidentWeight;
        private final double stretchWeight;
        private final double moveWeight;
        private final double maxSingleNetGrowthTiles;
        private final double maxTotalIncidentGrowthRatio;
        private final double allowedGrowthTiles;

        private ProfileParams(
            String name,
            int radiusTiles,
            double criticalWeight,
            double incidentWeight,
            double stretchWeight,
            double moveWeight,
            double maxSingleNetGrowthTiles,
            double maxTotalIncidentGrowthRatio,
            double allowedGrowthTiles
        ) {
            this.name = name;
            this.radiusTiles = radiusTiles;
            this.criticalWeight = criticalWeight;
            this.incidentWeight = incidentWeight;
            this.stretchWeight = stretchWeight;
            this.moveWeight = moveWeight;
            this.maxSingleNetGrowthTiles = maxSingleNetGrowthTiles;
            this.maxTotalIncidentGrowthRatio = maxTotalIncidentGrowthRatio;
            this.allowedGrowthTiles = allowedGrowthTiles;
        }
    }
}
