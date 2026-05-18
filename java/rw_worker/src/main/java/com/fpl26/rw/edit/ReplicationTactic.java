package com.fpl26.rw.edit;

public enum ReplicationTactic {
    FF_DRIVER_FANOUT_REPLICATION("ff_driver_fanout_replication_v1", 0),
    LUT_CELL_REPLICATION("lut_cell_replication_v1", 1),
    SHORT_CONE_REPLICATION("short_cone_replication_v1", 2),
    EQUIVALENT_DRIVER_REWIRE("equivalent_driver_rewire_v1", 3);

    private final String replicationType;
    private final int conservativeTieBreakerOrder;

    ReplicationTactic(String replicationType, int conservativeTieBreakerOrder) {
        this.replicationType = replicationType;
        this.conservativeTieBreakerOrder = conservativeTieBreakerOrder;
    }

    public String replicationType() {
        return replicationType;
    }

    public int conservativeTieBreakerOrder() {
        return conservativeTieBreakerOrder;
    }

    public static ReplicationTactic fromReplicationType(String replicationType) {
        if (replicationType == null) {
            throw new IllegalArgumentException("replication type is required");
        }
        for (ReplicationTactic tactic : values()) {
            if (tactic.replicationType.equals(replicationType)) {
                return tactic;
            }
        }
        throw new IllegalArgumentException("unknown replication type: " + replicationType);
    }
}
