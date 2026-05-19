package com.fpl26.rw.edit;

import com.fpl26.rw.sandbox.SandboxEditPlan;

public final class SandboxCandidateEntry {
    private final ClusteredCandidate candidate;
    private final ReplicationCandidateEnvelope envelope;
    private final SandboxEditPlan editPlan;
    private final String operationKey;
    private final int structuralRank;
    private final String planJson;

    public SandboxCandidateEntry(
        ClusteredCandidate candidate,
        SandboxEditPlan editPlan,
        String operationKey,
        int structuralRank
    ) {
        this(candidate, null, editPlan, operationKey, structuralRank, "");
    }

    public SandboxCandidateEntry(
        ClusteredCandidate candidate,
        ReplicationCandidateEnvelope envelope,
        SandboxEditPlan editPlan,
        String operationKey,
        int structuralRank,
        String planJson
    ) {
        if (candidate == null) {
            throw new IllegalArgumentException("sandbox candidate entry requires candidate");
        }
        if (editPlan == null) {
            throw new IllegalArgumentException("sandbox candidate entry requires edit plan");
        }
        this.candidate = candidate;
        this.envelope = envelope;
        this.editPlan = editPlan;
        this.operationKey = operationKey == null ? "" : operationKey;
        this.structuralRank = Math.max(1, structuralRank);
        this.planJson = planJson == null ? "" : planJson;
    }

    public ClusteredCandidate candidate() {
        return candidate;
    }

    public ReplicationCandidateEnvelope envelope() {
        return envelope;
    }

    public SandboxEditPlan editPlan() {
        return editPlan;
    }

    public String operationKey() {
        return operationKey;
    }

    public int structuralRank() {
        return structuralRank;
    }

    public String planJson() {
        return planJson;
    }
}
