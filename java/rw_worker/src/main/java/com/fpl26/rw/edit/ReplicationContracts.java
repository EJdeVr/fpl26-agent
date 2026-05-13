package com.fpl26.rw.edit;

import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

import com.fpl26.rw.edit.ReplicationModels.SinkGroup;

public final class ReplicationContracts {
    private ReplicationContracts() {
    }

    public static String expectedSourceObjectKind(String replicationType) {
        return switch (replicationType) {
            case "ff_driver_fanout_replication_v1" -> "ff";
            case "lut_cell_replication_v1" -> "lut";
            case "equivalent_driver_rewire_v1" -> "equivalent_driver";
            case "short_cone_replication_v1" -> "short_cone";
            default -> "";
        };
    }

    public static String workerMethodForReplicationType(String replicationType) {
        return switch (replicationType) {
            case "ff_driver_fanout_replication_v1" -> "fanout_optimization_cut_fanout_v1";
            case "lut_cell_replication_v1" -> "lut_cell_clone_v1";
            case "equivalent_driver_rewire_v1" -> "equivalent_driver_rewire_v1";
            case "short_cone_replication_v1" -> "short_cone_clone_v1";
            default -> "unsupported_replication_method";
        };
    }

    public static boolean usesEcotoolsTopologyEdit(String replicationType) {
        return replicationType.equals("lut_cell_replication_v1")
            || replicationType.equals("equivalent_driver_rewire_v1")
            || replicationType.equals("short_cone_replication_v1");
    }

    public static String sourceToReplicaForReplicationType(String replicationType) {
        return switch (replicationType) {
            case "ff_driver_fanout_replication_v1" -> "ff_clone";
            case "lut_cell_replication_v1" -> "lut_clone";
            case "equivalent_driver_rewire_v1" -> "equivalent_driver";
            case "short_cone_replication_v1" -> "short_cone_clone";
            default -> "unsupported";
        };
    }

    public static String selectedReplicaCountError(
        String replicationType,
        int selectedReplicaCount
    ) {
        if (selectedReplicaCount < 0) {
            return "selected_replica_count is invalid for replication_type";
        }
        if (
            replicationType.equals("equivalent_driver_rewire_v1")
                && selectedReplicaCount != 0
        ) {
            return "selected_replica_count must be zero for equivalent-driver rewire";
        }
        if (
            !replicationType.equals("equivalent_driver_rewire_v1")
                && selectedReplicaCount <= 0
        ) {
            return "selected_replica_count must be positive for clone replication";
        }
        return null;
    }

    public static String partitionCoverageError(
        List<String> originalSinkPins,
        List<SinkGroup> sinkGroups,
        List<String> actualOriginalSinkPins
    ) {
        if (actualOriginalSinkPins.isEmpty()) {
            return "source-net sink set is empty";
        }
        Set<String> expected = new LinkedHashSet<>(actualOriginalSinkPins);
        if (expected.size() != actualOriginalSinkPins.size()) {
            return "source-net sink set contains duplicate logical pins";
        }
        if (!new LinkedHashSet<>(originalSinkPins).equals(expected)) {
            return "plan original sink evidence must match the pre-mutation source-net sink set";
        }
        Set<String> seen = new LinkedHashSet<>();
        Set<String> duplicates = new LinkedHashSet<>();
        for (SinkGroup group : sinkGroups) {
            if (group.sinkPins.isEmpty()) {
                return "sink cluster is empty: " + group.groupId;
            }
            for (String pin : group.sinkPins) {
                if (seen.contains(pin)) {
                    duplicates.add(pin);
                }
                seen.add(pin);
            }
        }
        if (!duplicates.isEmpty()) {
            return "sink partition contains duplicate sinks";
        }
        if (!seen.equals(expected)) {
            return "sink partition must cover every pre-mutation source-net sink exactly once";
        }
        return null;
    }

    public static String replicationProofFailureReason(String message) {
        if (message == null || message.isEmpty()) {
            return "replication_certificate_evidence_incomplete";
        }
        for (String reason : List.of(
            "pre_apply_sink_ownership_unproven",
            "pre_apply_control_like_source",
            "pre_apply_boundary_unknown",
            "pre_apply_shared_site_wire_partition_split",
            "pre_apply_sink_site_route_unmovable",
            "pre_apply_shared_site_wire_route_unproven",
            "post_apply_replica_count_mismatch",
            "post_apply_replica_primitive_mismatch",
            "post_apply_replica_property_mismatch",
            "post_apply_replica_q_net_mismatch",
            "post_apply_boundary_net_mismatch",
            "post_apply_internal_net_mismatch",
            "post_apply_short_cone_placement_mismatch",
            "post_apply_sink_partition_mismatch",
            "post_apply_lut_sink_site_route_failed",
            "post_apply_surprise_changed_cell",
            "post_apply_surprise_changed_net",
            "post_route_unrouted_changed_net",
            "signoff_hold_failed",
            "signoff_pulse_failed",
            "equivalence_certificate_failed",
            "no_fmax_gain_after_clean_topology"
        )) {
            if (message.startsWith(reason)) {
                return reason;
            }
        }
        return "replication_certificate_evidence_incomplete";
    }
}
