package com.fpl26.rw.sandbox;

import com.fpl26.rw.context.WorkerCriticalPath;
import com.fpl26.rw.sandbox.SandboxPhysicalDiff.PinConnectivityChange;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Queue;
import java.util.Set;
import java.util.TreeMap;

/**
 * Builds the deterministic bounded probe union shared by no-op and every
 * sandbox edit candidate. Candidate ids are retained only as provenance on a
 * probe; they are never part of the stable probe key used for de-duplication.
 */
public final class SandboxProbeUnionBuilder {
    private SandboxProbeUnionBuilder() {
    }

    public static Result build(
        List<WorkerCriticalPath> vivadoCriticalPaths,
        List<CandidateDiffContribution> candidateDiffs,
        Config config
    ) {
        Config effective = config == null ? Config.defaultConfig() : config;
        LinkedHashMap<String, SandboxProbeSpec> selected = new LinkedHashMap<>();
        int vivadoConsidered = 0;
        int vivadoLimit = effective.maxVivadoCriticalPaths() <= 0
            ? Integer.MAX_VALUE
            : effective.maxVivadoCriticalPaths();
        if (vivadoCriticalPaths != null) {
            for (WorkerCriticalPath path : vivadoCriticalPaths) {
                if (path == null || vivadoConsidered >= vivadoLimit) {
                    continue;
                }
                SandboxProbeSpec probe = SandboxProbeSpec.vivadoCriticalPath(path);
                putOrMerge(selected, probe);
                vivadoConsidered++;
            }
        }

        Map<String, List<SandboxProbeSpec>> candidatesByKind = new TreeMap<>();
        if (candidateDiffs != null) {
            for (CandidateDiffContribution contribution : candidateDiffs) {
                if (contribution == null || contribution.diff() == null) {
                    continue;
                }
                for (SandboxProbeSpec probe : probesFromDiff(
                    contribution.candidateId(),
                    contribution.diff()
                )) {
                    if (probe == null || probe.kind().equals(SandboxProbeSpec.VIVADO_CRITICAL_PATH)) {
                        continue;
                    }
                    candidatesByKind
                        .computeIfAbsent(probe.kind(), ignored -> new ArrayList<>())
                        .add(probe);
                }
            }
        }

        Map<String, Integer> contributedByKind = new LinkedHashMap<>();
        for (Map.Entry<String, List<SandboxProbeSpec>> entry : candidatesByKind.entrySet()) {
            List<SandboxProbeSpec> selectedForKind = roundRobinSelect(
                entry.getValue(),
                effective.maxProbesPerKind()
            );
            contributedByKind.put(entry.getKey(), selectedForKind.size());
            for (SandboxProbeSpec probe : selectedForKind) {
                putOrMerge(selected, probe);
            }
        }

        List<SandboxProbeSpec> probes = List.copyOf(selected.values());
        return new Result(
            probes,
            digest(probes),
            vivadoConsidered,
            contributedByKind
        );
    }

    private static List<SandboxProbeSpec> probesFromDiff(
        String candidateId,
        SandboxPhysicalDiff diff
    ) {
        List<SandboxProbeSpec> probes = new ArrayList<>();
        for (String netName : diff.changedNetSourceNames()) {
            probes.add(SandboxProbeSpec.changedNetBranch(netName, candidateId));
        }
        for (String netName : diff.changedNetSinkNames()) {
            probes.add(SandboxProbeSpec.changedNetBranch(netName, candidateId));
            probes.add(SandboxProbeSpec.retainedSourceDownstream(netName, candidateId));
            probes.add(SandboxProbeSpec.destinationExistingBurden(netName, candidateId));
        }
        for (String netName : diff.changedNetPipNames()) {
            probes.add(SandboxProbeSpec.changedNetBranch(netName, candidateId));
        }
        for (String netName : diff.routeOnlyNetNames()) {
            probes.add(SandboxProbeSpec.rerouteOnlyBranch(netName, candidateId));
        }
        for (String netName : diff.createdNetNames()) {
            probes.add(SandboxProbeSpec.createdDriverPath(netName, candidateId));
        }
        for (String netName : diff.changedBoundaryControlNetNames()) {
            probes.add(SandboxProbeSpec.boundaryBurden(netName, candidateId));
        }
        for (PinConnectivityChange change : diff.movedSinkPins()) {
            probes.add(SandboxProbeSpec.movedSinkDownstream(change, candidateId));
        }
        for (String cellName : diff.movedCellNames()) {
            probes.add(SandboxProbeSpec.siteMoveInputOutput(cellName, candidateId));
        }
        return probes;
    }

    private static List<SandboxProbeSpec> roundRobinSelect(
        List<SandboxProbeSpec> candidates,
        int cap
    ) {
        LinkedHashMap<String, SandboxProbeSpec> unique = new LinkedHashMap<>();
        if (candidates != null) {
            for (SandboxProbeSpec probe : candidates) {
                putOrMerge(unique, probe);
            }
        }
        if (cap <= 0 || unique.size() <= cap) {
            return List.copyOf(unique.values());
        }

        Map<String, Queue<SandboxProbeSpec>> byGroup = new TreeMap<>();
        for (SandboxProbeSpec probe : unique.values()) {
            byGroup
                .computeIfAbsent(probe.roundRobinGroupKey(), ignored -> new ArrayDeque<>())
                .add(probe);
        }
        List<SandboxProbeSpec> selected = new ArrayList<>();
        while (selected.size() < cap && !byGroup.isEmpty()) {
            List<String> emptyGroups = new ArrayList<>();
            for (Map.Entry<String, Queue<SandboxProbeSpec>> entry : byGroup.entrySet()) {
                SandboxProbeSpec probe = entry.getValue().poll();
                if (probe != null) {
                    selected.add(probe);
                    if (selected.size() >= cap) {
                        break;
                    }
                }
                if (entry.getValue().isEmpty()) {
                    emptyGroups.add(entry.getKey());
                }
            }
            for (String group : emptyGroups) {
                byGroup.remove(group);
            }
        }
        return List.copyOf(selected);
    }

    private static void putOrMerge(
        LinkedHashMap<String, SandboxProbeSpec> target,
        SandboxProbeSpec probe
    ) {
        if (target == null || probe == null || probe.stableKey().isEmpty()) {
            return;
        }
        SandboxProbeSpec existing = target.get(probe.stableKey());
        if (existing == null) {
            target.put(probe.stableKey(), probe);
            return;
        }
        Set<String> merged = new LinkedHashSet<>(existing.contributorCandidateIds());
        merged.addAll(probe.contributorCandidateIds());
        target.put(probe.stableKey(), existing.mergeContributorIds(merged));
    }

    private static String digest(List<SandboxProbeSpec> probes) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            if (probes != null) {
                for (SandboxProbeSpec probe : probes) {
                    md.update(probe.stableKey().getBytes(StandardCharsets.UTF_8));
                    md.update((byte) '\n');
                }
            }
            byte[] raw = md.digest();
            StringBuilder hex = new StringBuilder();
            for (byte value : raw) {
                hex.append(String.format("%02x", value));
            }
            return "sha256:" + hex;
        } catch (NoSuchAlgorithmException exc) {
            throw new IllegalStateException("SHA-256 unavailable", exc);
        }
    }

    public record Config(
        int maxVivadoCriticalPaths,
        int maxProbesPerKind
    ) {
        public static Config defaultConfig() {
            return new Config(64, 256);
        }
    }

    public record CandidateDiffContribution(
        String candidateId,
        SandboxPhysicalDiff diff
    ) {
        public CandidateDiffContribution {
            candidateId = candidateId == null ? "" : candidateId;
        }
    }

    public record Result(
        List<SandboxProbeSpec> probes,
        String probeUnionDigest,
        int vivadoCriticalPathCount,
        Map<String, Integer> contributedProbeCountByKind
    ) {
        public Result {
            probes = probes == null ? List.of() : List.copyOf(probes);
            probeUnionDigest = probeUnionDigest == null ? "" : probeUnionDigest;
            contributedProbeCountByKind = immutableCountMap(contributedProbeCountByKind);
        }

        public Map<String, Object> toMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("probe_union_size", probes.size());
            values.put("probe_union_digest", probeUnionDigest);
            values.put("vivado_critical_path_count", vivadoCriticalPathCount);
            values.put("contributed_probe_count_by_kind", contributedProbeCountByKind);
            List<Map<String, Object>> sample = new ArrayList<>();
            for (SandboxProbeSpec probe : probes) {
                if (sample.size() >= 16) {
                    break;
                }
                sample.add(probe.toMap());
            }
            values.put("probe_sample", sample);
            return values;
        }
    }

    private static Map<String, Integer> immutableCountMap(Map<String, Integer> values) {
        Map<String, Integer> sorted = new TreeMap<>();
        if (values != null) {
            for (Map.Entry<String, Integer> entry : values.entrySet()) {
                if (entry.getKey() != null && !entry.getKey().isEmpty()) {
                    sorted.put(entry.getKey(), entry.getValue() == null ? 0 : Math.max(0, entry.getValue()));
                }
            }
        }
        return Collections.unmodifiableMap(new LinkedHashMap<>(sorted));
    }
}
