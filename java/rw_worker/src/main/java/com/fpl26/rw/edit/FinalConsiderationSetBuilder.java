package com.fpl26.rw.edit;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

public final class FinalConsiderationSetBuilder {
    public static final int DEFAULT_GLOBAL_CONSIDERATION_CAP = 11;
    public static final double DEFAULT_CLOSE_RELIEF_RATIO = 0.90;
    public static final double DEFAULT_ED_SAFER_DESTINATION_RELIEF_RATIO = 0.75;
    public static final String SELECTION_POLICY =
        "leader_then_family_diverse_structural_fill_v1";

    @FunctionalInterface
    public interface SandboxEntryResolver {
        SandboxCandidateEntry resolve(ClusteredCandidate candidate, int structuralRank);
    }

    private final int globalConsiderationCap;
    private final double closeReliefRatio;
    private final double equivalentDriverSaferDestinationReliefRatio;

    public FinalConsiderationSetBuilder(
        int globalConsiderationCap,
        double closeReliefRatio,
        double equivalentDriverSaferDestinationReliefRatio
    ) {
        this.globalConsiderationCap = Math.max(1, globalConsiderationCap);
        this.closeReliefRatio = normalizeRatio(closeReliefRatio, DEFAULT_CLOSE_RELIEF_RATIO);
        this.equivalentDriverSaferDestinationReliefRatio = normalizeRatio(
            equivalentDriverSaferDestinationReliefRatio,
            DEFAULT_ED_SAFER_DESTINATION_RELIEF_RATIO
        );
    }

    public static FinalConsiderationSetBuilder defaultBuilder() {
        return new FinalConsiderationSetBuilder(
            DEFAULT_GLOBAL_CONSIDERATION_CAP,
            DEFAULT_CLOSE_RELIEF_RATIO,
            DEFAULT_ED_SAFER_DESTINATION_RELIEF_RATIO
        );
    }

    public static FinalConsiderationSetBuilder fromCandidates(
        Collection<? extends ClusteredCandidate> candidates
    ) {
        if (candidates == null) {
            return defaultBuilder();
        }
        for (ClusteredCandidate candidate : candidates) {
            if (candidate == null || candidate.evidence() == null) {
                continue;
            }
            Map<String, Object> evidence = candidate.evidence();
            return new FinalConsiderationSetBuilder(
                intValue(
                    evidence.get("clustered_sandbox_global_candidate_cap"),
                    DEFAULT_GLOBAL_CONSIDERATION_CAP
                ),
                doubleValue(
                    evidence.get("clustered_sandbox_close_relief_ratio"),
                    DEFAULT_CLOSE_RELIEF_RATIO
                ),
                doubleValue(
                    evidence.get("clustered_sandbox_safer_destination_relief_ratio"),
                    DEFAULT_ED_SAFER_DESTINATION_RELIEF_RATIO
                )
            );
        }
        return defaultBuilder();
    }

    public Result build(Collection<ClusteredCandidate> candidates) {
        List<ClusteredCandidate> globallyRanked = StructuralRanker.rankGlobally(candidates);
        if (globallyRanked.isEmpty()) {
            return new Result(
                Collections.emptyList(),
                Collections.emptyMap(),
                Collections.emptyList(),
                Collections.emptyList(),
                "",
                0,
                globalConsiderationCap,
                0,
                0,
                closeReliefRatio,
                equivalentDriverSaferDestinationReliefRatio
            );
        }

        Map<String, ClusteredCandidate> selected = new LinkedHashMap<>();
        Map<String, String> reasons = new LinkedHashMap<>();
        ClusteredCandidate structuralLeader = globallyRanked.get(0);
        add(selected, reasons, structuralLeader, "global_structural_leader");
        List<ClusteredCandidate> priorityCandidates = new ArrayList<>();
        Map<String, String> priorityReasons = new LinkedHashMap<>();

        for (ReplicationTactic tactic : ReplicationTactic.values()) {
            List<ClusteredCandidate> tacticRanked = StructuralRanker.rankForTactic(
                globallyRanked,
                tactic
            );
            if (tacticRanked.isEmpty()) {
                continue;
            }
            ClusteredCandidate tacticLeader = tacticRanked.get(0);
            add(selected, reasons, tacticLeader, "tactic_structural_leader");
            for (ClusteredCandidate candidate : tacticRanked) {
                if (candidate == tacticLeader) {
                    continue;
                }
                if (closeToTacticLeader(candidate, tacticLeader)) {
                    addPriority(priorityCandidates, priorityReasons, candidate, "close_to_tactic_leader");
                } else if (lowerRiskNondominatedAlternative(candidate, tacticLeader)) {
                    addPriority(
                        priorityCandidates,
                        priorityReasons,
                        candidate,
                        "nondominated_lower_risk_alternative"
                    );
                }
            }
        }

        fillByFamilyDiversity(
            selected,
            reasons,
            priorityCandidates,
            priorityReasons,
            globalConsiderationCap,
            1,
            "priority_family_diverse_candidate"
        );
        fillByFamilyDiversity(
            selected,
            reasons,
            globallyRanked,
            Map.of(),
            globalConsiderationCap,
            1,
            "family_diverse_structural_fill"
        );
        fillByFamilyDiversity(
            selected,
            reasons,
            globallyRanked,
            Map.of(),
            globalConsiderationCap,
            2,
            "second_candidate_for_existing_family"
        );
        fillRawStructural(
            selected,
            reasons,
            globallyRanked,
            globalConsiderationCap,
            "raw_structural_fill"
        );
        List<ClusteredCandidate> considerationSet = StructuralRanker.rankGlobally(selected.values());
        int activeTacticCount = activeTacticCount(considerationSet);
        int prunedCount = Math.max(0, globallyRanked.size() - considerationSet.size());
        return new Result(
            considerationSet,
            reasons,
            Collections.emptyList(),
            Collections.emptyList(),
            structuralLeader.candidateId(),
            globallyRanked.size(),
            globalConsiderationCap,
            prunedCount,
            activeTacticCount,
            closeReliefRatio,
            equivalentDriverSaferDestinationReliefRatio
        );
    }

    public Result buildSandboxPool(
        Collection<SandboxCandidateEntry> candidateEntries,
        int rankedCandidateCount,
        String structuralLeaderCandidateId
    ) {
        List<SandboxCandidateEntry> rankedEntries = sandboxEntriesByRank(candidateEntries);
        if (rankedEntries.isEmpty()) {
            return new Result(
                Collections.emptyList(),
                Collections.emptyMap(),
                Collections.emptyList(),
                Collections.emptyList(),
                structuralLeaderCandidateId,
                Math.max(0, rankedCandidateCount),
                globalConsiderationCap,
                Math.max(0, rankedCandidateCount),
                0,
                closeReliefRatio,
                equivalentDriverSaferDestinationReliefRatio
            );
        }

        DedupedSandboxEntries deduped = dedupeSandboxEntries(rankedEntries);
        List<SandboxCandidateEntry> uniqueRanked = deduped.entries();
        Map<String, SandboxCandidateEntry> selected = new LinkedHashMap<>();
        Map<String, String> reasons = new LinkedHashMap<>();
        List<Map<String, Object>> omittedTacticLeaders = new ArrayList<>();

        addEntryWithCap(
            selected,
            reasons,
            uniqueRanked.get(0),
            "global_structural_leader",
            omittedTacticLeaders,
            false
        );

        List<SandboxCandidateEntry> tacticLeaders = tacticLeadersByGlobalRank(uniqueRanked);
        for (SandboxCandidateEntry tacticLeader : tacticLeaders) {
            addEntryWithCap(
                selected,
                reasons,
                tacticLeader,
                "tactic_structural_leader",
                omittedTacticLeaders,
                true
            );
        }

        List<SandboxCandidateEntry> priorityEntries = new ArrayList<>();
        Map<String, String> priorityReasons = new LinkedHashMap<>();
        for (ReplicationTactic tactic : ReplicationTactic.values()) {
            List<SandboxCandidateEntry> tacticRanked = sandboxEntriesForTactic(uniqueRanked, tactic);
            if (tacticRanked.isEmpty()) {
                continue;
            }
            ClusteredCandidate tacticLeader = tacticRanked.get(0).candidate();
            for (SandboxCandidateEntry entry : tacticRanked) {
                ClusteredCandidate candidate = entry.candidate();
                if (candidate == tacticLeader) {
                    continue;
                }
                String key = candidateKey(candidate);
                if (closeToTacticLeader(candidate, tacticLeader)) {
                    addSandboxPriority(
                        priorityEntries,
                        priorityReasons,
                        entry,
                        "close_to_tactic_leader"
                    );
                } else if (lowerRiskNondominatedAlternative(candidate, tacticLeader)) {
                    addSandboxPriority(
                        priorityEntries,
                        priorityReasons,
                        entry,
                        "nondominated_lower_risk_alternative"
                    );
                } else {
                    priorityReasons.putIfAbsent(key, "");
                }
            }
        }

        fillSandboxByFamilyDiversity(
            selected,
            reasons,
            priorityEntries,
            priorityReasons,
            1,
            "priority_family_diverse_candidate"
        );
        fillSandboxByFamilyDiversity(
            selected,
            reasons,
            uniqueRanked,
            Map.of(),
            1,
            "family_diverse_structural_fill"
        );
        fillSandboxByFamilyDiversity(
            selected,
            reasons,
            uniqueRanked,
            Map.of(),
            2,
            "second_candidate_for_existing_family"
        );
        fillSandboxRawStructural(
            selected,
            reasons,
            uniqueRanked,
            "raw_structural_fill"
        );

        List<ClusteredCandidate> candidates = new ArrayList<>();
        for (SandboxCandidateEntry entry : selected.values()) {
            candidates.add(entry.candidate());
        }
        List<ClusteredCandidate> considerationSet = StructuralRanker.rankGlobally(candidates);
        int activeTacticCount = activeTacticCount(considerationSet);
        int rankedCount = Math.max(Math.max(0, rankedCandidateCount), rankedEntries.size());
        int prunedCount = Math.max(0, rankedCount - considerationSet.size());
        return new Result(
            considerationSet,
            reasons,
            deduped.dedupedCandidateRows(),
            omittedTacticLeaders,
            structuralLeaderCandidateId,
            rankedCount,
            globalConsiderationCap,
            prunedCount,
            activeTacticCount,
            closeReliefRatio,
            equivalentDriverSaferDestinationReliefRatio
        );
    }

    public Result buildSandboxPoolLazily(
        Collection<ClusteredCandidate> candidates,
        int rankedCandidateCount,
        String structuralLeaderCandidateId,
        SandboxEntryResolver entryResolver
    ) {
        List<ClusteredCandidate> globallyRanked = StructuralRanker.rankGlobally(candidates);
        if (globallyRanked.isEmpty() || entryResolver == null) {
            return new Result(
                Collections.emptyList(),
                Collections.emptyMap(),
                Collections.emptyList(),
                Collections.emptyList(),
                structuralLeaderCandidateId,
                Math.max(0, rankedCandidateCount),
                globalConsiderationCap,
                Math.max(0, rankedCandidateCount),
                0,
                closeReliefRatio,
                equivalentDriverSaferDestinationReliefRatio
            );
        }

        Map<String, Integer> rankByCandidateKey = structuralRankByCandidateKey(globallyRanked);
        LazySandboxEntries lazyEntries = new LazySandboxEntries(entryResolver);
        Map<String, SandboxCandidateEntry> selected = new LinkedHashMap<>();
        Map<String, String> reasons = new LinkedHashMap<>();
        List<Map<String, Object>> omittedTacticLeaders = new ArrayList<>();

        addLazyEntryWithCap(
            selected,
            reasons,
            lazyEntries,
            rankByCandidateKey,
            globallyRanked.get(0),
            "global_structural_leader",
            omittedTacticLeaders,
            false
        );

        List<ClusteredCandidate> tacticLeaders = tacticLeadersByGlobalRankFromCandidates(
            globallyRanked
        );
        for (ClusteredCandidate tacticLeader : tacticLeaders) {
            addLazyEntryWithCap(
                selected,
                reasons,
                lazyEntries,
                rankByCandidateKey,
                tacticLeader,
                "tactic_structural_leader",
                omittedTacticLeaders,
                true
            );
        }

        List<ClusteredCandidate> priorityCandidates = new ArrayList<>();
        Map<String, String> priorityReasons = new LinkedHashMap<>();
        for (ReplicationTactic tactic : ReplicationTactic.values()) {
            List<ClusteredCandidate> tacticRanked = candidatesForTactic(globallyRanked, tactic);
            if (tacticRanked.isEmpty()) {
                continue;
            }
            ClusteredCandidate tacticLeader = tacticRanked.get(0);
            for (ClusteredCandidate candidate : tacticRanked) {
                if (candidate == tacticLeader) {
                    continue;
                }
                String key = candidateKey(candidate);
                if (closeToTacticLeader(candidate, tacticLeader)) {
                    addPriority(priorityCandidates, priorityReasons, candidate, "close_to_tactic_leader");
                } else if (lowerRiskNondominatedAlternative(candidate, tacticLeader)) {
                    addPriority(
                        priorityCandidates,
                        priorityReasons,
                        candidate,
                        "nondominated_lower_risk_alternative"
                    );
                } else {
                    priorityReasons.putIfAbsent(key, "");
                }
            }
        }

        fillLazyByFamilyDiversity(
            selected,
            reasons,
            lazyEntries,
            rankByCandidateKey,
            priorityCandidates,
            priorityReasons,
            1,
            "priority_family_diverse_candidate"
        );
        fillLazyByFamilyDiversity(
            selected,
            reasons,
            lazyEntries,
            rankByCandidateKey,
            globallyRanked,
            Map.of(),
            1,
            "family_diverse_structural_fill"
        );
        fillLazyByFamilyDiversity(
            selected,
            reasons,
            lazyEntries,
            rankByCandidateKey,
            globallyRanked,
            Map.of(),
            2,
            "second_candidate_for_existing_family"
        );
        fillLazyRawStructural(
            selected,
            reasons,
            lazyEntries,
            rankByCandidateKey,
            globallyRanked,
            "raw_structural_fill"
        );

        List<ClusteredCandidate> sandboxCandidates = new ArrayList<>();
        for (SandboxCandidateEntry entry : selected.values()) {
            sandboxCandidates.add(entry.candidate());
        }
        List<ClusteredCandidate> considerationSet = StructuralRanker.rankGlobally(sandboxCandidates);
        int activeTacticCount = activeTacticCount(considerationSet);
        int rankedCount = Math.max(Math.max(0, rankedCandidateCount), globallyRanked.size());
        int prunedCount = Math.max(0, rankedCount - considerationSet.size());
        return new Result(
            considerationSet,
            reasons,
            lazyEntries.dedupedCandidateRows(),
            omittedTacticLeaders,
            structuralLeaderCandidateId,
            rankedCount,
            globalConsiderationCap,
            prunedCount,
            activeTacticCount,
            closeReliefRatio,
            equivalentDriverSaferDestinationReliefRatio
        );
    }

    private static int activeTacticCount(Collection<ClusteredCandidate> candidates) {
        return activeTactics(candidates).size();
    }

    private static Map<String, Integer> structuralRankByCandidateKey(
        List<ClusteredCandidate> rankedCandidates
    ) {
        Map<String, Integer> ranks = new LinkedHashMap<>();
        if (rankedCandidates == null) {
            return ranks;
        }
        int rank = 0;
        for (ClusteredCandidate candidate : rankedCandidates) {
            if (candidate == null) {
                continue;
            }
            rank++;
            ranks.putIfAbsent(candidateKey(candidate), rank);
        }
        return ranks;
    }

    private record DedupedSandboxEntries(
        List<SandboxCandidateEntry> entries,
        List<Map<String, Object>> dedupedCandidateRows
    ) {
        private DedupedSandboxEntries {
            entries = entries == null ? List.of() : List.copyOf(entries);
            dedupedCandidateRows = dedupedCandidateRows == null
                ? List.of()
                : List.copyOf(dedupedCandidateRows);
        }
    }

    private static final class LazySandboxEntries {
        private final SandboxEntryResolver resolver;
        private final Set<String> attemptedCandidateKeys = new LinkedHashSet<>();
        private final Map<String, SandboxCandidateEntry> entriesByCandidateKey =
            new LinkedHashMap<>();
        private final Map<String, SandboxCandidateEntry> entriesByOperation =
            new LinkedHashMap<>();
        private final List<Map<String, Object>> dedupedCandidateRows = new ArrayList<>();

        private LazySandboxEntries(SandboxEntryResolver resolver) {
            this.resolver = resolver;
        }

        private SandboxCandidateEntry resolveUnique(
            ClusteredCandidate candidate,
            int structuralRank
        ) {
            if (candidate == null || resolver == null) {
                return null;
            }
            String candidateKey = candidateKey(candidate);
            SandboxCandidateEntry existing = entriesByCandidateKey.get(candidateKey);
            if (existing != null) {
                return existing;
            }
            if (!attemptedCandidateKeys.add(candidateKey)) {
                return null;
            }
            SandboxCandidateEntry entry = resolver.resolve(
                candidate,
                Math.max(1, structuralRank)
            );
            if (entry == null) {
                return null;
            }
            String operationKey = entry.operationKey().isEmpty()
                ? candidateKey(entry.candidate())
                : entry.operationKey();
            SandboxCandidateEntry kept = entriesByOperation.get(operationKey);
            if (kept != null) {
                Map<String, Object> row = new LinkedHashMap<>();
                row.put("dropped_candidate_id", Result.loggedIdentifier(entry.candidate().candidateId()));
                row.put("kept_candidate_id", Result.loggedIdentifier(kept.candidate().candidateId()));
                row.put("operation_key_digest", "sha256:" + Result.sha256Hex(operationKey));
                row.put("reason", "duplicate_sandbox_operation");
                dedupedCandidateRows.add(row);
                return null;
            }
            entriesByOperation.put(operationKey, entry);
            entriesByCandidateKey.put(candidateKey(entry.candidate()), entry);
            return entry;
        }

        private List<Map<String, Object>> dedupedCandidateRows() {
            return List.copyOf(dedupedCandidateRows);
        }
    }

    private List<SandboxCandidateEntry> sandboxEntriesByRank(
        Collection<SandboxCandidateEntry> entries
    ) {
        List<SandboxCandidateEntry> ranked = new ArrayList<>();
        if (entries != null) {
            for (SandboxCandidateEntry entry : entries) {
                if (entry != null && entry.candidate() != null && entry.candidate().rankable()) {
                    ranked.add(entry);
                }
            }
        }
        ranked.sort((left, right) -> {
            int rankCompare = Integer.compare(left.structuralRank(), right.structuralRank());
            if (rankCompare != 0) {
                return rankCompare;
            }
            return candidateKey(left.candidate()).compareTo(candidateKey(right.candidate()));
        });
        return ranked;
    }

    private static DedupedSandboxEntries dedupeSandboxEntries(
        List<SandboxCandidateEntry> rankedEntries
    ) {
        Map<String, SandboxCandidateEntry> entriesByOperation = new LinkedHashMap<>();
        List<Map<String, Object>> dedupedRows = new ArrayList<>();
        for (SandboxCandidateEntry entry : rankedEntries) {
            String operationKey = entry.operationKey().isEmpty()
                ? candidateKey(entry.candidate())
                : entry.operationKey();
            SandboxCandidateEntry kept = entriesByOperation.get(operationKey);
            if (kept == null) {
                entriesByOperation.put(operationKey, entry);
                continue;
            }
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("dropped_candidate_id", Result.loggedIdentifier(entry.candidate().candidateId()));
            row.put("kept_candidate_id", Result.loggedIdentifier(kept.candidate().candidateId()));
            row.put("operation_key_digest", "sha256:" + Result.sha256Hex(operationKey));
            row.put("reason", "duplicate_sandbox_operation");
            dedupedRows.add(row);
        }
        return new DedupedSandboxEntries(
            new ArrayList<>(entriesByOperation.values()),
            dedupedRows
        );
    }

    private static List<SandboxCandidateEntry> tacticLeadersByGlobalRank(
        List<SandboxCandidateEntry> rankedEntries
    ) {
        Map<ReplicationTactic, SandboxCandidateEntry> leaders = new LinkedHashMap<>();
        for (SandboxCandidateEntry entry : rankedEntries) {
            leaders.putIfAbsent(entry.candidate().tactic(), entry);
        }
        List<SandboxCandidateEntry> ordered = new ArrayList<>(leaders.values());
        ordered.sort((left, right) -> Integer.compare(left.structuralRank(), right.structuralRank()));
        return ordered;
    }

    private static List<SandboxCandidateEntry> sandboxEntriesForTactic(
        List<SandboxCandidateEntry> rankedEntries,
        ReplicationTactic tactic
    ) {
        List<SandboxCandidateEntry> tacticEntries = new ArrayList<>();
        for (SandboxCandidateEntry entry : rankedEntries) {
            if (entry.candidate().tactic() == tactic) {
                tacticEntries.add(entry);
            }
        }
        tacticEntries.sort((left, right) -> Integer.compare(left.structuralRank(), right.structuralRank()));
        return tacticEntries;
    }

    private static List<ClusteredCandidate> tacticLeadersByGlobalRankFromCandidates(
        List<ClusteredCandidate> rankedCandidates
    ) {
        Map<ReplicationTactic, ClusteredCandidate> leaders = new LinkedHashMap<>();
        if (rankedCandidates != null) {
            for (ClusteredCandidate candidate : rankedCandidates) {
                if (candidate != null) {
                    leaders.putIfAbsent(candidate.tactic(), candidate);
                }
            }
        }
        List<ClusteredCandidate> ordered = new ArrayList<>(leaders.values());
        ordered.sort((left, right) -> candidateKey(left).compareTo(candidateKey(right)));
        Map<String, Integer> ranks = structuralRankByCandidateKey(rankedCandidates);
        ordered.sort((left, right) -> Integer.compare(
            ranks.getOrDefault(candidateKey(left), Integer.MAX_VALUE),
            ranks.getOrDefault(candidateKey(right), Integer.MAX_VALUE)
        ));
        return ordered;
    }

    private static List<ClusteredCandidate> candidatesForTactic(
        List<ClusteredCandidate> rankedCandidates,
        ReplicationTactic tactic
    ) {
        List<ClusteredCandidate> tacticCandidates = new ArrayList<>();
        if (rankedCandidates != null) {
            for (ClusteredCandidate candidate : rankedCandidates) {
                if (candidate != null && candidate.tactic() == tactic) {
                    tacticCandidates.add(candidate);
                }
            }
        }
        return tacticCandidates;
    }

    private void addLazyEntryWithCap(
        Map<String, SandboxCandidateEntry> selected,
        Map<String, String> reasons,
        LazySandboxEntries lazyEntries,
        Map<String, Integer> rankByCandidateKey,
        ClusteredCandidate candidate,
        String reason,
        List<Map<String, Object>> omittedTacticLeaders,
        boolean logOmittedTacticLeader
    ) {
        if (candidate == null || selected.containsKey(candidateKey(candidate))) {
            return;
        }
        if (selected.size() >= globalConsiderationCap) {
            if (logOmittedTacticLeader) {
                Map<String, Object> omitted = new LinkedHashMap<>();
                omitted.put("candidate_id", Result.loggedIdentifier(candidate.candidateId()));
                omitted.put("tactic", candidate.tactic().name());
                omitted.put("reason", "sandbox_global_cap_reached");
                omittedTacticLeaders.add(omitted);
            }
            return;
        }
        SandboxCandidateEntry entry = lazyEntries.resolveUnique(
            candidate,
            rankByCandidateKey.getOrDefault(candidateKey(candidate), 0)
        );
        if (entry == null) {
            return;
        }
        String key = candidateKey(entry.candidate());
        selected.put(key, entry);
        reasons.putIfAbsent(key, reason);
    }

    private void addEntryWithCap(
        Map<String, SandboxCandidateEntry> selected,
        Map<String, String> reasons,
        SandboxCandidateEntry entry,
        String reason,
        List<Map<String, Object>> omittedTacticLeaders,
        boolean logOmittedTacticLeader
    ) {
        if (entry == null || selected.containsKey(candidateKey(entry.candidate()))) {
            return;
        }
        if (selected.size() >= globalConsiderationCap) {
            if (logOmittedTacticLeader) {
                Map<String, Object> omitted = new LinkedHashMap<>();
                omitted.put("candidate_id", Result.loggedIdentifier(entry.candidate().candidateId()));
                omitted.put("tactic", entry.candidate().tactic().name());
                omitted.put("reason", "sandbox_global_cap_reached");
                omittedTacticLeaders.add(omitted);
            }
            return;
        }
        String key = candidateKey(entry.candidate());
        selected.put(key, entry);
        reasons.putIfAbsent(key, reason);
    }

    private void fillLazyByFamilyDiversity(
        Map<String, SandboxCandidateEntry> selected,
        Map<String, String> reasons,
        LazySandboxEntries lazyEntries,
        Map<String, Integer> rankByCandidateKey,
        List<ClusteredCandidate> ranked,
        Map<String, String> candidateReasons,
        int maxPerFamily,
        String defaultReason
    ) {
        if (selected.size() >= globalConsiderationCap || ranked == null || ranked.isEmpty()) {
            return;
        }
        Map<String, Integer> familyCounts = familyCountsFromEntries(selected.values());
        for (ClusteredCandidate candidate : ranked) {
            if (candidate == null || selected.size() >= globalConsiderationCap) {
                break;
            }
            String candidateKey = candidateKey(candidate);
            if (selected.containsKey(candidateKey)) {
                continue;
            }
            String familyKey = sandboxFamilyKey(candidate);
            int count = familyCounts.getOrDefault(familyKey, 0);
            if (count >= Math.max(1, maxPerFamily)) {
                continue;
            }
            SandboxCandidateEntry entry = lazyEntries.resolveUnique(
                candidate,
                rankByCandidateKey.getOrDefault(candidateKey, 0)
            );
            if (entry == null) {
                continue;
            }
            selected.put(candidateKey, entry);
            reasons.putIfAbsent(
                candidateKey,
                candidateReasons.getOrDefault(candidateKey, defaultReason)
            );
            familyCounts.put(familyKey, count + 1);
        }
    }

    private void fillLazyRawStructural(
        Map<String, SandboxCandidateEntry> selected,
        Map<String, String> reasons,
        LazySandboxEntries lazyEntries,
        Map<String, Integer> rankByCandidateKey,
        List<ClusteredCandidate> ranked,
        String reason
    ) {
        if (selected.size() >= globalConsiderationCap || ranked == null || ranked.isEmpty()) {
            return;
        }
        for (ClusteredCandidate candidate : ranked) {
            if (candidate == null || selected.size() >= globalConsiderationCap) {
                break;
            }
            String key = candidateKey(candidate);
            if (selected.containsKey(key)) {
                continue;
            }
            SandboxCandidateEntry entry = lazyEntries.resolveUnique(
                candidate,
                rankByCandidateKey.getOrDefault(key, 0)
            );
            if (entry == null) {
                continue;
            }
            selected.put(key, entry);
            reasons.putIfAbsent(key, reason);
        }
    }

    private static void addSandboxPriority(
        List<SandboxCandidateEntry> entries,
        Map<String, String> reasons,
        SandboxCandidateEntry entry,
        String reason
    ) {
        if (entry == null) {
            return;
        }
        String key = candidateKey(entry.candidate());
        if (!reasons.containsKey(key)) {
            entries.add(entry);
            reasons.put(key, reason);
        }
    }

    private void fillSandboxByFamilyDiversity(
        Map<String, SandboxCandidateEntry> selected,
        Map<String, String> reasons,
        List<SandboxCandidateEntry> ranked,
        Map<String, String> candidateReasons,
        int maxPerFamily,
        String defaultReason
    ) {
        if (selected.size() >= globalConsiderationCap || ranked == null || ranked.isEmpty()) {
            return;
        }
        Map<String, Integer> familyCounts = familyCountsFromEntries(selected.values());
        for (SandboxCandidateEntry entry : ranked) {
            if (entry == null || selected.size() >= globalConsiderationCap) {
                break;
            }
            String candidateKey = candidateKey(entry.candidate());
            if (selected.containsKey(candidateKey)) {
                continue;
            }
            String familyKey = sandboxFamilyKey(entry.candidate());
            int count = familyCounts.getOrDefault(familyKey, 0);
            if (count >= Math.max(1, maxPerFamily)) {
                continue;
            }
            selected.put(candidateKey, entry);
            reasons.putIfAbsent(
                candidateKey,
                candidateReasons.getOrDefault(candidateKey, defaultReason)
            );
            familyCounts.put(familyKey, count + 1);
        }
    }

    private void fillSandboxRawStructural(
        Map<String, SandboxCandidateEntry> selected,
        Map<String, String> reasons,
        List<SandboxCandidateEntry> ranked,
        String reason
    ) {
        if (selected.size() >= globalConsiderationCap || ranked == null || ranked.isEmpty()) {
            return;
        }
        for (SandboxCandidateEntry entry : ranked) {
            if (entry == null || selected.size() >= globalConsiderationCap) {
                break;
            }
            String key = candidateKey(entry.candidate());
            if (selected.containsKey(key)) {
                continue;
            }
            selected.put(key, entry);
            reasons.putIfAbsent(key, reason);
        }
    }

    private static Map<String, Integer> familyCountsFromEntries(
        Collection<SandboxCandidateEntry> entries
    ) {
        Map<String, Integer> counts = new LinkedHashMap<>();
        if (entries == null) {
            return counts;
        }
        for (SandboxCandidateEntry entry : entries) {
            if (entry == null) {
                continue;
            }
            String familyKey = sandboxFamilyKey(entry.candidate());
            counts.put(familyKey, counts.getOrDefault(familyKey, 0) + 1);
        }
        return counts;
    }

    private static List<ReplicationTactic> activeTactics(
        Collection<ClusteredCandidate> candidates
    ) {
        Set<ReplicationTactic> tactics = new LinkedHashSet<>();
        if (candidates != null) {
            for (ClusteredCandidate candidate : candidates) {
                if (candidate != null) {
                    tactics.add(candidate.tactic());
                }
            }
        }
        List<ReplicationTactic> ordered = new ArrayList<>();
        for (ReplicationTactic tactic : ReplicationTactic.values()) {
            if (tactics.contains(tactic)) {
                ordered.add(tactic);
            }
        }
        return ordered;
    }

    private boolean closeToTacticLeader(
        ClusteredCandidate candidate,
        ClusteredCandidate tacticLeader
    ) {
        if (candidate.tactic() == ReplicationTactic.EQUIVALENT_DRIVER_REWIRE) {
            return atLeastRatio(
                candidate.impact().sourceFanoutDrop(),
                tacticLeader.impact().sourceFanoutDrop(),
                closeReliefRatio
            ) || atLeastRatio(
                candidate.impact().sourceSpanDrop(),
                tacticLeader.impact().sourceSpanDrop(),
                closeReliefRatio
            );
        }
        return atLeastRatio(
            candidate.impact().sourceFanoutDrop(),
            tacticLeader.impact().sourceFanoutDrop(),
            closeReliefRatio
        ) || atLeastRatio(
            candidate.impact().sourceSpanDrop(),
            tacticLeader.impact().sourceSpanDrop(),
            closeReliefRatio
        );
    }

    private boolean lowerRiskNondominatedAlternative(
        ClusteredCandidate candidate,
        ClusteredCandidate tacticLeader
    ) {
        if (candidate.tactic() != ReplicationTactic.EQUIVALENT_DRIVER_REWIRE) {
            return false;
        }
        boolean closeEnoughRelief = atLeastRatio(
            candidate.impact().sourceFanoutDrop(),
            tacticLeader.impact().sourceFanoutDrop(),
            equivalentDriverSaferDestinationReliefRatio
        ) || atLeastRatio(
            candidate.impact().sourceSpanDrop(),
            tacticLeader.impact().sourceSpanDrop(),
            equivalentDriverSaferDestinationReliefRatio
        );
        return closeEnoughRelief
            && StructuralRanker.compareDestinationBurden(candidate, tacticLeader) < 0;
    }

    private static void add(
        Map<String, ClusteredCandidate> selected,
        Map<String, String> reasons,
        ClusteredCandidate candidate,
        String reason
    ) {
        if (candidate == null) {
            return;
        }
        String key = candidateKey(candidate);
        selected.putIfAbsent(key, candidate);
        reasons.putIfAbsent(key, reason);
    }

    private static void addPriority(
        List<ClusteredCandidate> candidates,
        Map<String, String> reasons,
        ClusteredCandidate candidate,
        String reason
    ) {
        if (candidate == null) {
            return;
        }
        String key = candidateKey(candidate);
        if (!reasons.containsKey(key)) {
            candidates.add(candidate);
            reasons.put(key, reason);
        }
    }

    private static void fillByFamilyDiversity(
        Map<String, ClusteredCandidate> selected,
        Map<String, String> reasons,
        List<ClusteredCandidate> ranked,
        Map<String, String> candidateReasons,
        int cap,
        int maxPerFamily,
        String defaultReason
    ) {
        if (selected.size() >= cap || ranked == null || ranked.isEmpty()) {
            return;
        }
        Map<String, Integer> familyCounts = familyCounts(selected.values());
        for (ClusteredCandidate candidate : ranked) {
            if (candidate == null || selected.size() >= cap) {
                break;
            }
            String candidateKey = candidateKey(candidate);
            if (selected.containsKey(candidateKey)) {
                continue;
            }
            String familyKey = sandboxFamilyKey(candidate);
            int count = familyCounts.getOrDefault(familyKey, 0);
            if (count >= Math.max(1, maxPerFamily)) {
                continue;
            }
            add(
                selected,
                reasons,
                candidate,
                candidateReasons.getOrDefault(candidateKey, defaultReason)
            );
            familyCounts.put(familyKey, count + 1);
        }
    }

    private static void fillRawStructural(
        Map<String, ClusteredCandidate> selected,
        Map<String, String> reasons,
        List<ClusteredCandidate> ranked,
        int cap,
        String reason
    ) {
        if (selected.size() >= cap || ranked == null || ranked.isEmpty()) {
            return;
        }
        for (ClusteredCandidate candidate : ranked) {
            if (candidate == null || selected.size() >= cap) {
                break;
            }
            add(selected, reasons, candidate, reason);
        }
    }

    private static Map<String, Integer> familyCounts(
        Collection<ClusteredCandidate> candidates
    ) {
        Map<String, Integer> counts = new LinkedHashMap<>();
        if (candidates == null) {
            return counts;
        }
        for (ClusteredCandidate candidate : candidates) {
            String familyKey = sandboxFamilyKey(candidate);
            counts.put(familyKey, counts.getOrDefault(familyKey, 0) + 1);
        }
        return counts;
    }

    private static String sandboxFamilyKey(ClusteredCandidate candidate) {
        if (candidate == null) {
            return "";
        }
        String explicitFamily = candidate.sandboxFamilyKey();
        if (!explicitFamily.isEmpty()) {
            return explicitFamily;
        }
        if (candidate.tactic() == ReplicationTactic.EQUIVALENT_DRIVER_REWIRE) {
            String sourceNet = stringEvidence(candidate, "source_net");
            String destinationNet = stringEvidence(candidate, "selected_net");
            if (destinationNet.isEmpty()) {
                destinationNet = stringEvidence(candidate, "alternative_net");
            }
            if (!sourceNet.isEmpty() || !destinationNet.isEmpty()) {
                return "ed|" + sourceNet + "|" + destinationNet;
            }
        }
        return candidate.tactic().replicationType() + "|" + candidate.deterministicKey();
    }

    private static String stringEvidence(ClusteredCandidate candidate, String key) {
        if (candidate == null || candidate.evidence() == null || key == null) {
            return "";
        }
        Object value = candidate.evidence().get(key);
        return value == null ? "" : String.valueOf(value);
    }

    private static String candidateKey(ClusteredCandidate candidate) {
        if (candidate == null) {
            return "";
        }
        String key = candidate.candidateId();
        if (key == null || key.isEmpty()) {
            return candidate.tactic().replicationType() + ":" + candidate.deterministicKey();
        }
        return key;
    }

    private static boolean atLeastRatio(int value, int leaderValue, double ratio) {
        if (leaderValue <= 0) {
            return value >= leaderValue;
        }
        return value >= (int) Math.ceil(leaderValue * ratio);
    }

    private static double normalizeRatio(double ratio, double fallback) {
        if (Double.isNaN(ratio) || ratio <= 0.0 || ratio > 1.0) {
            return fallback;
        }
        return ratio;
    }

    private static int intValue(Object value, int fallback) {
        if (value instanceof Number number) {
            return number.intValue();
        }
        return fallback;
    }

    private static double doubleValue(Object value, double fallback) {
        if (value instanceof Number number) {
            return number.doubleValue();
        }
        return fallback;
    }

    public static final class Result {
        private static final int MAX_LOGGED_IDENTIFIER_CHARS = 256;

        private final List<ClusteredCandidate> candidates;
        private final Map<String, String> reasonsByCandidateId;
        private final List<Map<String, Object>> dedupedSandboxCandidates;
        private final List<Map<String, Object>> omittedTacticLeaders;
        private final String structuralLeaderCandidateId;
        private final int rankedCandidateCount;
        private final int globalConsiderationCap;
        private final int prunedCount;
        private final int activeTacticCount;
        private final double closeReliefRatio;
        private final double equivalentDriverSaferDestinationReliefRatio;

        private Result(
            List<ClusteredCandidate> candidates,
            Map<String, String> reasonsByCandidateId,
            List<Map<String, Object>> dedupedSandboxCandidates,
            List<Map<String, Object>> omittedTacticLeaders,
            String structuralLeaderCandidateId,
            int rankedCandidateCount,
            int globalConsiderationCap,
            int prunedCount,
            int activeTacticCount,
            double closeReliefRatio,
            double equivalentDriverSaferDestinationReliefRatio
        ) {
            this.candidates = Collections.unmodifiableList(new ArrayList<>(candidates));
            this.reasonsByCandidateId = Collections.unmodifiableMap(
                new LinkedHashMap<>(reasonsByCandidateId)
            );
            this.dedupedSandboxCandidates = immutableRows(dedupedSandboxCandidates);
            this.omittedTacticLeaders = immutableRows(omittedTacticLeaders);
            this.structuralLeaderCandidateId = structuralLeaderCandidateId == null
                ? ""
                : structuralLeaderCandidateId;
            this.rankedCandidateCount = Math.max(0, rankedCandidateCount);
            this.globalConsiderationCap = Math.max(1, globalConsiderationCap);
            this.prunedCount = Math.max(0, prunedCount);
            this.activeTacticCount = Math.max(0, activeTacticCount);
            this.closeReliefRatio = closeReliefRatio;
            this.equivalentDriverSaferDestinationReliefRatio =
                equivalentDriverSaferDestinationReliefRatio;
        }

        public List<ClusteredCandidate> candidates() {
            return candidates;
        }

        public Map<String, String> reasonsByCandidateId() {
            return reasonsByCandidateId;
        }

        public String structuralLeaderCandidateId() {
            return structuralLeaderCandidateId;
        }

        public int rankedCandidateCount() {
            return rankedCandidateCount;
        }

        public int globalConsiderationCap() {
            return globalConsiderationCap;
        }

        public int prunedCount() {
            return prunedCount;
        }

        public Map<String, Object> toMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put(
                "structural_leader_candidate_id",
                loggedIdentifier(structuralLeaderCandidateId)
            );
            values.put("structural_ranked_candidate_count", rankedCandidateCount);
            values.put("final_consideration_candidate_count", candidates.size());
            values.put("final_consideration_selection_policy", SELECTION_POLICY);
            values.put("final_consideration_active_tactic_count", activeTacticCount);
            values.put("final_consideration_global_cap", globalConsiderationCap);
            values.put("final_consideration_pruned_count", prunedCount);
            values.put("final_consideration_close_relief_ratio", closeReliefRatio);
            values.put(
                "final_consideration_equivalent_driver_safer_destination_relief_ratio",
                equivalentDriverSaferDestinationReliefRatio
            );
            values.put("final_consideration_reasons", compactReasons());
            values.put("sandbox_deduped_candidates", dedupedSandboxCandidates);
            values.put("sandbox_omitted_tactic_leaders", omittedTacticLeaders);
            List<Map<String, Object>> summaries = new ArrayList<>();
            for (ClusteredCandidate candidate : candidates) {
                summaries.add(compactCandidateSummary(candidate));
            }
            values.put("final_consideration_set", summaries);
            return values;
        }

        private Map<String, String> compactReasons() {
            Map<String, String> compact = new LinkedHashMap<>();
            for (Map.Entry<String, String> entry : reasonsByCandidateId.entrySet()) {
                compact.put(loggedIdentifier(entry.getKey()), entry.getValue());
            }
            return compact;
        }

        public static Map<String, Object> compactCandidateSummary(
            ClusteredCandidate candidate
        ) {
            Map<String, Object> summary = new LinkedHashMap<>();
            if (candidate == null) {
                return summary;
            }
            summary.put("candidate_id", loggedIdentifier(candidate.candidateId()));
            summary.put("replication_type", candidate.tactic().replicationType());
            summary.put("tactic", candidate.tactic().name());
            summary.put("structural_impact", candidate.impact().toMap());
            summary.put("edit_size", candidate.editSize().toMap());
            summary.put("deterministic_key", loggedIdentifier(candidate.deterministicKey()));
            Object admissionTier = candidate.evidence().get("planner_admission_tier");
            if (admissionTier != null && !String.valueOf(admissionTier).isEmpty()) {
                summary.put("planner_admission_tier", String.valueOf(admissionTier));
            }
            String familyKey = sandboxFamilyKey(candidate);
            if (!familyKey.isEmpty()) {
                summary.put("sandbox_family_key", loggedIdentifier(familyKey));
            }
            return summary;
        }

        private static List<Map<String, Object>> immutableRows(List<Map<String, Object>> rows) {
            if (rows == null || rows.isEmpty()) {
                return List.of();
            }
            List<Map<String, Object>> copy = new ArrayList<>();
            for (Map<String, Object> row : rows) {
                copy.add(Collections.unmodifiableMap(new LinkedHashMap<>(row)));
            }
            return Collections.unmodifiableList(copy);
        }

        private static String loggedIdentifier(String value) {
            if (value == null) {
                return "";
            }
            if (value.length() <= MAX_LOGGED_IDENTIFIER_CHARS) {
                return value;
            }
            return "sha256:" + sha256Hex(value) + ":length=" + value.length();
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
    }
}
