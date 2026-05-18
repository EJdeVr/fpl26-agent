package com.fpl26.rw.edit;

public enum StructuralImpactClass {
    DIRECT_CRITICAL_SINK_MOVE(3, "direct_critical_sink_move"),
    CRITICAL_BRANCH_LOAD_RELIEF(2, "critical_branch_load_relief"),
    SOURCE_RELIEF_ONLY(1, "source_relief_only");

    private final int rankPriority;
    private final String evidenceValue;

    StructuralImpactClass(int rankPriority, String evidenceValue) {
        this.rankPriority = rankPriority;
        this.evidenceValue = evidenceValue;
    }

    public int rankPriority() {
        return rankPriority;
    }

    public String evidenceValue() {
        return evidenceValue;
    }
}
