package com.fpl26.rw.sandbox;

import com.fpl26.rw.context.WorkerCriticalPath;
import com.fpl26.rw.context.WorkerCriticalPathSegment;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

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
        if (affectedBranchSeeds != null) {
            for (SandboxAffectedBranchSeed seed : affectedBranchSeeds) {
                if (seed == null) {
                    continue;
                }
                String kind = seed.kind().jsonValue();
                generated(counters, kind);
                if (acceptedSemanticSeeds >= caps.semanticSeedCap()) {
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
                            hasAnyAnchor(seed)
                                ? "no_full_critical_path_crosses_seed_branch"
                                : "missing_seed_branch_anchor"
                        )
                    );
                    acceptedSemanticSeeds++;
                    continue;
                }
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
                acceptedSemanticSeeds++;
            }
        }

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

    private static boolean seedMatchesSegment(
        SandboxAffectedBranchSeed seed,
        WorkerCriticalPathSegment segment
    ) {
        if (seed == null || segment == null) {
            return false;
        }
        return fieldMatches(seed.netName(), segment.netName())
            && sourceMatches(seed, segment.sourcePinName())
            && fieldMatches(seed.sinkPinName(), segment.sinkPinName());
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
