package com.fpl26.rw.sandbox;

import com.fpl26.rw.context.WorkerCriticalPath;
import com.fpl26.rw.context.WorkerCriticalPathSegment;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class SandboxAffectedPathResolver {
    public static final int DEFAULT_PROBE_BUDGET = 512;

    private SandboxAffectedPathResolver() {
    }

    /*
     * This resolver is intentionally bounded. It converts tactic-owned branch
     * seeds into full setup-style path probes only when an existing Vivado/RW
     * critical-path skeleton crosses that branch. It does not ask RapidWright
     * for the full-design max path, and it does not enumerate net fanout.
     */
    public static Result resolve(
        Collection<WorkerCriticalPath> criticalPaths,
        Collection<SandboxAffectedBranchSeed> affectedBranchSeeds,
        int probeBudget
    ) {
        SandboxProbeCoverageSummary.DerivedCaps caps =
            SandboxProbeCoverageSummary.DerivedCaps.forBudget(probeBudget);
        Map<String, SandboxProbeCoverageSummary.MutableCoverage> counters =
            new LinkedHashMap<>();
        List<SandboxProbeCoverageSummary.UnresolvedSeed> unresolvedSeeds =
            new ArrayList<>();
        Map<String, SandboxResolvedPathProbe> probes = new LinkedHashMap<>();
        List<WorkerCriticalPath> paths = uniqueCriticalPaths(criticalPaths);
        Map<String, SiblingContext> directSiblingContexts = new LinkedHashMap<>();
        LinkedHashSet<String> editFamilyKeys = familyKeysForSeeds(affectedBranchSeeds);

        int emittedVivadoPaths = 0;
        String vivadoKind = SandboxAffectedBranchKind.VIVADO_CRITICAL_PATH.jsonValue();
        for (WorkerCriticalPath path : paths) {
            generated(counters, vivadoKind);
            if (emittedVivadoPaths >= caps.vivadoPathReserve()) {
                capped(counters, vivadoKind);
                continue;
            }
            if (probes.size() >= caps.finalFullPathCap()) {
                capped(counters, vivadoKind);
                continue;
            }
            SandboxResolvedPathProbe probe = SandboxResolvedPathProbe.vivadoCriticalPath(path);
            probes.putIfAbsent(probe.stableKey(), probe);
            resolved(counters, vivadoKind);
            emittedVivadoPaths++;
        }

        int acceptedSemanticSeeds = 0;
        int acceptedRepairAuditSeeds = 0;
        if (affectedBranchSeeds != null) {
            for (SandboxAffectedBranchSeed seed : prioritizedSeeds(affectedBranchSeeds)) {
                if (seed == null) {
                    continue;
                }
                String kind = seed.kind().jsonValue();
                generated(counters, kind);
                if (
                    seed.kind() == SandboxAffectedBranchKind.REPAIR_SCOPE_BRANCH
                        && acceptedRepairAuditSeeds >= caps.repairAuditSeedCap()
                ) {
                    capped(counters, kind);
                    continue;
                }
                if (
                    seed.kind() != SandboxAffectedBranchKind.REPAIR_SCOPE_BRANCH
                        && acceptedSemanticSeeds >= caps.semanticSeedCap()
                ) {
                    capped(counters, kind);
                    continue;
                }
                int seedCap = seed.kind() == SandboxAffectedBranchKind.REPAIR_SCOPE_BRANCH
                    ? Math.min(caps.endpointCapPerBranch(), caps.repairAuditSeedCap())
                    : caps.endpointCapPerBranch();
                List<SandboxResolvedPathProbe> matches =
                    resolvedProbesForSeed(seed, paths, seedCap);
                if (matches.isEmpty()) {
                    unresolved(counters, kind);
                    unresolvedSeeds.add(
                        SandboxProbeCoverageSummary.UnresolvedSeed.of(
                            seed,
                            unresolvedReasonForSeed(seed)
                        )
                    );
                    if (seed.kind() == SandboxAffectedBranchKind.REPAIR_SCOPE_BRANCH) {
                        acceptedRepairAuditSeeds++;
                    } else {
                        acceptedSemanticSeeds++;
                    }
                    continue;
                }
                recordDirectSiblingContexts(directSiblingContexts, seed, matches);
                boolean addedOrMatched = false;
                for (SandboxResolvedPathProbe probe : matches) {
                    if (probes.size() >= caps.finalFullPathCap()) {
                        capped(counters, kind);
                        break;
                    }
                    probes.putIfAbsent(probe.stableKey(), probe);
                    addedOrMatched = true;
                }
                if (addedOrMatched) {
                    resolved(counters, kind);
                }
                if (seed.kind() == SandboxAffectedBranchKind.REPAIR_SCOPE_BRANCH) {
                    acceptedRepairAuditSeeds++;
                } else {
                    acceptedSemanticSeeds++;
                }
            }
        }

        addSiblingReserveProbes(
            paths,
            directSiblingContexts,
            editFamilyKeys,
            counters,
            probes,
            caps
        );

        List<SandboxResolvedPathProbe> resolvedProbes = List.copyOf(probes.values());
        SandboxProbeCoverageSummary coverage = SandboxProbeCoverageSummary.fromCounters(
            counters,
            unresolvedSeeds,
            caps
        );
        return new Result(
            resolvedProbes,
            uniqueProbePaths(resolvedProbes),
            coverage
        );
    }

    private static List<SandboxAffectedBranchSeed> prioritizedSeeds(
        Collection<SandboxAffectedBranchSeed> seeds
    ) {
        if (seeds == null || seeds.isEmpty()) {
            return List.of();
        }
        List<IndexedSeed> indexed = new ArrayList<>();
        int index = 0;
        for (SandboxAffectedBranchSeed seed : seeds) {
            if (seed != null) {
                indexed.add(new IndexedSeed(seed, index));
            }
            index++;
        }
        indexed.sort(
            Comparator
                .comparingInt((IndexedSeed row) -> seedPriority(row.seed()))
                .thenComparingInt(IndexedSeed::index)
        );
        List<SandboxAffectedBranchSeed> ordered = new ArrayList<>();
        for (IndexedSeed row : indexed) {
            ordered.add(row.seed());
        }
        return List.copyOf(ordered);
    }

    private static int seedPriority(SandboxAffectedBranchSeed seed) {
        if (seed == null || seed.kind() == null) {
            return 100;
        }
        return switch (seed.kind()) {
            case FF_CLONE_Q_MOVED_SINK,
                LUT_CLONE_O_MOVED_SINK,
                SHORTCONE_NEW_OUTPUT_MOVED_SINK,
                ED_DESTINATION_MOVED_SINK -> 10;
            case FF_ORIGINAL_Q_MOVED_SINK_NOOP_COUNTERPART,
                LUT_ORIGINAL_O_MOVED_SINK_NOOP_COUNTERPART,
                ED_SOURCE_MOVED_SINK_NOOP_COUNTERPART -> 20;
            case REPAIR_SCOPE_BRANCH -> 30;
            case FF_BOUNDARY_INPUT_TO_CLONE,
                LUT_BOUNDARY_INPUT_TO_CLONE,
                SHORTCONE_BOUNDARY_INPUT,
                ED_DESTINATION_EXISTING_SINK -> 40;
            case FF_ORIGINAL_Q_RETAINED_SINK,
                LUT_ORIGINAL_O_RETAINED_SINK,
                ED_SOURCE_RETAINED_SINK -> 50;
            default -> 60;
        };
    }

    private static List<SandboxResolvedPathProbe> resolvedProbesForSeed(
        SandboxAffectedBranchSeed seed,
        List<WorkerCriticalPath> paths,
        int endpointCap
    ) {
        if (seed == null || paths == null || paths.isEmpty() || !hasAnyAnchor(seed)) {
            return List.of();
        }
        List<SandboxResolvedPathProbe> matches = new ArrayList<>();
        for (WorkerCriticalPath path : paths) {
            List<WorkerCriticalPathSegment> segments = path.segments();
            for (int index = 0; index < segments.size(); index++) {
                WorkerCriticalPathSegment segment = segments.get(index);
                if (!seedMatchesSegment(seed, segment)) {
                    continue;
                }
                matches.add(
                    SandboxResolvedPathProbe.affectedBranch(seed, path, index, segment)
                );
                if (matches.size() >= Math.max(1, endpointCap)) {
                    return List.copyOf(matches);
                }
            }
        }
        return List.copyOf(matches);
    }

    private static String unresolvedReasonForSeed(SandboxAffectedBranchSeed seed) {
        if (!hasAnyAnchor(seed)) {
            return "missing_seed_branch_anchor";
        }
        if (seed == null || seed.sinkPinName().isEmpty()) {
            return "missing_sink_pin_for_full_path_probe";
        }
        return "no_full_critical_path_crosses_seed_branch";
    }

    private static void addSiblingReserveProbes(
        List<WorkerCriticalPath> paths,
        Map<String, SiblingContext> directSiblingContexts,
        Set<String> editFamilyKeys,
        Map<String, SandboxProbeCoverageSummary.MutableCoverage> counters,
        Map<String, SandboxResolvedPathProbe> probes,
        SandboxProbeCoverageSummary.DerivedCaps caps
    ) {
        if (paths == null || paths.isEmpty() || caps.siblingPathReserve() <= 0) {
            return;
        }
        int remainingReserve = caps.siblingPathReserve();
        remainingReserve = addDirectContextSiblings(
            paths,
            directSiblingContexts,
            counters,
            probes,
            caps,
            remainingReserve
        );
        if (remainingReserve <= 0) {
            return;
        }
        addEditFamilySiblings(
            paths,
            editFamilyKeys,
            directSiblingContexts,
            counters,
            probes,
            caps,
            remainingReserve
        );
    }

    private static int addDirectContextSiblings(
        List<WorkerCriticalPath> paths,
        Map<String, SiblingContext> directSiblingContexts,
        Map<String, SandboxProbeCoverageSummary.MutableCoverage> counters,
        Map<String, SandboxResolvedPathProbe> probes,
        SandboxProbeCoverageSummary.DerivedCaps caps,
        int remainingReserve
    ) {
        if (directSiblingContexts == null || directSiblingContexts.isEmpty()) {
            return remainingReserve;
        }
        String kind = SandboxAffectedBranchKind.VIVADO_SIBLING_CRITICAL_PATH.jsonValue();
        int selected = 0;
        Map<String, Integer> selectedByFamily = new LinkedHashMap<>();
        Map<String, Integer> selectedByEndpoint = new LinkedHashMap<>();
        for (SiblingContext context : directSiblingContexts.values()) {
            if (remainingReserve <= 0 || selected >= caps.siblingPathReserve()) {
                break;
            }
            for (WorkerCriticalPath path : paths) {
                if (remainingReserve <= 0 || selected >= caps.siblingPathReserve()) {
                    break;
                }
                if (!isSiblingCandidate(path, context)) {
                    continue;
                }
                generated(counters, kind);
                if (
                    selectedByFamily.getOrDefault(context.familyKey(), 0) >= caps.siblingPerFamilyCap()
                        || selectedByEndpoint.getOrDefault(context.endpointPin(), 0) >= caps.siblingPerEndpointCap()
                        || probes.size() >= caps.finalFullPathCap()
                ) {
                    capped(counters, kind);
                    continue;
                }
                SandboxResolvedPathProbe probe = siblingProbe(
                    SandboxAffectedBranchKind.VIVADO_SIBLING_CRITICAL_PATH,
                    context.familyKey(),
                    path,
                    "sibling_path_present_in_diverse_vivado_context"
                );
                probes.putIfAbsent(probe.stableKey(), probe);
                resolved(counters, kind);
                selectedByFamily.merge(context.familyKey(), 1, Integer::sum);
                selectedByEndpoint.merge(context.endpointPin(), 1, Integer::sum);
                selected++;
                remainingReserve--;
            }
        }
        return remainingReserve;
    }

    private static void addEditFamilySiblings(
        List<WorkerCriticalPath> paths,
        Set<String> editFamilyKeys,
        Map<String, SiblingContext> directSiblingContexts,
        Map<String, SandboxProbeCoverageSummary.MutableCoverage> counters,
        Map<String, SandboxResolvedPathProbe> probes,
        SandboxProbeCoverageSummary.DerivedCaps caps,
        int remainingReserve
    ) {
        if (editFamilyKeys == null || editFamilyKeys.isEmpty() || remainingReserve <= 0) {
            return;
        }
        String kind = SandboxAffectedBranchKind.EDIT_FAMILY_SIBLING_PATH.jsonValue();
        LinkedHashSet<String> directContextKeys = new LinkedHashSet<>();
        if (directSiblingContexts != null) {
            directContextKeys.addAll(directSiblingContexts.keySet());
        }
        Map<String, List<WorkerCriticalPath>> groups = groupedPathsByFamilyEndpoint(
            paths,
            editFamilyKeys,
            directContextKeys
        );
        int selected = 0;
        Map<String, Integer> selectedByFamily = new LinkedHashMap<>();
        Map<String, Integer> selectedByEndpoint = new LinkedHashMap<>();
        for (Map.Entry<String, List<WorkerCriticalPath>> entry : groups.entrySet()) {
            if (remainingReserve <= 0 || selected >= caps.siblingPathReserve()) {
                break;
            }
            List<WorkerCriticalPath> groupPaths = entry.getValue();
            if (groupPaths.size() < 2) {
                continue;
            }
            String familyKey = familyKeyFromGroupKey(entry.getKey());
            String endpointPin = endpointFromGroupKey(entry.getKey());
            for (WorkerCriticalPath path : groupPaths) {
                if (remainingReserve <= 0 || selected >= caps.siblingPathReserve()) {
                    break;
                }
                generated(counters, kind);
                if (
                    selectedByFamily.getOrDefault(familyKey, 0) >= caps.siblingPerFamilyCap()
                        || selectedByEndpoint.getOrDefault(endpointPin, 0) >= caps.siblingPerEndpointCap()
                        || probes.size() >= caps.finalFullPathCap()
                ) {
                    capped(counters, kind);
                    continue;
                }
                SandboxResolvedPathProbe probe = siblingProbe(
                    SandboxAffectedBranchKind.EDIT_FAMILY_SIBLING_PATH,
                    familyKey,
                    path,
                    "edit_family_indexed_sibling_in_diverse_context"
                );
                probes.putIfAbsent(probe.stableKey(), probe);
                resolved(counters, kind);
                selectedByFamily.merge(familyKey, 1, Integer::sum);
                selectedByEndpoint.merge(endpointPin, 1, Integer::sum);
                selected++;
                remainingReserve--;
            }
        }
    }

    private static SandboxResolvedPathProbe siblingProbe(
        SandboxAffectedBranchKind kind,
        String familyKey,
        WorkerCriticalPath path,
        String resolutionKind
    ) {
        WorkerCriticalPathSegment firstSegment =
            path == null || path.segments().isEmpty()
                ? new WorkerCriticalPathSegment("", "", "")
                : path.segments().get(0);
        return SandboxResolvedPathProbe.siblingPath(
            kind,
            familyKey,
            path == null ? "" : path.endpointPin(),
            path,
            path == null || path.segments().isEmpty() ? -1 : 0,
            firstSegment,
            resolutionKind
        );
    }

    private static boolean isSiblingCandidate(
        WorkerCriticalPath path,
        SiblingContext context
    ) {
        if (path == null || context == null || !context.endpointPin().equals(path.endpointPin())) {
            return false;
        }
        if (context.directPathKeys().contains(SandboxResolvedPathProbe.pathKey(path))) {
            return false;
        }
        return pathFamilyKeys(path).contains(context.familyKey());
    }

    private static Map<String, List<WorkerCriticalPath>> groupedPathsByFamilyEndpoint(
        List<WorkerCriticalPath> paths,
        Set<String> editFamilyKeys,
        Set<String> excludedGroupKeys
    ) {
        Map<String, List<WorkerCriticalPath>> groups = new LinkedHashMap<>();
        if (paths == null || editFamilyKeys == null || editFamilyKeys.isEmpty()) {
            return groups;
        }
        for (WorkerCriticalPath path : paths) {
            for (String familyKey : pathFamilyKeys(path)) {
                if (!editFamilyKeys.contains(familyKey)) {
                    continue;
                }
                String groupKey = siblingGroupKey(familyKey, path.endpointPin());
                if (excludedGroupKeys != null && excludedGroupKeys.contains(groupKey)) {
                    continue;
                }
                groups.computeIfAbsent(groupKey, ignored -> new ArrayList<>()).add(path);
            }
        }
        return groups;
    }

    private static void recordDirectSiblingContexts(
        Map<String, SiblingContext> contexts,
        SandboxAffectedBranchSeed seed,
        List<SandboxResolvedPathProbe> matches
    ) {
        if (contexts == null || seed == null || matches == null || matches.isEmpty()) {
            return;
        }
        for (String familyKey : familyKeysForSeed(seed)) {
            for (SandboxResolvedPathProbe probe : matches) {
                WorkerCriticalPath path = probe == null ? null : probe.path();
                if (path == null || path.endpointPin().isEmpty()) {
                    continue;
                }
                String contextKey = siblingGroupKey(familyKey, path.endpointPin());
                SiblingContext existing = contexts.get(contextKey);
                SiblingContext next = existing == null
                    ? new SiblingContext(familyKey, path.endpointPin(), new LinkedHashSet<>())
                    : existing;
                next.directPathKeys().add(SandboxResolvedPathProbe.pathKey(path));
                contexts.putIfAbsent(contextKey, next);
            }
        }
    }

    private static LinkedHashSet<String> familyKeysForSeeds(
        Collection<SandboxAffectedBranchSeed> seeds
    ) {
        LinkedHashSet<String> keys = new LinkedHashSet<>();
        if (seeds == null) {
            return keys;
        }
        for (SandboxAffectedBranchSeed seed : seeds) {
            keys.addAll(familyKeysForSeed(seed));
        }
        return keys;
    }

    private static LinkedHashSet<String> familyKeysForSeed(SandboxAffectedBranchSeed seed) {
        LinkedHashSet<String> keys = new LinkedHashSet<>();
        if (seed == null) {
            return keys;
        }
        addFamilyKey(keys, "pin", seed.sourcePinName());
        addFamilyKey(keys, "pin", seed.noopCounterpartPinName());
        addFamilyKey(keys, "pin", seed.sinkPinName());
        addFamilyKey(keys, "net", seed.netName());
        addFamilyKey(keys, "net", seed.noopCounterpartNetName());
        return keys;
    }

    private static LinkedHashSet<String> pathFamilyKeys(WorkerCriticalPath path) {
        LinkedHashSet<String> keys = new LinkedHashSet<>();
        if (path == null) {
            return keys;
        }
        addFamilyKey(keys, "pin", path.startpointPin());
        if (!path.segments().isEmpty()) {
            WorkerCriticalPathSegment first = path.segments().get(0);
            addFamilyKey(keys, "pin", first.sourcePinName());
            addFamilyKey(keys, "net", first.netName());
        }
        return keys;
    }

    private static void addFamilyKey(Set<String> keys, String prefix, String value) {
        String key = indexedFamilyKey(prefix, value);
        if (!key.isEmpty()) {
            keys.add(key);
        }
    }

    private static String indexedFamilyKey(String prefix, String value) {
        String text = value == null ? "" : value.replace('\\', '/');
        if (text.isEmpty() || !text.matches(".*\\[\\d+\\].*")) {
            return "";
        }
        return (prefix == null ? "" : prefix)
            + ":"
            + text.replaceAll("\\[\\d+\\]", "[]");
    }

    private static String siblingGroupKey(String familyKey, String endpointPin) {
        return (familyKey == null ? "" : familyKey)
            + "|endpoint="
            + (endpointPin == null ? "" : endpointPin);
    }

    private static String familyKeyFromGroupKey(String groupKey) {
        String key = groupKey == null ? "" : groupKey;
        int marker = key.lastIndexOf("|endpoint=");
        return marker < 0 ? key : key.substring(0, marker);
    }

    private static String endpointFromGroupKey(String groupKey) {
        String key = groupKey == null ? "" : groupKey;
        int marker = key.lastIndexOf("|endpoint=");
        return marker < 0 ? "" : key.substring(marker + "|endpoint=".length());
    }

    private static boolean seedMatchesSegment(
        SandboxAffectedBranchSeed seed,
        WorkerCriticalPathSegment segment
    ) {
        if (seed == null || segment == null) {
            return false;
        }
        return netMatches(seed, segment.netName())
            && sourceMatches(seed, segment.sourcePinName())
            && fieldMatches(seed.sinkPinName(), segment.sinkPinName());
    }

    private static boolean netMatches(SandboxAffectedBranchSeed seed, String segmentNet) {
        if (seed.netName().isEmpty() && seed.noopCounterpartNetName().isEmpty()) {
            return true;
        }
        return fieldMatches(seed.netName(), segmentNet)
            || fieldMatches(seed.noopCounterpartNetName(), segmentNet);
    }

    private static boolean sourceMatches(SandboxAffectedBranchSeed seed, String segmentSource) {
        if (seed.sourcePinName().isEmpty() && seed.noopCounterpartPinName().isEmpty()) {
            return true;
        }
        return fieldMatches(seed.sourcePinName(), segmentSource)
            || fieldMatches(seed.noopCounterpartPinName(), segmentSource);
    }

    private static boolean fieldMatches(String expected, String actual) {
        return expected == null || expected.isEmpty() || expected.equals(actual);
    }

    private static boolean hasAnyAnchor(SandboxAffectedBranchSeed seed) {
        return seed != null
            && (
                !seed.netName().isEmpty()
                    || !seed.sourcePinName().isEmpty()
                    || !seed.noopCounterpartPinName().isEmpty()
                    || !seed.sinkPinName().isEmpty()
            );
    }

    private static List<WorkerCriticalPath> uniqueCriticalPaths(
        Collection<WorkerCriticalPath> criticalPaths
    ) {
        if (criticalPaths == null || criticalPaths.isEmpty()) {
            return List.of();
        }
        List<WorkerCriticalPath> sorted = new ArrayList<>();
        for (WorkerCriticalPath path : criticalPaths) {
            if (path != null && !path.segments().isEmpty()) {
                sorted.add(path);
            }
        }
        sorted.sort(
            Comparator
                .comparingInt(WorkerCriticalPath::pathIndex)
                .thenComparing(WorkerCriticalPath::startpointPin)
                .thenComparing(WorkerCriticalPath::endpointPin)
        );
        Map<String, WorkerCriticalPath> unique = new LinkedHashMap<>();
        for (WorkerCriticalPath path : sorted) {
            unique.putIfAbsent(SandboxResolvedPathProbe.pathKey(path), path);
        }
        return List.copyOf(unique.values());
    }

    private static List<WorkerCriticalPath> uniqueProbePaths(
        Collection<SandboxResolvedPathProbe> probes
    ) {
        if (probes == null || probes.isEmpty()) {
            return List.of();
        }
        Map<String, WorkerCriticalPath> paths = new LinkedHashMap<>();
        for (SandboxResolvedPathProbe probe : probes) {
            if (probe == null || probe.path() == null) {
                continue;
            }
            paths.putIfAbsent(SandboxResolvedPathProbe.pathKey(probe.path()), probe.path());
        }
        return List.copyOf(paths.values());
    }

    private static void generated(
        Map<String, SandboxProbeCoverageSummary.MutableCoverage> counters,
        String kind
    ) {
        counter(counters, kind).generated++;
    }

    private static void resolved(
        Map<String, SandboxProbeCoverageSummary.MutableCoverage> counters,
        String kind
    ) {
        counter(counters, kind).resolvedFullPath++;
    }

    private static void unresolved(
        Map<String, SandboxProbeCoverageSummary.MutableCoverage> counters,
        String kind
    ) {
        counter(counters, kind).unresolved++;
    }

    private static void capped(
        Map<String, SandboxProbeCoverageSummary.MutableCoverage> counters,
        String kind
    ) {
        counter(counters, kind).capped++;
    }

    private static SandboxProbeCoverageSummary.MutableCoverage counter(
        Map<String, SandboxProbeCoverageSummary.MutableCoverage> counters,
        String kind
    ) {
        String key = kind == null ? "" : kind;
        return counters.computeIfAbsent(
            key,
            ignored -> new SandboxProbeCoverageSummary.MutableCoverage()
        );
    }

    private record SiblingContext(
        String familyKey,
        String endpointPin,
        LinkedHashSet<String> directPathKeys
    ) {
        private SiblingContext {
            familyKey = familyKey == null ? "" : familyKey;
            endpointPin = endpointPin == null ? "" : endpointPin;
            directPathKeys = directPathKeys == null ? new LinkedHashSet<>() : directPathKeys;
        }
    }

    private record IndexedSeed(SandboxAffectedBranchSeed seed, int index) {
        private IndexedSeed {
            index = Math.max(0, index);
        }
    }

    public record Result(
        List<SandboxResolvedPathProbe> probes,
        List<WorkerCriticalPath> fullPaths,
        SandboxProbeCoverageSummary coverageSummary
    ) {
        public Result {
            probes = probes == null ? List.of() : List.copyOf(probes);
            fullPaths = fullPaths == null ? List.of() : List.copyOf(fullPaths);
            coverageSummary = coverageSummary == null
                ? SandboxProbeCoverageSummary.empty()
                : coverageSummary;
        }
    }
}
