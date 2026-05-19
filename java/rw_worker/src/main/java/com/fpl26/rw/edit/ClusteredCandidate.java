package com.fpl26.rw.edit;

import com.fpl26.rw.context.WorkerTimingContext;
import com.fpl26.rw.sandbox.SandboxEditPlan;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

public final class ClusteredCandidate {
    private final String candidateId;
    private final ReplicationTactic tactic;
    private final FunctionalProof proof;
    private final StructuralImpact impact;
    private final EditSize editSize;
    private final CandidatePlanFactory planFactory;
    private final CandidateSandboxPlanFactory sandboxPlanFactory;
    private final String deterministicKey;
    private final String sandboxFamilyKey;
    private final String sandboxOperationKeyHint;
    private final Map<String, Object> evidence;

    public ClusteredCandidate(
        String candidateId,
        ReplicationTactic tactic,
        FunctionalProof proof,
        StructuralImpact impact,
        EditSize editSize,
        CandidatePlanFactory planFactory,
        String deterministicKey,
        Map<String, Object> evidence
    ) {
        this(
            candidateId,
            tactic,
            proof,
            impact,
            editSize,
            planFactory,
            CandidateSandboxPlanFactory.EMPTY,
            deterministicKey,
            evidence
        );
    }

    public ClusteredCandidate(
        String candidateId,
        ReplicationTactic tactic,
        FunctionalProof proof,
        StructuralImpact impact,
        EditSize editSize,
        CandidatePlanFactory planFactory,
        CandidateSandboxPlanFactory sandboxPlanFactory,
        String deterministicKey,
        Map<String, Object> evidence
    ) {
        this.candidateId = stringOrEmpty(candidateId);
        if (tactic == null) {
            throw new IllegalArgumentException("replication tactic is required");
        }
        if (impact == null) {
            throw new IllegalArgumentException("structural impact is required");
        }
        this.tactic = tactic;
        this.proof = proof == null ? FunctionalProof.unsafe("missing_functional_proof") : proof;
        this.impact = impact;
        this.editSize = editSize == null ? EditSize.none() : editSize;
        this.planFactory = planFactory == null ? CandidatePlanFactory.EMPTY : planFactory;
        this.sandboxPlanFactory = sandboxPlanFactory == null
            ? CandidateSandboxPlanFactory.EMPTY
            : sandboxPlanFactory;
        this.deterministicKey = stringOrEmpty(deterministicKey);
        this.evidence = immutableCopy(evidence);
        this.sandboxFamilyKey = firstNonEmpty(
            stringEvidence(this.evidence, "sandbox_family_key"),
            this.tactic.replicationType() + "|" + this.deterministicKey
        );
        this.sandboxOperationKeyHint = stringEvidence(this.evidence, "sandbox_operation_key");
    }

    public String candidateId() {
        return candidateId;
    }

    public ReplicationTactic tactic() {
        return tactic;
    }

    public FunctionalProof proof() {
        return proof;
    }

    public StructuralImpact impact() {
        return impact;
    }

    public EditSize editSize() {
        return editSize;
    }

    public String deterministicKey() {
        return deterministicKey;
    }

    public String sandboxFamilyKey() {
        return sandboxFamilyKey;
    }

    public String sandboxOperationKeyHint() {
        return sandboxOperationKeyHint;
    }

    public Map<String, Object> evidence() {
        return evidence;
    }

    public boolean rankable() {
        return proof.safeForRanking();
    }

    public String buildPlanJson(int finalSelectedRank, int rankedCandidateCount) {
        return planFactory.buildPlanJson(finalSelectedRank, rankedCandidateCount);
    }

    public SandboxEditPlan buildSandboxEditPlan(
        int finalSelectedRank,
        int rankedCandidateCount,
        WorkerTimingContext timingContext
    ) {
        SandboxEditPlan plan = sandboxPlanFactory.buildSandboxEditPlan(
            finalSelectedRank,
            rankedCandidateCount,
            timingContext
        );
        if (plan == null) {
            return null;
        }
        return candidateId.isEmpty() || candidateId.equals(plan.candidateId())
            ? plan
            : plan.withCandidateId(candidateId);
    }

    public Map<String, Object> toSummaryMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("candidate_id", candidateId);
        values.put("replication_type", tactic.replicationType());
        values.put("tactic", tactic.name());
        values.put("functional_proof", proof.toMap());
        values.put("structural_impact", impact.toMap());
        values.put("edit_size", editSize.toMap());
        values.put("deterministic_key", deterministicKey);
        values.put("sandbox_family_key", sandboxFamilyKey);
        if (!sandboxOperationKeyHint.isEmpty()) {
            values.put("sandbox_operation_key", sandboxOperationKeyHint);
        }
        values.put("evidence", evidence);
        return values;
    }

    private static Map<String, Object> immutableCopy(Map<String, Object> values) {
        if (values == null || values.isEmpty()) {
            return Collections.emptyMap();
        }
        return Collections.unmodifiableMap(new LinkedHashMap<>(values));
    }

    private static String stringOrEmpty(String value) {
        return value == null ? "" : value;
    }

    private static String stringEvidence(Map<String, Object> values, String key) {
        if (values == null || key == null || key.isEmpty()) {
            return "";
        }
        Object value = values.get(key);
        return value == null ? "" : String.valueOf(value);
    }

    private static String firstNonEmpty(String first, String second) {
        return first == null || first.isEmpty() ? stringOrEmpty(second) : first;
    }
}
