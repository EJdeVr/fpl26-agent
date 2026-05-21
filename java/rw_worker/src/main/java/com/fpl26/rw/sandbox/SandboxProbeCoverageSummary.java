package com.fpl26.rw.sandbox;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public record SandboxProbeCoverageSummary(
    Map<String, KindCoverage> coverageByKind,
    List<UnresolvedSeed> unresolvedSeedSamples,
    DerivedCaps derivedCaps,
    int generatedProbeSeedCount,
    int resolvedFullPathProbeCount,
    int unresolvedProbeSeedCount,
    int cappedProbeSeedCount
) {
    private static final int MAX_UNRESOLVED_SAMPLES = 32;

    public SandboxProbeCoverageSummary {
        coverageByKind = coverageByKind == null ? Map.of() : Map.copyOf(coverageByKind);
        unresolvedSeedSamples = unresolvedSeedSamples == null
            ? List.of()
            : List.copyOf(unresolvedSeedSamples);
        derivedCaps = derivedCaps == null ? DerivedCaps.forBudget(0) : derivedCaps;
        generatedProbeSeedCount = Math.max(0, generatedProbeSeedCount);
        resolvedFullPathProbeCount = Math.max(0, resolvedFullPathProbeCount);
        unresolvedProbeSeedCount = Math.max(0, unresolvedProbeSeedCount);
        cappedProbeSeedCount = Math.max(0, cappedProbeSeedCount);
    }

    public static SandboxProbeCoverageSummary empty() {
        return new SandboxProbeCoverageSummary(
            Map.of(),
            List.of(),
            DerivedCaps.forBudget(SandboxAffectedPathResolver.DEFAULT_PROBE_BUDGET),
            0,
            0,
            0,
            0
        );
    }

    static SandboxProbeCoverageSummary fromCounters(
        Map<String, MutableCoverage> counters,
        Collection<UnresolvedSeed> unresolvedSeeds,
        DerivedCaps caps
    ) {
        Map<String, KindCoverage> coverage = new LinkedHashMap<>();
        int generated = 0;
        int resolved = 0;
        int unresolved = 0;
        int capped = 0;
        if (counters != null) {
            for (Map.Entry<String, MutableCoverage> entry : counters.entrySet()) {
                MutableCoverage value = entry.getValue();
                KindCoverage row = new KindCoverage(
                    entry.getKey(),
                    value.generated,
                    value.resolvedFullPath,
                    value.unresolved,
                    value.capped
                );
                coverage.put(entry.getKey(), row);
                generated += row.generated();
                resolved += row.resolvedFullPath();
                unresolved += row.unresolved();
                capped += row.capped();
            }
        }
        List<UnresolvedSeed> samples = new ArrayList<>();
        if (unresolvedSeeds != null) {
            for (UnresolvedSeed seed : unresolvedSeeds) {
                if (samples.size() >= MAX_UNRESOLVED_SAMPLES) {
                    break;
                }
                samples.add(seed);
            }
        }
        return new SandboxProbeCoverageSummary(
            coverage,
            samples,
            caps,
            generated,
            resolved,
            unresolved,
            capped
        );
    }

    public Map<String, Object> toMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        Map<String, Object> byKind = new LinkedHashMap<>();
        for (Map.Entry<String, KindCoverage> entry : coverageByKind.entrySet()) {
            byKind.put(entry.getKey(), entry.getValue().toMap());
        }
        List<Map<String, Object>> unresolved = new ArrayList<>();
        for (UnresolvedSeed seed : unresolvedSeedSamples) {
            unresolved.add(seed.toMap());
        }
        values.put("probe_coverage_by_kind", byKind);
        values.put("unresolved_seed_samples", unresolved);
        values.put("derived_caps", derivedCaps.toMap());
        values.put("generated_probe_seed_count", generatedProbeSeedCount);
        values.put("resolved_full_path_probe_count", resolvedFullPathProbeCount);
        values.put("unresolved_probe_seed_count", unresolvedProbeSeedCount);
        values.put("capped_probe_seed_count", cappedProbeSeedCount);
        return values;
    }

    public record KindCoverage(
        String kind,
        int generated,
        int resolvedFullPath,
        int unresolved,
        int capped
    ) {
        public KindCoverage {
            kind = kind == null ? "" : kind;
            generated = Math.max(0, generated);
            resolvedFullPath = Math.max(0, resolvedFullPath);
            unresolved = Math.max(0, unresolved);
            capped = Math.max(0, capped);
        }

        public Map<String, Object> toMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("kind", kind);
            values.put("generated", generated);
            values.put("resolved_full_path", resolvedFullPath);
            values.put("unresolved", unresolved);
            values.put("capped", capped);
            return values;
        }
    }

    public record UnresolvedSeed(
        String kind,
        String seedKey,
        String stableDigest,
        String sourcePinName,
        String sinkPinName,
        String netName,
        String reason
    ) {
        public UnresolvedSeed {
            kind = kind == null ? "" : kind;
            seedKey = seedKey == null ? "" : seedKey;
            stableDigest = stableDigest == null ? "" : stableDigest;
            sourcePinName = sourcePinName == null ? "" : sourcePinName;
            sinkPinName = sinkPinName == null ? "" : sinkPinName;
            netName = netName == null ? "" : netName;
            reason = reason == null ? "" : reason;
        }

        public static UnresolvedSeed of(SandboxAffectedBranchSeed seed, String reason) {
            return new UnresolvedSeed(
                seed == null ? "" : seed.kind().jsonValue(),
                seed == null ? "" : seed.seedKey(),
                seed == null ? "" : seed.stableDigest(),
                seed == null ? "" : seed.sourcePinName(),
                seed == null ? "" : seed.sinkPinName(),
                seed == null ? "" : seed.netName(),
                reason
            );
        }

        public Map<String, Object> toMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("kind", kind);
            values.put("seed_key", seedKey);
            values.put("stable_digest", stableDigest);
            values.put("source_pin_name", sourcePinName);
            values.put("sink_pin_name", sinkPinName);
            values.put("net_name", netName);
            values.put("reason", reason);
            return values;
        }
    }

    public record DerivedCaps(
        int probeBudget,
        int vivadoPathReserve,
        int semanticSeedCap,
        int endpointCapPerBranch,
        int highFanoutSampleCap,
        int repairAuditSeedCap,
        int siblingPathReserve,
        int siblingPerFamilyCap,
        int siblingPerEndpointCap,
        int finalFullPathCap
    ) {
        public DerivedCaps {
            probeBudget = Math.max(1, probeBudget);
            vivadoPathReserve = Math.max(1, vivadoPathReserve);
            semanticSeedCap = Math.max(0, semanticSeedCap);
            endpointCapPerBranch = Math.max(1, endpointCapPerBranch);
            highFanoutSampleCap = Math.max(1, highFanoutSampleCap);
            repairAuditSeedCap = Math.max(1, repairAuditSeedCap);
            siblingPathReserve = Math.max(0, siblingPathReserve);
            siblingPerFamilyCap = Math.max(1, siblingPerFamilyCap);
            siblingPerEndpointCap = Math.max(1, siblingPerEndpointCap);
            finalFullPathCap = Math.max(1, finalFullPathCap);
        }

        public static DerivedCaps forBudget(int requestedBudget) {
            int budget = requestedBudget <= 0
                ? SandboxAffectedPathResolver.DEFAULT_PROBE_BUDGET
                : requestedBudget;
            int vivadoReserve = Math.min(budget, Math.min(96, Math.max(1, budget / 4)));
            int semanticCap = Math.max(0, budget - vivadoReserve);
            return new DerivedCaps(
                budget,
                vivadoReserve,
                semanticCap,
                Math.max(1, Math.min(8, budget / 64)),
                Math.max(1, Math.min(16, budget / 32)),
                Math.max(1, Math.min(semanticCap, budget / 8)),
                Math.min(16, Math.max(0, budget / 32)),
                4,
                4,
                budget
            );
        }

        public Map<String, Object> toMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("probe_budget", probeBudget);
            values.put("vivado_path_reserve", vivadoPathReserve);
            values.put("semantic_seed_cap", semanticSeedCap);
            values.put("endpoint_cap_per_branch", endpointCapPerBranch);
            values.put("high_fanout_sample_cap", highFanoutSampleCap);
            values.put("repair_audit_seed_cap", repairAuditSeedCap);
            values.put("sibling_path_reserve", siblingPathReserve);
            values.put("sibling_per_family_cap", siblingPerFamilyCap);
            values.put("sibling_per_endpoint_cap", siblingPerEndpointCap);
            values.put("final_full_path_cap", finalFullPathCap);
            return values;
        }
    }

    static final class MutableCoverage {
        int generated;
        int resolvedFullPath;
        int unresolved;
        int capped;
    }
}
