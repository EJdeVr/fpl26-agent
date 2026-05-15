package com.fpl26.rw.edit;

import com.fpl26.rw.DcpStore;
import com.fpl26.rw.JsonSupport;
import com.xilinx.rapidwright.design.Design;

import java.nio.file.Path;
import java.util.List;
import java.util.Locale;

public final class DetourMoveService {
    private static final String MOVE_DETOUR_GUIDED = "move.detour_guided";
    private static final String MOVE_DETOUR_GUIDED_FENCE_AWARE = "move.detour_guided_fence_aware";

    private final DcpStore store;

    public DetourMoveService(DcpStore store) {
        this.store = store;
    }

    public String plan(String paramsJson) {
        String actionId = JsonSupport.requiredStringField(paramsJson, "action_id");
        String sourceIdentityJson = JsonSupport.requiredObjectField(
            paramsJson,
            "source_checkpoint_identity"
        );
        String actionParamsJson = JsonSupport.requiredObjectField(paramsJson, "action_params");
        String contestPathsJson = JsonSupport.requiredArrayField(
            paramsJson,
            "contest_critical_paths"
        );
        JsonSupport.requiredObjectField(paramsJson, "feature_snapshot");
        List<String> contestPaths = JsonSupport.objectArrayItems(contestPathsJson);

        if (!MOVE_DETOUR_GUIDED.equals(actionId) && !MOVE_DETOUR_GUIDED_FENCE_AWARE.equals(actionId)) {
            return error("unsupported_detour_move_action", "unsupported detour move action_id");
        }
        CheckpointIdentityRequest sourceIdentity;
        try {
            sourceIdentity = CheckpointIdentityRequest.fromJson(sourceIdentityJson);
        } catch (RuntimeException exc) {
            return error(
                "rapidwright_checkpoint_identity_mismatch",
                "invalid source_checkpoint_identity: " + exc.getMessage()
            );
        }
        String paramsError = validateActionParams(actionId, actionParamsJson);
        if (paramsError != null) {
            return error(paramsError, "invalid detour movement action_params");
        }
        if (contestPaths.isEmpty()) {
            return error(
                "detour_move_planning_no_timing_evidence",
                "contest critical path evidence is required"
            );
        }

        @SuppressWarnings("unused")
        Design design;
        try {
            design = store.requireCurrentForIdentity(
                sourceIdentity.path,
                sourceIdentity.byteCount,
                sourceIdentity.sha256
            );
        } catch (RuntimeException exc) {
            return error("rapidwright_checkpoint_identity_mismatch", exc.getMessage());
        }

        return errorWithContract(
            "detour_move_planning_no_supported_candidate",
            "P7 seam 3 exposes a read-only detour movement planning endpoint; real candidate search lands in seam 4",
            actionId,
            sourceIdentityJson,
            contestPaths.size()
        );
    }

    private static String validateActionParams(String actionId, String actionParamsJson) {
        try {
            requiredPositiveInt(actionParamsJson, "max_candidate_cells");
            requiredPositiveInt(actionParamsJson, "max_moved_cells");
            requiredPositiveInt(actionParamsJson, "max_candidate_sites_per_cell");
            requiredPositiveInt(actionParamsJson, "search_radius_tiles");
            JsonSupport.requiredBooleanField(actionParamsJson, "same_clock_region_required");
            JsonSupport.requiredBooleanField(actionParamsJson, "only_use_empty_sites");
            boolean allowOccupied = JsonSupport.requiredBooleanField(
                actionParamsJson,
                "allow_occupied_site_free_bel"
            );
            if (allowOccupied) {
                return "occupied_site_move_blocked";
            }
            requiredPositiveInt(actionParamsJson, "max_impacted_nets");
            requiredPositiveInt(actionParamsJson, "max_route_repair_nets");
            requiredPositiveDouble(actionParamsJson, "min_detour_ratio");
            requiredNonNegativeDouble(actionParamsJson, "min_predicted_route_span_reduction");
            requiredNonNegativeDouble(actionParamsJson, "max_boundary_route_cost");
            String fenceMode = JsonSupport.requiredStringField(actionParamsJson, "fence_mode");
            if (!"none".equals(fenceMode) && !"critical_path_window".equals(fenceMode)) {
                return "invalid_detour_move_fence_mode";
            }
            if (MOVE_DETOUR_GUIDED.equals(actionId) && !"none".equals(fenceMode)) {
                return "invalid_detour_move_fence_mode";
            }
            requiredNonNegativeInt(actionParamsJson, "fence_margin_tiles");
            JsonSupport.requiredBooleanField(actionParamsJson, "avoid_hard_block_columns");
            String repairMode = JsonSupport.requiredStringField(actionParamsJson, "repair_mode");
            if (!"targeted_nets_delay".equals(repairMode)) {
                return "invalid_detour_move_repair_mode";
            }
            requiredPositiveInt(actionParamsJson, "timeout_sec");
            JsonSupport.requiredBooleanField(actionParamsJson, "preserve_unaffected_route_claims");
            return null;
        } catch (RuntimeException exc) {
            return "unsupported_detour_move_param";
        }
    }

    private static int requiredPositiveInt(String json, String fieldName) {
        int value = JsonSupport.requiredIntField(json, fieldName);
        if (value <= 0) {
            throw new IllegalArgumentException(fieldName + " must be positive");
        }
        return value;
    }

    private static int requiredNonNegativeInt(String json, String fieldName) {
        int value = JsonSupport.requiredIntField(json, fieldName);
        if (value < 0) {
            throw new IllegalArgumentException(fieldName + " must be non-negative");
        }
        return value;
    }

    private static double requiredPositiveDouble(String json, String fieldName) {
        double value = JsonSupport.requiredDoubleField(json, fieldName);
        if (!Double.isFinite(value) || value <= 0.0) {
            throw new IllegalArgumentException(fieldName + " must be positive");
        }
        return value;
    }

    private static double requiredNonNegativeDouble(String json, String fieldName) {
        double value = JsonSupport.requiredDoubleField(json, fieldName);
        if (!Double.isFinite(value) || value < 0.0) {
            throw new IllegalArgumentException(fieldName + " must be non-negative");
        }
        return value;
    }

    private static String error(String reason, String message) {
        return "\"status\":\"error\""
            + ",\"rejection_reason\":\"" + JsonSupport.escape(reason) + "\""
            + ",\"message\":\"" + JsonSupport.escape(message) + "\"";
    }

    private static String errorWithContract(
        String reason,
        String message,
        String actionId,
        String sourceIdentityJson,
        int timingPathCount
    ) {
        return error(reason, message)
            + ",\"planner_contract\":{"
            + "\"plan_kind\":\"detour_local_move_v1\""
            + ",\"planner_stage\":\"p7_seam3_read_only_shell\""
            + ",\"action_id\":\"" + JsonSupport.escape(actionId) + "\""
            + ",\"source_checkpoint_identity\":" + sourceIdentityJson
            + ",\"contest_critical_path_count\":" + timingPathCount
            + ",\"read_only\":true"
            + ",\"no_candidate_dcp_written\":true"
            + "}";
    }

    private static final class CheckpointIdentityRequest {
        private final Path path;
        private final long byteCount;
        private final String sha256;

        private CheckpointIdentityRequest(Path path, long byteCount, String sha256) {
            this.path = path;
            this.byteCount = byteCount;
            this.sha256 = sha256;
        }

        private static CheckpointIdentityRequest fromJson(String json) {
            Path path = Path.of(JsonSupport.requiredStringField(json, "path"))
                .toAbsolutePath()
                .normalize();
            long byteCount = JsonSupport.requiredLongField(json, "byte_count");
            if (byteCount < 0) {
                throw new IllegalArgumentException("byte_count must be non-negative");
            }
            String sha256 = JsonSupport.requiredStringField(json, "sha256");
            if (!sha256.matches("[0-9a-fA-F]{64}")) {
                throw new IllegalArgumentException("sha256 must be a 64-character hex string");
            }
            return new CheckpointIdentityRequest(
                path,
                byteCount,
                sha256.toLowerCase(Locale.ROOT)
            );
        }
    }
}
