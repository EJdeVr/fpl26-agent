package com.fpl26.rw.edit.ff;

import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.SinkPartitioning.SinkPartitionPlan;
import com.xilinx.rapidwright.design.Cell;

import java.util.List;

public final class FfSinkPartitioner {
    private FfSinkPartitioner() {
    }

    public static List<SinkPartitionPlan> candidatePartitions(
        RecoveredSinkSet recovered,
        String requestedCriticalSinkPin,
        String clusterPolicy,
        int maxReplicaCount,
        int maxPartitions,
        Cell sourceCell
    ) {
        return SinkPartitionPlan.candidatePartitions(
            recovered,
            requestedCriticalSinkPin,
            clusterPolicy,
            maxReplicaCount,
            maxPartitions,
            sourceCell
        );
    }
}
