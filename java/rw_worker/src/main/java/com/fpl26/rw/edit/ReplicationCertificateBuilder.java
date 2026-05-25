package com.fpl26.rw.edit;

import com.fpl26.rw.DcpStore;
import com.fpl26.rw.JsonSupport;
import com.fpl26.rw.edit.EditJson.SimpleJsonParser;
import com.fpl26.rw.edit.ReplicationModels.ReplicationActionParams;
import com.fpl26.rw.edit.ReplicationModels.RwRouteRepairEvidence;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static com.fpl26.rw.edit.EditJson.jsonValue;

public final class ReplicationCertificateBuilder {
    private static final String FF_DRIVER_FANOUT_REPLICATION = "ff_driver_fanout_replication_v1";

    private ReplicationCertificateBuilder() {
    }

    public static Map<String, Object> replicationCertificate(
        String candidateId,
        int iteration,
        String actionId,
        String presetRef,
        ReplicationActionParams actionParams,
        Map<String, Object> sourceCheckpointIdentity,
        DcpStore.CheckpointState candidateState,
        String replicationType,
        List<String> reasonTags,
        Map<String, Object> selectedActualValues,
        Map<String, Object> sourceObject,
        List<Map<String, Object>> originalSinks,
        List<Map<String, Object>> sinkPartition,
        List<Map<String, Object>> replicaMap,
        List<Map<String, Object>> preservedBoundaryPins,
        Map<String, Object> changedObjects,
        Map<String, Object> vivadoRepairScope,
        String workerMethod,
        String planDigest,
        Map<String, Object> proofStages,
        Map<String, Object> variantProof
    ) {
        Map<String, Object> certificate = new LinkedHashMap<>();
        certificate.put("schema_version", 1);
        certificate.put("certificate_kind", "clustered_replication_v1");
        certificate.put("replication_type", replicationType);
        certificate.put("candidate_id", candidateId);
        certificate.put("iteration", iteration);
        certificate.put("action_id", actionId);
        certificate.put("preset_ref", presetRef);
        certificate.put("action_params", actionParams.toMap());
        certificate.put("selected_planner_caps", actionParams.toMap());
        certificate.put("selected_actual_values", selectedActualValues);
        certificate.put("cluster_policy", actionParams.clusterPolicy);
        certificate.put("cluster_reason_tags", reasonTags);
        certificate.put("source_checkpoint_identity", sourceCheckpointIdentity);
        certificate.put("candidate_checkpoint_identity", candidateIdentityMap(candidateState));
        certificate.put("source_object", sourceObject);
        certificate.put("original_sinks", originalSinks);
        certificate.put("sink_partition", sinkPartition);
        certificate.put("replica_map", replicaMap);
        certificate.put("preserved_boundary_pins", preservedBoundaryPins);
        certificate.put("changed_objects", changedObjects);
        certificate.put("vivado_repair_scope", vivadoRepairScope);
        Map<String, Object> workerEvidence = new LinkedHashMap<>();
        workerEvidence.put("method", workerMethod);
        workerEvidence.put("worker_version", "clustered-replication-rw-worker-v1");
        workerEvidence.put("plan_digest", planDigest);
        workerEvidence.put("proof_stages", proofStages);
        certificate.put("worker_evidence", workerEvidence);
        certificate.put("variant_proof", variantProof);
        certificate.put("certificate_digest", replicationCertificateDigest(certificate));
        return certificate;
    }

    public static Map<String, Object> candidateIdentityMap(DcpStore.CheckpointState state) {
        Map<String, Object> identity = new LinkedHashMap<>();
        identity.put("path", state.path());
        identity.put("byte_count", state.byteCount());
        identity.put("sha256", state.sha256());
        return identity;
    }

    public static String replicationCertificateDigest(Map<String, Object> certificate) {
        Map<String, Object> semantic = new LinkedHashMap<>();
        for (Map.Entry<String, Object> entry : certificate.entrySet()) {
            if (!entry.getKey().equals("certificate_digest")) {
                semantic.put(entry.getKey(), entry.getValue());
            }
        }
        return prefixedSha256("replication-certificate-sha256", semantic);
    }

    public static String replicationPlanDigest(String planJson) {
        Object parsed = SimpleJsonParser.parse(planJson);
        if (!(parsed instanceof Map<?, ?> parsedMap)) {
            throw new IllegalArgumentException("replication_plan must be a JSON object");
        }
        Map<String, Object> semantic = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : parsedMap.entrySet()) {
            String key = String.valueOf(entry.getKey());
            if (!key.equals("plan_digest") && !key.equals("scope_digest")) {
                semantic.put(key, entry.getValue());
            }
        }
        return prefixedSha256("replication-plan-sha256", semantic);
    }

    public static String prefixedSha256(String prefix, Map<String, Object> semantic) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] bytes = digest.digest(
                jsonValue(semantic, true).getBytes(StandardCharsets.UTF_8)
            );
            StringBuilder builder = new StringBuilder(prefix + ":");
            for (byte value : bytes) {
                builder.append(String.format("%02x", value));
            }
            return builder.toString();
        } catch (NoSuchAlgorithmException exc) {
            throw new IllegalStateException("SHA-256 is unavailable", exc);
        }
    }

    public static Map<String, Object> proofStages(
        Map<String, Object> preApplyAdmission,
        Map<String, Object> postApplyTopology,
        Map<String, Object> physicalRepair
    ) {
        Map<String, Object> stages = new LinkedHashMap<>();
        stages.put("pre_apply_admission", preApplyAdmission);
        stages.put("post_apply_topology", postApplyTopology);
        stages.put("physical_repair", physicalRepair);
        return stages;
    }

    public static Map<String, Object> preApplyAdmissionProof(
        String replicationType,
        String sourceObjectKind,
        int selectedReplicaCount,
        int plannedReplicaCount,
        int originalSinkCount,
        int plannedMovedSinkCount,
        boolean sourceIsBroadControl,
        Map<String, Object> plannerScoreComponents
    ) {
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("stage", "pre_apply_admission");
        Object status = plannerScoreComponents.get("pre_apply_admission_status");
        String statusText = status instanceof String value && !value.isEmpty()
            ? value
            : "proven";
        if ("rejected".equals(statusText)) {
            proof.put("status", "planned");
            proof.put("planner_pre_apply_admission_status", statusText);
        } else {
            proof.put("status", statusText);
        }
        proof.put("replication_type", replicationType);
        proof.put("source_object_kind", sourceObjectKind);
        proof.put("selected_replica_count", selectedReplicaCount);
        proof.put("planned_replica_count", plannedReplicaCount);
        proof.put("original_sink_count", originalSinkCount);
        proof.put("planned_moved_sink_count", plannedMovedSinkCount);
        proof.put("source_filter_status", sourceIsBroadControl ? "failed" : "passed");
        proof.put("admission", plannerScoreComponents.getOrDefault(
            "pre_apply_admission",
            replicationType.equals(FF_DRIVER_FANOUT_REPLICATION)
                ? "controlled_lone_ff_clone_allowed"
                : "planned"
        ));
        proof.put("ff_driver_planner_decision", plannerScoreComponents.getOrDefault(
            "ff_driver_planner_decision",
            ""
        ));
        proof.put("boundary_proof_status", plannerScoreComponents.getOrDefault(
            "boundary_proof_status",
            ""
        ));
        proof.put("data_boundary_net", plannerScoreComponents.getOrDefault(
            "data_boundary_net",
            ""
        ));
        proof.put("data_boundary_classification", plannerScoreComponents.getOrDefault(
            "data_boundary_classification",
            ""
        ));
        proof.put("data_source_classification", plannerScoreComponents.getOrDefault(
            "data_source_classification",
            ""
        ));
        proof.put("ff_source_classification", plannerScoreComponents.getOrDefault(
            "ff_source_classification",
            ""
        ));
        proof.put("source_classification", plannerScoreComponents.getOrDefault(
            "source_classification",
            ""
        ));
        proof.put("source_classification_name_hits", plannerScoreComponents.getOrDefault(
            "source_classification_name_hits",
            List.of()
        ));
        proof.put("grouped_sink_proof_count", plannerScoreComponents.getOrDefault(
            "grouped_sink_proof_count",
            0
        ));
        proof.put("grouped_sink_proofs", plannerScoreComponents.getOrDefault(
            "grouped_sink_proofs",
            List.of()
        ));
        proof.put("speculative_boundary_reason", plannerScoreComponents.getOrDefault(
            "speculative_boundary_reason",
            ""
        ));
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "full_topology_score");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "predicted_route_span_reduction");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "critical_sink_driver_distance_reduction");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "critical_sink_moved_to_replica");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "critical_sink_replica_index");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "critical_sink_replica_group_sink_count");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "critical_sink_timing_score");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "moved_sink_fraction");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "marginal_route_reduction_per_replica");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "marginal_moved_fraction_per_replica");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "replica_count_overhead");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "boundary_dominance_over_q_savings");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "sink_group_balance");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "data_boundary_route_cost");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "control_boundary_route_cost");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "total_boundary_route_cost");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "raw_total_boundary_route_cost");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "average_boundary_route_cost_per_replica");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "control_boundary_net_count");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "selected_replica_count");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "replica_group_sink_count");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "original_group_sink_count");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "logical_sink_count");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "large_fanout_mode");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "large_fanout_full_sink_count");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "large_fanout_moved_sink_count");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "large_fanout_full_sink_proof_cap");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "physical_benefit_rejection_reason");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "lut_source_classification");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "lut_planner_decision");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "output_fanout_reduction");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "output_route_span_reduction");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "total_lut_input_boundary_cost");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "raw_total_lut_input_boundary_route_cost");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "control_like_input_sink_risk");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "small_moved_group_penalty");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "lut_output_benefit");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "lut_boundary_cost_dominates_output_savings");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "boundary_input_evidence_count");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "boundary_unresolved_input_count");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "boundary_control_like_input_count");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "boundary_site_local_or_unrouted_input_count");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "boundary_unsafe_repair_input_count");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "threshold_lut_min_critical_sink_distance_reduction");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "threshold_lut_boundary_cost_dominance_multiplier");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "threshold_lut_min_route_reduction_when_boundary_dominates");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "threshold_lut_min_moved_sink_fraction");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "threshold_lut_min_moved_sinks_per_replica");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "threshold_lut_max_control_like_input_risk");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "threshold_lut_max_replica_count_overhead_with_low_benefit");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "threshold_lut_min_output_benefit_for_high_replica_overhead");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_source_classification");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_boundary_planner_decision");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_candidate_score");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_search_summary");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_boundary_evidence");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_timing_estimate");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_pre_apply_admission");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_rejection_reason");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_output_benefit");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_boundary_cost_unfavorable");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_internal_cost_dominates_output_savings");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_clone_count_no_marginal_benefit");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_topology_thresholds");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_active_caps");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "timing_estimate_params");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_timing_estimate_thresholds");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_timing_estimate_model_status");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_timing_estimate_pruned");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_timing_pruning_reason");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "short_cone_timing_pruning_evidence");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "critical_moved_sink_timing_estimate");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "boundary_input_timing_cost");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "internal_replica_cone_cost_proxy");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "unresolved_timing_estimate_count");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "timing_estimate_geometry_slack_ratio");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "geometry_slack_active_ratio");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "geometry_slack_used");
        copyPlannerScoreEvidence(proof, plannerScoreComponents, "pre_timing_geometry_status");
        return proof;
    }

    public static Map<String, Object> postApplyTopologyProof(
        String topologyStatus,
        String failureReason,
        int replicaCountExpected,
        int replicaCountActual,
        List<String> replicaCells,
        List<String> replicaNets,
        String expectedPrimitiveType,
        Map<String, Object> replicaPrimitiveTypes,
        Map<String, Object> replicaInitValues,
        String sinkPartitionStatus,
        String boundaryConnectivityStatus,
        Map<String, List<String>> sinkRepartition,
        List<String> changedCells,
        List<String> changedNets,
        List<String> unexpectedChangedCells,
        List<String> unexpectedChangedNets,
        List<String> changedSites
    ) {
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("stage", "post_apply_topology");
        proof.put("status", topologyStatus);
        proof.put("failure_reason", failureReason);
        proof.put("replica_count_expected", replicaCountExpected);
        proof.put("replica_count_actual", replicaCountActual);
        proof.put("replica_cells", replicaCells);
        proof.put("replica_nets", replicaNets);
        proof.put("expected_primitive_type", expectedPrimitiveType);
        proof.put("replica_primitive_types", replicaPrimitiveTypes);
        proof.put("replica_init_values", replicaInitValues);
        proof.put("sink_partition_status", sinkPartitionStatus);
        proof.put("boundary_connectivity_status", boundaryConnectivityStatus);
        proof.put("sink_repartition", sinkRepartition);
        proof.put("changed_cells", changedCells);
        proof.put("changed_nets", changedNets);
        proof.put("unexpected_changed_cells", unexpectedChangedCells);
        proof.put("unexpected_changed_nets", unexpectedChangedNets);
        proof.put("changed_sites", changedSites);
        return proof;
    }

    public static Map<String, Object> physicalRepairProof(
        Map<String, Object> vivadoRepairScope,
        RwRouteRepairEvidence rwRouteRepair
    ) {
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("stage", "physical_repair");
        proof.put("status", rwRouteRepair == null ? "not_run" : rwRouteRepair.status);
        proof.put("rapidwright_route_repair", rwRouteRepair == null
            ? RwRouteRepairEvidence.notRun().toMap()
            : rwRouteRepair.toMap());
        proof.put("vivado_repair_scope", vivadoRepairScope);
        proof.put(
            "final_signoff_authority",
            "vivado_fast_gate_promotion_gate_and_equivalence_artifacts"
        );
        return proof;
    }

    private static void copyPlannerScoreEvidence(
        Map<String, Object> proof,
        Map<String, Object> plannerScoreComponents,
        String key
    ) {
        Object value = plannerScoreComponents.get(key);
        if (value != null) {
            proof.put(key, value);
        }
    }
}
